import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Restaurant(models.Model):
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='restaurants'
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=150, blank=True)
    capacity = models.PositiveIntegerField(default=0)
    phone = models.CharField(max_length=30, blank=True)
    opening_time = models.TimeField(null=True, blank=True)
    closing_time = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['hotel', 'name']
        unique_together = ['hotel', 'name']

    def __str__(self):
        return f'{self.name} - {self.hotel.name}'


class MenuCategory(models.Model):
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name='menu_categories'
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['sort_order', 'name']
        unique_together = ['restaurant', 'name']
        verbose_name_plural = 'menu categories'

    def __str__(self):
        return f'{self.name} ({self.restaurant.name})'


class InventoryItem(models.Model):
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name='inventory_items'
    )
    name = models.CharField(max_length=150)
    unit = models.CharField(max_length=30, default='unit')
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reorder_level = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        unique_together = ['restaurant', 'name']

    def __str__(self):
        return f'{self.name} ({self.quantity} {self.unit})'

    @property
    def needs_reorder(self):
        return self.quantity <= self.reorder_level


class MenuItem(models.Model):
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name='menu_items'
    )
    category = models.ForeignKey(
        MenuCategory, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='items',
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='GBP')
    is_available = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    # Tracked inventory can be linked via stock_item or a simple integer count.
    stock_item = models.ForeignKey(
        InventoryItem, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='menu_items',
    )
    stock_quantity = models.PositiveIntegerField(null=True, blank=True)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    preparation_time_minutes = models.PositiveIntegerField(default=15)
    dietary_tags = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category__sort_order', 'name']

    def __str__(self):
        return f'{self.name} ({self.restaurant.name})'

    @property
    def is_low_stock(self):
        return (
            self.stock_quantity is not None
            and self.stock_quantity <= self.low_stock_threshold
        )

    def is_in_stock(self, quantity=1):
        quantity = Decimal(str(quantity))
        if self.stock_item_id:
            return self.stock_item.quantity >= quantity
        if self.stock_quantity is not None:
            return self.stock_quantity >= quantity
        return True


class StockTransaction(models.Model):
    REASON_CHOICES = [
        ('order_usage', 'Order Usage'),
        ('cancellation', 'Order Cancellation'),
        ('restock', 'Restock'),
        ('adjustment', 'Manual Adjustment'),
        ('waste', 'Waste / Spoilage'),
    ]

    inventory_item = models.ForeignKey(
        InventoryItem, on_delete=models.CASCADE, related_name='transactions'
    )
    order = models.ForeignKey(
        'RestaurantOrder', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='stock_transactions',
    )
    change = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=30, choices=REASON_CHOICES, default='adjustment')
    notes = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='stock_transactions',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.inventory_item.name}: {self.change}'


class RestaurantTable(models.Model):
    STATUS_CHOICES = [
        ('available', 'Available'),
        ('occupied', 'Occupied'),
        ('reserved', 'Reserved'),
        ('cleaning', 'Cleaning'),
    ]

    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name='tables'
    )
    number = models.CharField(max_length=20)
    capacity = models.PositiveIntegerField(default=2)
    section = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['restaurant', 'number']
        unique_together = ['restaurant', 'number']

    def __str__(self):
        return f'Table {self.number} ({self.restaurant.name})'


class RestaurantOrder(models.Model):
    ORDER_TYPE_CHOICES = [
        ('room_service', 'Room Service'),
        ('pos', 'POS / Walk-in'),
        ('dine_in', 'Dine In'),
        ('takeaway', 'Takeaway'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('preparing', 'Preparing'),
        ('ready', 'Ready'),
        ('served', 'Served'),
        ('delivered', 'Delivered'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('unpaid', 'Unpaid'),
        ('charged_to_room', 'Charged to Room'),
        ('paid', 'Paid'),
        ('refunded', 'Refunded'),
    ]

    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='restaurant_orders'
    )
    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name='orders'
    )
    booking = models.ForeignKey(
        'bookings.Booking', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='restaurant_orders',
    )
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='restaurant_orders',
    )
    table = models.ForeignKey(
        RestaurantTable, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='orders',
    )
    table_number = models.CharField(max_length=20, blank=True)
    room_number = models.CharField(max_length=20, blank=True)
    order_reference = models.CharField(max_length=30, unique=True, blank=True)
    order_type = models.CharField(max_length=20, choices=ORDER_TYPE_CHOICES, default='dine_in')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='unpaid'
    )
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='restaurant_orders_created',
    )
    served_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='restaurant_orders_served',
    )
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='restaurant_orders_processed',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    served_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.order_reference} - {self.restaurant.name} ({self.status})'

    def save(self, *args, **kwargs):
        if not self.order_reference:
            self.order_reference = self.generate_order_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_order_reference():
        while True:
            candidate = f'RST-{uuid.uuid4().hex[:8].upper()}'
            if not RestaurantOrder.objects.filter(order_reference=candidate).exists():
                return candidate

    def recalculate_totals(self):
        total = sum(
            (item.total_price for item in self.items.all()),
            Decimal('0.00'),
        ).quantize(Decimal('0.01'))
        self.total_amount = total
        self.save(update_fields=['total_amount', 'updated_at'])
        return total

    # Backwards-compatible alias.
    def recalculate_total(self):
        return self.recalculate_totals()


class RestaurantOrderItem(models.Model):
    order = models.ForeignKey(
        RestaurantOrder, on_delete=models.CASCADE, related_name='items'
    )
    menu_item = models.ForeignKey(
        MenuItem, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='order_items',
    )
    item_name = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.quantity} x {self.item_name}'

    def save(self, *args, **kwargs):
        self.total_price = (
            Decimal(str(self.unit_price)) * self.quantity
        ).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)


class BuffetSession(models.Model):
    """Scheduled buffet service (breakfast/lunch/dinner) with seat capacity."""

    restaurant = models.ForeignKey(
        Restaurant, on_delete=models.CASCADE, related_name='buffet_sessions'
    )
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='buffet_sessions'
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    price_per_person = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='GBP')
    capacity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['date', 'start_time', 'restaurant']
        unique_together = ['restaurant', 'date', 'start_time', 'name']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(capacity__gte=1),
                name='buffet_session_capacity_positive',
            ),
        ]

    def save(self, *args, **kwargs):
        if self.restaurant_id and not self.hotel_id:
            self.hotel_id = self.restaurant.hotel_id
        super().save(*args, **kwargs)

    @property
    def seats_reserved(self):
        from decimal import Decimal
        return sum(
            (b.guests_count for b in self.bookings.filter(
                status__in=['reserved', 'confirmed', 'checked_in']
            )),
            0,
        )

    @property
    def seats_available(self):
        return max(self.capacity - self.seats_reserved, 0)

    def __str__(self):
        return f'{self.name} ({self.date} {self.start_time}) - {self.restaurant.name}'


class BuffetBooking(models.Model):
    STATUS_CHOICES = [
        ('reserved', 'Reserved'),
        ('confirmed', 'Confirmed'),
        ('checked_in', 'Checked In'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('no_show', 'No Show'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('unpaid', 'Unpaid'),
        ('charged_to_room', 'Charged to Room'),
        ('paid', 'Paid'),
        ('refunded', 'Refunded'),
    ]

    booking_reference = models.CharField(max_length=30, unique=True, blank=True)
    session = models.ForeignKey(
        BuffetSession, on_delete=models.CASCADE, related_name='bookings'
    )
    hotel = models.ForeignKey(
        'hotels.Hotel', on_delete=models.CASCADE, related_name='buffet_bookings'
    )
    booking = models.ForeignKey(
        'bookings.Booking', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='buffet_bookings',
    )
    guest = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='buffet_bookings',
    )
    guests_count = models.PositiveIntegerField(default=1)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='reserved')
    payment_status = models.CharField(
        max_length=20, choices=PAYMENT_STATUS_CHOICES, default='unpaid'
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='buffet_bookings_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['session', 'status']),
            models.Index(fields=['hotel', 'status']),
        ]

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            self.booking_reference = self.generate_reference()
        if self.session_id:
            self.hotel_id = self.session.hotel_id
        super().save(*args, **kwargs)

    @staticmethod
    def generate_reference():
        while True:
            candidate = f'BUF-{uuid.uuid4().hex[:8].upper()}'
            if not BuffetBooking.objects.filter(booking_reference=candidate).exists():
                return candidate

    def __str__(self):
        return f'{self.booking_reference} - {self.session.name} ({self.status})'
