"""
Encryption utilities for sensitive data at rest.

Uses AES-256-GCM for new values. Existing Fernet values remain readable so
data written by older releases can be migrated without losing access.
The encryption key must be configured in settings.FIELD_ENCRYPTION_KEY.

Usage:
    from core.encryption import encrypt_value, decrypt_value

    encrypted = encrypt_value("sensitive data")
    decrypted = decrypt_value(encrypted)
"""

import base64
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
import logging

logger = logging.getLogger(__name__)


def get_encryption_key():
    """
    Get the encryption key from Django settings.

    Returns:
        bytes: The Fernet encryption key

    Raises:
        ValueError: If FIELD_ENCRYPTION_KEY is not configured
    """
    key = getattr(settings, 'FIELD_ENCRYPTION_KEY', None)
    if not key:
        raise ValueError(
            "FIELD_ENCRYPTION_KEY not configured in settings. "
            "Generate a key with: python -c \"import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())\""
        )
    if isinstance(key, str):
        key = key.encode('ascii')
    try:
        decoded = base64.urlsafe_b64decode(key)
    except Exception as exc:
        raise ValueError('FIELD_ENCRYPTION_KEY must be a URL-safe base64 key.') from exc
    if len(decoded) != 32:
        raise ValueError('FIELD_ENCRYPTION_KEY must decode to exactly 32 bytes.')
    return decoded


def encrypt_value(value):
    """
    Encrypt a string value using AES-256-GCM with a fresh nonce.

    Args:
        value: The plaintext string to encrypt

    Returns:
        str: The encrypted value as a base64-encoded string, or None/empty if input is empty
    """
    if not value:
        return value

    try:
        if not isinstance(value, str):
            value = str(value)
        nonce = os.urandom(12)
        encrypted = AESGCM(get_encryption_key()).encrypt(
            nonce, value.encode('utf-8'), None
        )
        return 'v2:' + base64.urlsafe_b64encode(nonce + encrypted).decode('ascii')
    except Exception:
        logger.error('Encryption failed')
        raise


def decrypt_value(value):
    """
    Decrypt AES-256-GCM values and legacy Fernet values.

    Args:
        value: The encrypted base64-encoded string

    Returns:
        str: The decrypted plaintext, or None/empty if input is empty
    """
    if not value:
        return value

    try:
        key = get_encryption_key()
        if value.startswith('v2:'):
            payload = base64.urlsafe_b64decode(value[3:].encode('ascii'))
            if len(payload) < 12 + 16:
                raise ValueError('Invalid AES-GCM encrypted value.')
            return AESGCM(key).decrypt(payload[:12], payload[12:], None).decode('utf-8')
        # Fernet derives its signing/encryption subkeys from the same 32-byte
        # base64 key, preserving compatibility with existing encrypted rows.
        return Fernet(base64.urlsafe_b64encode(key)).decrypt(
            value.encode('utf-8')
        ).decode('utf-8')
    except InvalidToken:
        logger.warning("Failed to decrypt value - invalid token or key mismatch")
        # Return the value as-is if it's not encrypted (for migration compatibility)
        # Fernet-encrypted values always start with 'gAAAAA'
        if not value.startswith('gAAAAA') and not value.startswith('v2:'):
            return value
        raise
    except Exception as e:
        logger.error(f"Decryption failed: {e}")
        raise


def is_encrypted(value):
    """
    Check if a value appears to be encrypted by a supported format.

    Fernet tokens always start with 'gAAAAA' (base64 encoding of version byte).

    Args:
        value: The value to check

    Returns:
        bool: True if the value appears to be encrypted
    """
    if not value or not isinstance(value, str):
        return False
    return value.startswith(('v2:', 'gAAAAA'))


def generate_key():
    """
    Generate a 32-byte URL-safe key for AES-256-GCM (also legacy Fernet compatible).

    Returns:
        str: A new URL-safe base64-encoded AES-256 key

    Usage:
        Store this key securely in your .env file as FIELD_ENCRYPTION_KEY
    """
    return base64.urlsafe_b64encode(os.urandom(32)).decode('ascii')
