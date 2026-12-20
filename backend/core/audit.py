"""Shared helpers for recording security-relevant events.

Events are written to the application audit log and emitted to the
``security`` logger so they can be shipped to a SIEM or log aggregator.
"""

import json
import logging

from django.utils import timezone

logger = logging.getLogger('security')


def _client_ip(request):
    if request is None:
        return None
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def log_security_event(
    user,
    category,
    action,
    description='',
    request=None,
    metadata=None,
    target_user=None,
):
    """Record a security/audit event without ever logging secrets."""
    metadata = metadata or {}
    if user is not None and not getattr(user, 'is_authenticated', True):
        user = None
    actor = user if getattr(user, 'id', None) else None
    ip = _client_ip(request)
    severity = _infer_severity(action, metadata)
    payload = {
        'timestamp': timezone.now().isoformat(),
        'event_type': action,
        'category': category,
        'action': action,
        'severity': severity,
        'success': metadata.get('success', True),
        'actor_id': getattr(user, 'id', None),
        'actor': getattr(user, 'username', None) if user else None,
        'ip': ip,
        'description': description,
        'metadata': metadata,
    }
    logger.info(json.dumps(payload, default=str))

    try:
        from core.models import AuditLog
        AuditLog.objects.create(
            actor=actor,
            target_user=target_user,
            action_type=f'{category}:{action}'[:64],
            severity=severity,
            success=metadata.get('success', True),
            target_type=metadata.get('target_type', '')[:64],
            target_id=metadata.get('target_id'),
            ip_address=ip,
            metadata=metadata,
            description=(
                f'[{category}:{action}] {description}'[:2000]
            ),
        )
    except Exception:  # pragma: no cover - audit must not break business flow
        logger.exception('Failed to persist audit log entry')

    return payload


def _infer_severity(action, metadata=None):
    metadata = metadata or {}
    explicit = metadata.get('severity')
    if explicit in ('info', 'warning', 'critical'):
        return explicit
    lowered = (action or '').lower()
    if any(word in lowered for word in ('failed', 'denied', 'locked', 'breach')):
        return 'warning'
    if any(word in lowered for word in ('refund', 'delete', 'cancel', 'no_show')):
        return 'warning'
    return 'info'


def log_event(
    request,
    action,
    target=None,
    hotel=None,
    description='',
    metadata=None,
    severity='info',
    target_user=None,
):
    """Record a business/security event tied to a DRF request.

    Used by booking/payment views so sensitive operations are captured in the
    central audit log with actor, object, hotel and client IP context.
    """
    metadata = dict(metadata or {})
    user = getattr(request, 'user', None) if request is not None else None
    if user is not None and not getattr(user, 'is_authenticated', True):
        user = None
    if user is None:
        user = target_user
    actor = user if getattr(user, 'id', None) else None
    ip = _client_ip(request)
    payload = {
        'timestamp': timezone.now().isoformat(),
        'event_type': action,
        'category': 'audit',
        'action': action,
        'severity': severity if severity in ('info', 'warning', 'critical') else 'info',
        'success': metadata.get('success', True),
        'actor_id': getattr(user, 'id', None),
        'actor': getattr(user, 'username', None) if user else None,
        'ip': ip,
        'description': description,
        'metadata': metadata,
    }
    logger.info(json.dumps(payload, default=str))

    try:
        from core.models import AuditLog
        AuditLog.objects.create(
            actor=actor,
            target_user=target_user,
            action_type=(action or 'event')[:64],
            severity=severity if severity in ('info', 'warning', 'critical') else 'info',
            success=metadata.get('success', True),
            hotel=hotel,
            target_type=target.__class__.__name__.lower() if target is not None else '',
            target_id=getattr(target, 'pk', None),
            ip_address=ip,
            metadata=metadata,
            description=(description or action or '')[:2000],
        )
    except Exception:  # pragma: no cover - audit must not break business flow
        logger.exception('Failed to persist audit log entry')

    return payload
