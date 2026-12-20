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


class Facility(models.Model):
    """Bookable facility or scheduled guest activity (jacuzzi, transport, tours...)."""

    TYPE_CHOICES = [
        ('jacuzzi', 'Jacuzzi'),
        ('pool', 'Swimming Pool'),
        ('sauna', 'Sauna'),
        ('spa', 'Spa'),
        ('gym', 'Gym'),
        ('tennis', 'Tennis Court'),
        ('entertainment', 'Entertainment Venue'),
        ('transport', 'Transport / Transfer'),
        ('tour', 'Tour / Excursion'),
        ('other', 'Other'),
    ]
    PRICING_TYPE_CHOICES = [
        ('per_person', 'Per Person'),
        ('per_booking', 'Per Booking'),
    ]

    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='facilities'
    )
    name = models.CharField(max_length=150)
    facility_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=200, blank=True)
    capacity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='GBP')
    pricing_type = models.CharField(
        max_length=20, choices=PRICING_TYPE_CHOICES, default='per_person'
    )
    duration_minutes = models.PositiveIntegerField(default=60)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['hotel', 'facility_type', 'name']
        unique_together = ['hotel', 'name']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(capacity__gte=1),
                name='facility_capacity_positive',
            ),
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gte=1),
                name='facility_duration_positive',
            ),
        ]

    def __str__(self):
        return f'{self.name} - {self.hotel.name}'

    def calculate_price(self, participants=1):
        from decimal import Decimal, ROUND_HALF_UP

        participants = max(int(participants or 1), 1)
        if self.pricing_type == 'per_booking':
            total = Decimal(str(self.price))
        else:
            total = Decimal(str(self.price)) * participants
        return total.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class FacilityBooking(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled'),
        ('completed', 'Completed'),
        ('no_show', 'No Show'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('unpaid', 'Unpaid'),
        ('charged_to_room', 'Charged to Room'),
        ('paid', 'Paid'),
        ('refunded', 'Refunded'),
    ]

    booking_reference = models.CharField(max_length=30, unique=True, blank=True)
    facility = models.ForeignKey(
        Facility, on_delete=models.CASCADE, related_name='bookings'
    )
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='facility_bookings'
    )
    booking = models.ForeignKey(
        'bookings.Booking', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='facility_bookings',
    )
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='facility_bookings',
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    participants = models.PositiveIntegerField(default=1)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='unpaid'
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='facility_bookings_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-start_time']
        indexes = [
            models.Index(fields=['facility', 'start_time', 'status']),
            models.Index(fields=['hotel', 'status']),
        ]

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            self.booking_reference = self.generate_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_reference():
        while True:
            candidate = f'FAC-{uuid.uuid4().hex[:8].upper()}'
            if not FacilityBooking.objects.filter(booking_reference=candidate).exists():
                return candidate

    def __str__(self):
        return f'{self.booking_reference} - {self.facility.name} ({self.status})'


class LaundryItemPrice(models.Model):
    """Hotel price list entry for a laundry item."""

    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='laundry_prices'
    )
    name = models.CharField(max_length=100)
    item_type = models.CharField(max_length=50, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='GBP')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['hotel', 'name']
        unique_together = ['hotel', 'name']

    def __str__(self):
        return f'{self.name} ({self.price} {self.currency})'


class LaundryOrder(models.Model):
    STATUS_CHOICES = [
        ('requested', 'Requested'),
        ('picked_up', 'Picked Up'),
        ('processing', 'Processing'),
        ('ready', 'Ready'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('unpaid', 'Unpaid'),
        ('charged_to_room', 'Charged to Room'),
        ('paid', 'Paid'),
        ('refunded', 'Refunded'),
    ]
    EXPRESS_MULTIPLIER = '1.50'

    request_reference = models.CharField(max_length=30, unique=True, blank=True)
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='laundry_orders'
    )
    booking = models.ForeignKey(
        'bookings.Booking', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='laundry_orders',
    )
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='laundry_orders',
    )
    pickup_at = models.DateTimeField()
    delivery_at = models.DateTimeField()
    express = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='requested')
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='unpaid'
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    express_surcharge = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='laundry_orders_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['hotel', 'status']),
            models.Index(fields=['booking', 'status']),
        ]

    def save(self, *args, **kwargs):
        if not self.request_reference:
            self.request_reference = self.generate_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_reference():
        while True:
            candidate = f'LND-{uuid.uuid4().hex[:8].upper()}'
            if not LaundryOrder.objects.filter(request_reference=candidate).exists():
                return candidate

    def __str__(self):
        return f'{self.request_reference} - {self.hotel.name} ({self.status})'


class LaundryOrderItem(models.Model):
    order = models.ForeignKey(
        LaundryOrder, on_delete=models.CASCADE, related_name='items'
    )
    item = models.ForeignKey(
        LaundryItemPrice, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='order_items',
    )
    item_name = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['id']

    def save(self, *args, **kwargs):
        from decimal import Decimal
        self.total_price = (
            Decimal(str(self.unit_price)) * self.quantity
        ).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.quantity} x {self.item_name}'
