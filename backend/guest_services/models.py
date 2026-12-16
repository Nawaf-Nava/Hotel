import uuid

from django.conf import settings
from django.db import models


class ServiceRequest(models.Model):
    STATUS_CHOICES = [
        ('requested', 'Requested'),
        ('approved', 'Approved'),
        ('scheduled', 'Scheduled'),
        ('assigned', 'Assigned'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('rejected', 'Rejected'),
    ]
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('unpaid', 'Unpaid'),
        ('charged_to_room', 'Charged to Room'),
        ('paid', 'Paid'),
        ('refunded', 'Refunded'),
    ]

    request_reference = models.CharField(max_length=30, unique=True, blank=True)
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='service_requests'
    )
    booking = models.ForeignKey(
        'bookings.Booking', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='service_requests',
    )
    service = models.ForeignKey(
        'hotels.AncillaryService', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='service_requests',
    )
    service_name = models.CharField(max_length=200)
    service_type = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='service_requests',
    )
    quantity = models.PositiveIntegerField(default=1)
    persons = models.PositiveIntegerField(default=1)
    days = models.PositiveIntegerField(default=1)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    staff_notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='requested')
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='normal')
    assigned_staff = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='assigned_service_requests',
    )
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='unpaid'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='service_requests_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['hotel', 'status']),
            models.Index(fields=['assigned_staff', 'status']),
        ]

    def __str__(self):
        return f'{self.service_name} - {self.hotel.name} ({self.status})'

    def save(self, *args, **kwargs):
        if not self.request_reference:
            self.request_reference = self.generate_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_reference():
        while True:
            candidate = f'SRV-{uuid.uuid4().hex[:8].upper()}'
            if not ServiceRequest.objects.filter(request_reference=candidate).exists():
                return candidate


class ServiceRequestStatusLog(models.Model):
    request = models.ForeignKey(
        ServiceRequest, on_delete=models.CASCADE, related_name='status_logs'
    )
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='service_status_changes',
    )
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.request_id}: {self.from_status} -> {self.to_status}'
