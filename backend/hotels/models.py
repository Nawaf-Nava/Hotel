from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator


class Hotel(models.Model):
    """Hotel location/property"""
    name = models.CharField(max_length=200)
    location = models.CharField(max_length=100)
    address = models.TextField()
    city = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    star_rating = models.IntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(5)])
    room_capacity = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    # Manager assignment
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='managed_hotels'
    )

    # Check-in/Check-out times
    default_checkin_time = models.TimeField(default='14:00:00')
    default_checkout_time = models.TimeField(default='12:00:00')
    max_late_checkout_time = models.TimeField(default='18:00:00')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} - {self.city}"


class RoomView(models.Model):
    """Room view types (Ocean, Garden, Beach, City, Mountain)"""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='room_views')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        unique_together = ['hotel', 'name']

    def __str__(self):
        return f"{self.name} - {self.hotel.name}"


class Gallery(models.Model):
    """Image galleries for hotels and rooms"""
    TYPE_CHOICES = [
        ('hotel', 'Hotel'),
        ('room', 'Room'),
    ]

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='galleries')
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    gallery_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    # A nullable slot lets MySQL enforce one hotel gallery while allowing any
    # number of room galleries (MySQL permits multiple NULLs in unique keys).
    hotel_gallery_key = models.CharField(max_length=10, null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['gallery_type', 'name']
        verbose_name_plural = 'galleries'
        constraints = [
            models.UniqueConstraint(
                fields=['hotel', 'hotel_gallery_key'],
                name='unique_hotel_gallery_slot',
            )
        ]

    def save(self, *args, **kwargs):
        self.hotel_gallery_key = 'hotel' if self.gallery_type == 'hotel' else None
        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = set(kwargs['update_fields']) | {'hotel_gallery_key'}
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.gallery_type})"

    @property
    def assigned_rooms(self):
        """Get rooms assigned to this gallery"""
        return self.rooms.all()

    @property
    def assigned_rooms_count(self):
        """Get count of rooms assigned to this gallery"""
        return self.rooms.count()


class GalleryImage(models.Model):
    """Individual images in galleries"""
    gallery = models.ForeignKey(Gallery, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='galleries/')
    alt_text = models.CharField(max_length=200, blank=True)
    is_primary = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'created_at']

    def __str__(self):
        return f"Image {self.id} - {self.gallery.name}"


class RoomType(models.Model):
    """Room type/category"""
    name = models.CharField(max_length=100)
    capacity = models.IntegerField()
    description = models.TextField(blank=True)
    amenities = models.JSONField(default=list)  # List of amenities

    def __str__(self):
        return f"{self.name} (Capacity: {self.capacity})"


class Room(models.Model):
    """Individual room"""
    ROOM_TYPE_CHOICES = [
        ('standard', 'Standard Double'),
        ('deluxe', 'Deluxe King'),
        ('suite', 'Family Suite'),
        ('penthouse', 'Penthouse'),
    ]

    BED_SIZE_CHOICES = [
        ('king', 'King'),
        ('queen', 'Queen'),
        ('twin', 'Twin'),
    ]

    STATUS_CHOICES = [
        ('available', 'Available'),
        ('occupied', 'Occupied'),
        ('cleaning', 'Cleaning'),
        ('out_of_service', 'Out of Service'),
    ]

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='rooms')
    room_type = models.ForeignKey(RoomType, on_delete=models.PROTECT, related_name='rooms', null=True, blank=True)
    room_number = models.CharField(max_length=10)
    floor = models.IntegerField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available')

    # Room configuration
    room_type_category = models.CharField(max_length=20, choices=ROOM_TYPE_CHOICES, default='standard')
    bed_size = models.CharField(max_length=20, choices=BED_SIZE_CHOICES, default='queen')
    bed_count = models.PositiveIntegerField(default=1)
    max_occupancy = models.PositiveIntegerField(default=2)

    # View and gallery
    view = models.ForeignKey(RoomView, on_delete=models.SET_NULL, null=True, blank=True, related_name='rooms')
    gallery = models.ForeignKey(Gallery, on_delete=models.SET_NULL, null=True, blank=True, related_name='rooms')

    # Availability flags
    is_available = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['hotel', 'floor', 'room_number']
        unique_together = ['hotel', 'room_number']

    def __str__(self):
        return f"{self.hotel.name} - Room {self.room_number}"

    def is_available_for_dates(self, check_in, check_out, exclude_booking_id=None):
        """Check if room is available for the given date range.

        Checks both legacy single-room bookings (Booking.room) and multi-room
        booking entries (BookingRoom), including confirmed and checked-in stays.
        """
        if not self.is_active or not self.is_available or self.status != 'available':
            return False
        if not check_in or not check_out or check_out <= check_in:
            return False

        from django.db.models import Q
        from bookings.models import Booking

        query = Booking.objects.filter(
            status__in=['confirmed', 'checked_in']
        ).filter(
            Q(
                room=self,
                check_in_date__lt=check_out,
                check_out_date__gt=check_in,
            )
            | Q(
                booking_rooms__room=self,
                booking_rooms__check_in_date__lt=check_out,
                booking_rooms__check_out_date__gt=check_in,
            )
        )

        if exclude_booking_id:
            query = query.exclude(id=exclude_booking_id)

        return not query.exists()


class AmenityCategory(models.Model):
    """Amenity groups (Bathroom, Electronics, Comfort, etc.)"""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='amenity_categories')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'name']
        unique_together = ['hotel', 'name']
        verbose_name_plural = 'amenity categories'

    def __str__(self):
        return f"{self.name} - {self.hotel.name}"


class Amenity(models.Model):
    """Individual amenities (Shower, Minibar, Safe, etc.)"""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='amenities')
    category = models.ForeignKey(AmenityCategory, on_delete=models.CASCADE, related_name='amenities')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, blank=True)  # Icon name or class
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'name']
        unique_together = ['hotel', 'name']
        verbose_name_plural = 'amenities'

    def __str__(self):
        return f"{self.name} ({self.category.name})"


class RoomAmenity(models.Model):
    """Pivot table for Room-Amenity relationship"""
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='room_amenities')
    amenity = models.ForeignKey(Amenity, on_delete=models.CASCADE, related_name='room_assignments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['room', 'amenity']
        verbose_name_plural = 'room amenities'

    def __str__(self):
        return f"{self.room} - {self.amenity.name}"


class RoomTypePricing(models.Model):
    """Base pricing per room type category with off-peak and peak prices"""
    ROOM_TYPE_CHOICES = [
        ('standard', 'Standard Double'),
        ('deluxe', 'Deluxe King'),
        ('suite', 'Family Suite'),
        ('penthouse', 'Penthouse'),
    ]

    # Default prices from coursework specification (GBP)
    DEFAULT_PRICES = {
        'standard': {'off_peak': 120, 'peak': 180},
        'deluxe': {'off_peak': 180, 'peak': 250},
        'suite': {'off_peak': 240, 'peak': 320},
        'penthouse': {'off_peak': 500, 'peak': 750},
    }

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='room_type_pricing')
    room_type = models.CharField(max_length=20, choices=ROOM_TYPE_CHOICES)
    off_peak_price = models.DecimalField(max_digits=10, decimal_places=2, default=100.00, help_text="Price per night during off-peak season")
    peak_price = models.DecimalField(max_digits=10, decimal_places=2, default=150.00, help_text="Price per night during peak season")
    currency = models.CharField(max_length=3, default='GBP')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['hotel', 'room_type']
        verbose_name_plural = 'room type pricing'

    def __str__(self):
        return f"{self.get_room_type_display()} - {self.hotel.name} - {self.currency} {self.off_peak_price}/{self.peak_price}"

    def get_price_for_date(self, date, hotel_seasonal_pricing=None):
        """Get the appropriate price based on whether the date falls in peak season"""
        if hotel_seasonal_pricing:
            for season in hotel_seasonal_pricing:
                if season.is_active and season.is_peak_season and season.is_date_in_range(date):
                    return self.peak_price
        return self.off_peak_price

    @classmethod
    def create_default_pricing(cls, hotel):
        """Create default pricing entries for a hotel"""
        for room_type, prices in cls.DEFAULT_PRICES.items():
            cls.objects.get_or_create(
                hotel=hotel,
                room_type=room_type,
                defaults={
                    'off_peak_price': prices['off_peak'],
                    'peak_price': prices['peak'],
                    'currency': 'GBP',
                    'is_active': True,
                }
            )


class SeasonalPricing(models.Model):
    """Date-range based season definitions (Peak/Off-Peak)"""
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='seasonal_pricing')
    season_name = models.CharField(max_length=100, help_text="e.g., 'Summer Peak', 'Christmas Peak', 'Winter Off-Peak'")
    start_date = models.DateField()
    end_date = models.DateField()
    is_peak_season = models.BooleanField(default=False, help_text="If true, peak prices apply during this period")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_date']
        verbose_name_plural = 'seasonal pricing'

    def __str__(self):
        season_type = "Peak" if self.is_peak_season else "Off-Peak"
        return f"{self.season_name} ({season_type}: {self.start_date} to {self.end_date})"

    def is_date_in_range(self, date):
        """Check if a date falls within this seasonal period"""
        return self.start_date <= date <= self.end_date


class HotelPolicy(models.Model):
    """Hotel policies (cancellation, check-in/out, house rules, etc.)"""
    POLICY_TYPE_CHOICES = [
        ('cancellation', 'Cancellation Policy'),
        ('check_in_out', 'Check-in/Check-out Policy'),
        ('payment', 'Payment Policy'),
        ('house_rules', 'House Rules'),
        ('age_restriction', 'Age Restriction Policy'),
        ('damage_deposit', 'Damage & Deposit Policy'),
        ('special_requests', 'Special Requests Policy'),
    ]

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='policies')
    policy_type = models.CharField(max_length=50, choices=POLICY_TYPE_CHOICES)
    title = models.CharField(max_length=200)
    description = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['policy_type', 'title']
        verbose_name_plural = 'hotel policies'

    def __str__(self):
        return f"{self.title} - {self.hotel.name}"


class AncillaryService(models.Model):
    """Additional services available at the hotel (airport transfer, breakfast, spa, etc.)"""
    SERVICE_TYPE_CHOICES = [
        ('airport_transfer', 'Airport Transfer'),
        ('transport', 'Transport / Transfer'),
        ('breakfast', 'Breakfast'),
        ('spa', 'Spa Access'),
        ('jacuzzi', 'Jacuzzi'),
        ('late_checkout', 'Late Checkout'),
        ('parking', 'Parking'),
        ('minibar', 'Minibar'),
        ('laundry', 'Laundry'),
        ('room_service', 'Room Service'),
        ('tours', 'Tours & Trips'),
        ('entertainment', 'Entertainment & Activities'),
        ('special_request', 'Special Guest Request'),
        ('other', 'Other'),
    ]

    PRICING_TYPE_CHOICES = [
        ('per_booking', 'Per Booking'),
        ('per_person', 'Per Person'),
        ('per_person_per_day', 'Per Person Per Day'),
        ('per_day', 'Per Day'),
        ('one_time', 'One Time'),
    ]

    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='ancillary_services')
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    service_type = models.CharField(max_length=50, choices=SERVICE_TYPE_CHOICES)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='GBP')
    pricing_type = models.CharField(max_length=30, choices=PRICING_TYPE_CHOICES, default='one_time')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['service_type', 'name']
        verbose_name_plural = 'ancillary services'

    def __str__(self):
        return f"{self.name} - {self.hotel.name} ({self.currency} {self.price})"

    def calculate_charge(self, quantity=1, days=1, persons=1):
        """Calculate the total charge based on pricing type"""
        base_price = float(self.price)
        if self.pricing_type == 'per_booking':
            return base_price
        elif self.pricing_type == 'per_person':
            return base_price * persons
        elif self.pricing_type == 'per_person_per_day':
            return base_price * persons * days
        elif self.pricing_type == 'per_day':
            return base_price * days
        else:  # one_time
            return base_price * quantity


