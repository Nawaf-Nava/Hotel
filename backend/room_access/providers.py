"""Provider-neutral smart-lock adapter contract.

The default ``VirtualSmartLockProvider`` implements the contract locally so the
access workflow is fully testable without hardware. Real hardware integrations
are enabled explicitly via ``SMART_LOCK_PROVIDER_CLASS`` in settings.
"""

import secrets
import string
import uuid
from abc import ABC, abstractmethod
from django.utils import timezone


class SmartLockProviderError(Exception):
    """Raised when a smart-lock provider fails an operation."""


class SmartLockProvider(ABC):
    provider_name = ''

    @abstractmethod
    def issue_credential(self, *, lock, credential_type, valid_from, valid_until):
        """Issue a credential on the lock and return {'provider_ref', 'code'}."""

    @abstractmethod
    def revoke_credential(self, *, lock, credential, reason=''):
        """Revoke a previously issued credential on the lock."""

    @abstractmethod
    def unlock(self, *, lock, credential=None, actor=None):
        """Perform an audited remote unlock request."""

    @abstractmethod
    def sync(self, *, lock):
        """Synchronise lock metadata and return {'status', 'battery_level'}."""


class VirtualSmartLockProvider(SmartLockProvider):
    """Local virtual lock provider: deterministic contract, no external calls."""

    provider_name = 'virtual'

    def issue_credential(self, *, lock, credential_type, valid_from, valid_until):
        if credential_type == 'pin':
            code = ''.join(secrets.choice(string.digits) for _ in range(6))
        else:
            code = secrets.token_urlsafe(12)
        provider_ref = f'VSL-{uuid.uuid4().hex[:12].upper()}'
        return {'provider_ref': provider_ref, 'code': code}

    def revoke_credential(self, *, lock, credential, reason=''):
        return {'revoked': True, 'provider_ref': credential.provider_ref}

    def unlock(self, *, lock, credential=None, actor=None):
        if not lock.is_active:
            raise SmartLockProviderError('Lock is disabled.')
        if lock.status == 'offline':
            raise SmartLockProviderError('Lock is offline.')
        return {'unlocked': True, 'device_id': lock.device_id}

    def sync(self, *, lock):
        return {'status': 'online', 'battery_level': lock.battery_level}


def get_smart_lock_provider_for(lock):
    from django.conf import settings
    from django.utils.module_loading import import_string

    dotted_path = getattr(
        settings, 'SMART_LOCK_PROVIDER_CLASS',
        'room_access.providers.VirtualSmartLockProvider',
    )
    try:
        provider_class = import_string(dotted_path)
    except (ImportError, AttributeError, ValueError) as exc:
        raise SmartLockProviderError(
            'The configured smart lock provider could not be loaded.'
        ) from exc
    if not isinstance(provider_class, type) or not issubclass(
        provider_class, SmartLockProvider
    ):
        raise SmartLockProviderError(
            'The configured smart lock provider must inherit SmartLockProvider.'
        )
    return provider_class()


def sync_lock(lock):
    """Synchronise a lock through its configured provider."""
    provider = get_smart_lock_provider_for(lock)
    result = provider.sync(lock=lock) or {}
    lock.status = result.get('status', lock.status)
    if 'battery_level' in result:
        lock.battery_level = result['battery_level']
    lock.last_synced_at = timezone.now()
    lock.save(update_fields=['status', 'battery_level', 'last_synced_at', 'updated_at'])
    return lock
