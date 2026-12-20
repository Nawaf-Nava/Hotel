import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.fields import EncryptedCharField


class SmartLock(models.Model):
    """Electronic door lock attached to a hotel room."""

    STATUS_CHOICES = [
        ('online', 'Online'),
        ('offline', 'Offline'),
        ('maintenance', 'Maintenance'),
    ]

    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='smart_locks'
    )
    room = models.OneToOneField(
        'hotels.Room', on_delete=models.CASCADE, related_name='smart_lock'
    )
    name = models.CharField(max_length=100, blank=True)
    device_id = models.CharField(max_length=100, unique=True, blank=True)
    provider = models.CharField(max_length=50, default='virtual')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='online')
    battery_level = models.PositiveSmallIntegerField(null=True, blank=True)
    firmware_version = models.CharField(max_length=50, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['hotel', 'room__room_number']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(battery_level__isnull=True)
                | (models.Q(battery_level__gte=0) & models.Q(battery_level__lte=100)),
                name='smart_lock_battery_valid',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.name:
            self.name = f'Room {self.room.room_number} Lock'
        if not self.device_id:
            self.device_id = self._generate_device_id()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_device_id():
        while True:
            candidate = f'LOCK-{uuid.uuid4().hex[:10].upper()}'
            if not SmartLock.objects.filter(device_id=candidate).exists():
                return candidate

    def __str__(self):
        return f'{self.name} ({self.device_id})'


class RoomAccessCredential(models.Model):
    """Time-limited door credential issued for a room stay."""

    CREDENTIAL_TYPE_CHOICES = [
        ('pin', 'PIN Code'),
        ('mobile_key', 'Mobile Key'),
        ('card', 'Key Card'),
    ]
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('revoked', 'Revoked'),
        ('expired', 'Expired'),
    ]

    booking = models.ForeignKey(
        'bookings.Booking', on_delete=models.CASCADE,
        related_name='room_access_credentials',
    )
    room = models.ForeignKey(
        'hotels.Room', on_delete=models.CASCADE, related_name='access_credentials'
    )
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE,
        related_name='room_access_credentials',
    )
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='room_access_credentials',
    )
    lock = models.ForeignKey(
        SmartLock, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='credentials',
    )
    credential_type = models.CharField(
        max_length=20, choices=CREDENTIAL_TYPE_CHOICES, default='pin'
    )
    label = models.CharField(max_length=100, blank=True)
    code = EncryptedCharField(max_length=255)
    provider_ref = models.CharField(max_length=200, blank=True)
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='issued_access_credentials',
    )
    issued_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='revoked_access_credentials',
    )
    revoke_reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-issued_at']
        indexes = [
            models.Index(fields=['booking', 'status']),
            models.Index(fields=['room', 'status']),
            models.Index(fields=['hotel', 'status']),
        ]

    def __str__(self):
        return f'{self.booking.booking_reference} - Room {self.room.room_number} ({self.credential_type}:{self.status})'

    @property
    def is_current(self):
        now = timezone.now()
        return (
            self.status == 'active'
            and self.valid_from <= now <= self.valid_until
        )


class LockEvent(models.Model):
    """Audit trail of smart-lock activity (access, tamper, sync, maintenance)."""

    EVENT_TYPE_CHOICES = [
        ('unlock', 'Unlock'),
        ('lock', 'Lock'),
        ('access_granted', 'Access Granted'),
        ('access_denied', 'Access Denied'),
        ('tamper', 'Tamper Detected'),
        ('battery_low', 'Battery Low'),
        ('sync', 'Device Synced'),
        ('maintenance', 'Maintenance'),
    ]
    SOURCE_CHOICES = [
        ('provider', 'Provider'),
        ('staff', 'Staff'),
        ('device', 'Device'),
        ('guest', 'Guest'),
        ('system', 'System'),
    ]

    lock = models.ForeignKey(
        SmartLock, on_delete=models.CASCADE, related_name='events'
    )
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='lock_events'
    )
    room = models.ForeignKey(
        'hotels.Room', on_delete=models.CASCADE, null=True, blank=True,
        related_name='lock_events',
    )
    credential = models.ForeignKey(
        RoomAccessCredential, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='events',
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='lock_events',
    )
    event_type = models.CharField(max_length=20, choices=EVENT_TYPE_CHOICES)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='system')
    success = models.BooleanField(default=True)
    occurred_at = models.DateTimeField(default=timezone.now)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-occurred_at', '-id']
        indexes = [
            models.Index(fields=['hotel', 'event_type', '-occurred_at']),
            models.Index(fields=['lock', '-occurred_at']),
        ]

    def __str__(self):
        return f'{self.lock.device_id}: {self.event_type} ({self.source})'
