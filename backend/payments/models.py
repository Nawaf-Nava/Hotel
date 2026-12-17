# Edited By
# -> Ismail Wasiu Abdul Samad, UWE ID: 24050765

import uuid
from decimal import Decimal, InvalidOperation
from datetime import date, timedelta
from django.db import models
from django.conf import settings
from django.utils import timezone
from core.fields import EncryptedCharField


class Payment(models.Model):
    """Payment transactions for bookings"""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
        ('partially_refunded', 'Partially Refunded'),
    ]

    booking = models.ForeignKey('bookings.Booking', on_delete=models.CASCADE, related_name='payments')
    # Explicit invoice allocation prevents payments/refunds from being applied
    # to an arbitrary (for example, most recently created) invoice.
    invoice = models.ForeignKey(
        'payments.Invoice', on_delete=models.PROTECT,
        related_name='payments', null=True, blank=True,
    )
    payment_reference = models.CharField(max_length=50, unique=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='GBP')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pending')

    # Transaction details
    transaction_id = models.CharField(max_length=100, blank=True)
    gateway_response = models.JSONField(null=True, blank=True)

    # Metadata
    description = models.TextField(blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='processed_payments'
    )
    processed_at = models.DateTimeField(null=True, blank=True)

    # Refund tracking
    refund_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    refund_reason = models.TextField(blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Payment {self.payment_reference} - {self.currency} {self.amount} ({self.status})"

    def save(self, *args, **kwargs):
        if not self.payment_reference:
            self.payment_reference = self.generate_payment_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_payment_reference():
        """Generate a unique payment reference"""
        while True:
            reference = f"PAY-{uuid.uuid4().hex[:10].upper()}"
            if not Payment.objects.filter(payment_reference=reference).exists():
                return reference

    def process_payment(self, staff_user=None):
        """Mark payment as completed"""
        self.status = 'completed'
        self.processed_at = timezone.now()
        if staff_user:
            self.processed_by = staff_user
        self.save()

        # Update booking payment status
        self._update_booking_payment_status()
        return True

    def process_refund(self, amount, reason, staff_user=None):
        """Process a (partial) refund against the remaining refundable amount."""
        try:
            amount = Decimal(str(amount)).quantize(Decimal('0.01'))
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("Invalid refund amount")
        if amount <= 0:
            raise ValueError("Refund amount must be positive")
        remaining = (Decimal(self.amount) - Decimal(self.refund_amount or 0)).quantize(
            Decimal('0.01')
        )
        if amount > remaining:
            raise ValueError("Refund amount exceeds available amount")

        self.refund_amount = (Decimal(self.refund_amount or 0) + amount).quantize(
            Decimal('0.01')
        )
        self.refund_reason = reason
        self.refunded_at = timezone.now()

        if self.refund_amount >= Decimal(self.amount):
            self.status = 'refunded'
        else:
            self.status = 'partially_refunded'

        self.save()
        return True

    def _update_booking_payment_status(self):
        """Reconcile the booking's payment state against its current amount due."""
        sync_booking_payment_status(self.booking)


def sync_booking_payment_status(booking):
    """Recalculate payment status after payments, refunds, or booking charges change."""
    total_paid = sum(
        (
            payment.amount - payment.refund_amount
            for payment in booking.payments.filter(
                status__in=['completed', 'partially_refunded']
            )
        ),
        Decimal('0.00'),
    )

    if total_paid >= booking.amount_due and total_paid > 0:
        new_status = 'paid'
    elif total_paid > 0:
        new_status = 'partial'
    elif booking.payments.filter(status='pending').exists():
        new_status = 'pending'
    elif booking.payments.filter(
        status__in=['refunded', 'partially_refunded']
    ).exists():
        new_status = 'refunded'
    else:
        new_status = 'pending'

    if booking.payment_status != new_status:
        booking.payment_status = new_status
        booking.save(update_fields=['payment_status'])
    return new_status


class Invoice(models.Model):
    """Invoice for bookings with itemized charges"""
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('issued', 'Issued'),
        ('paid', 'Paid'),
        ('partially_paid', 'Partially Paid'),
        ('overdue', 'Overdue'),
        ('cancelled', 'Cancelled'),
    ]

    booking = models.ForeignKey('bookings.Booking', on_delete=models.CASCADE, related_name='invoices')
    invoice_number = models.CharField(max_length=50, unique=True, blank=True)

    # Amounts
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='GBP')

    # Status and dates
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    issued_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)

    # Guest information (snapshot at invoice creation)
    guest_name = models.CharField(max_length=200)
    guest_email = models.EmailField()
    guest_address = models.TextField(blank=True)

    # Hotel information
    hotel_name = models.CharField(max_length=200)
    hotel_address = models.TextField()

    # Notes
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Invoice {self.invoice_number} - {self.currency} {self.total_amount}"

    def save(self, *args, **kwargs):
        if not self.invoice_number:
            self.invoice_number = self.generate_invoice_number()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_invoice_number():
        """Generate a unique invoice number"""
        today = date.today()
        prefix = f"INV-{today.strftime('%Y%m')}"

        # Find the last invoice number for this month
        last_invoice = Invoice.objects.filter(
            invoice_number__startswith=prefix
        ).order_by('-invoice_number').first()

        if last_invoice:
            try:
                last_num = int(last_invoice.invoice_number.split('-')[-1])
                new_num = last_num + 1
            except ValueError:
                new_num = 1
        else:
            new_num = 1

        return f"{prefix}-{new_num:04d}"

    def calculate_totals(self):
        """Recalculate invoice totals and settlement status from line items."""
        items = self.items.all()
        self.subtotal = sum(
            (Decimal(item.total_price) for item in items),
            Decimal('0.00'),
        )
        self.total_amount = (
            self.subtotal + self.tax_amount - self.discount_amount
        )
        if self.amount_paid > 0 and self.amount_paid >= self.total_amount:
            self.status = 'paid'
        elif self.amount_paid > 0:
            self.status = 'partially_paid'
        elif self.issued_date:
            self.status = 'issued'
        else:
            self.status = 'draft'
        self.save(update_fields=[
            'subtotal', 'total_amount', 'status', 'updated_at',
        ])

    def issue(self):
        """Issue the invoice"""
        self.status = 'issued'
        self.issued_date = date.today()
        if not self.due_date:
            self.due_date = date.today() + timedelta(days=14)
        self.save()

    def mark_paid(self, amount=None):
        """Mark invoice as paid"""
        if amount:
            self.amount_paid += Decimal(str(amount))
        else:
            self.amount_paid = self.total_amount

        if self.amount_paid >= self.total_amount:
            self.status = 'paid'
        else:
            self.status = 'partially_paid'
        self.save()

    @property
    def balance_due(self):
        """Return the non-negative amount still payable on this invoice."""
        return max(
            Decimal('0.00'),
            Decimal(self.total_amount or 0) - Decimal(self.amount_paid or 0),
        )

    @property
    def credit_balance(self):
        """Return payments held above the revised invoice total, pending refund/credit."""
        return max(
            Decimal('0.00'),
            Decimal(self.amount_paid or 0) - Decimal(self.total_amount or 0),
        )


class InvoiceItem(models.Model):
    """Individual line items on an invoice"""
    ITEM_TYPE_CHOICES = [
        ('room_charge', 'Room Charge'),
        ('ancillary_service', 'Ancillary Service'),
        ('cancellation_fee', 'Cancellation Fee'),
        ('late_checkout', 'Late Checkout'),
        ('damage_charge', 'Damage Charge'),
        ('minibar', 'Minibar'),
        ('restaurant', 'Restaurant Charge'),
        ('extra_service', 'Extra Service'),
        ('other', 'Other'),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    item_type = models.CharField(max_length=50, choices=ITEM_TYPE_CHOICES)
    description = models.CharField(max_length=500)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField(null=True, blank=True)

    # Reference to related objects
    service = models.ForeignKey(
        'hotels.AncillaryService',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoice_items'
    )
    # Traceability back to the originating order/service request so a reversal
    # can remove exactly the line that was added.
    source_type = models.CharField(max_length=40, blank=True, default='')
    source_id = models.PositiveBigIntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['item_type', 'created_at']
        indexes = [
            models.Index(fields=['source_type', 'source_id']),
        ]

    def __str__(self):
        return f"{self.description} - {self.total_price}"

    def save(self, *args, **kwargs):
        if not self.total_price:
            self.total_price = self.quantity * self.unit_price
        super().save(*args, **kwargs)


class BookingServiceCharge(models.Model):
    """Track ancillary services added to a booking"""
    booking = models.ForeignKey('bookings.Booking', on_delete=models.CASCADE, related_name='service_charges')
    service = models.ForeignKey('hotels.AncillaryService', on_delete=models.SET_NULL, null=True, related_name='booking_charges')
    service_name = models.CharField(max_length=200)  # Snapshot of service name
    quantity = models.PositiveIntegerField(default=1)
    persons = models.PositiveIntegerField(default=1)
    days = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    date_added = models.DateField(auto_now_add=True)
    notes = models.TextField(blank=True)
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='added_service_charges'
    )
    source_type = models.CharField(max_length=40, blank=True, default='')
    source_id = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['source_type', 'source_id']),
        ]

    def __str__(self):
        return f"{self.service_name} x{self.quantity} - {self.booking.booking_reference}"

    def save(self, *args, **kwargs):
        if self.service and not self.service_name:
            self.service_name = self.service.name
        if self.service and not self.unit_price:
            self.unit_price = self.service.price
        if not self.total_price:
            self.total_price = self.unit_price * self.quantity
        super().save(*args, **kwargs)


class CancellationFee(models.Model):
    """Track cancellation fees for cancelled bookings"""
    FEE_TYPE_CHOICES = [
        ('free', 'Free Cancellation'),
        ('partial', 'Partial Fee'),
        ('full_first_night', 'Full First Night'),
        ('full_booking', 'Full Booking Value'),
    ]

    booking = models.OneToOneField('bookings.Booking', on_delete=models.CASCADE, related_name='cancellation_fee')
    fee_type = models.CharField(max_length=30, choices=FEE_TYPE_CHOICES)
    fee_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    fee_amount = models.DecimalField(max_digits=10, decimal_places=2)
    first_night_rate = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    days_before_checkin = models.IntegerField()
    cancellation_date = models.DateTimeField()
    waived = models.BooleanField(default=False)
    waived_reason = models.TextField(blank=True)
    waived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='waived_cancellations'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Cancellation Fee - {self.booking.booking_reference} - {self.fee_amount}"

    @classmethod
    def calculate_fee(cls, booking):
        """Calculate the configured cancellation fee using server-side room rates."""
        cancellation_date = timezone.now()
        days_before = (booking.check_in_date - cancellation_date.date()).days

        # For multi-room reservations, the first-night amount is the sum of
        # each reserved room's nightly rate, not an average across the stay.
        booking_rooms = list(
            booking.booking_rooms.select_related('room')
        )
        if booking_rooms:
            from bookings.pricing import calculate_room_stay_price
            first_night_rate = Decimal('0.00')
            for booking_room in booking_rooms:
                if not (
                    booking_room.check_in_date
                    <= booking.check_in_date
                    < booking_room.check_out_date
                ):
                    continue
                if booking_room.room_id:
                    try:
                        first_night_amount, _ = calculate_room_stay_price(
                            booking_room.room,
                            booking.check_in_date,
                            booking.check_in_date + timedelta(days=1),
                        )
                    except (TypeError, ValueError):
                        first_night_amount = Decimal(
                            booking_room.price_per_night or 0
                        )
                else:
                    first_night_amount = Decimal(
                        booking_room.price_per_night or 0
                    )
                first_night_rate += first_night_amount
        else:
            first_night_rate = None
            try:
                from bookings.pricing import calculate_room_stay_price
                first_room = booking.room
                if first_room:
                    first_night_rate, _ = calculate_room_stay_price(
                        first_room,
                        booking.check_in_date,
                        booking.check_in_date + timedelta(days=1),
                    )
            except (TypeError, ValueError):
                first_night_rate = None

        if first_night_rate is None:
            nights = max(booking.number_of_nights, 1)
            first_night_rate = Decimal(booking.total_price or 0) / Decimal(nights)

        total_booking_value = Decimal(booking.total_price or 0)
        if days_before > 14:
            fee_type, fee_percentage, fee_amount = (
                'free', Decimal('0.00'), Decimal('0.00')
            )
        elif 3 <= days_before <= 14:
            fee_type, fee_percentage = 'partial', Decimal('50.00')
            fee_amount = (first_night_rate * Decimal('0.50')).quantize(Decimal('0.01'))
        elif 0 <= days_before < 3:
            fee_type, fee_percentage = 'full_first_night', Decimal('100.00')
            fee_amount = first_night_rate.quantize(Decimal('0.01'))
        else:
            fee_type, fee_percentage = 'full_booking', Decimal('100.00')
            fee_amount = total_booking_value.quantize(Decimal('0.01'))

        return {
            'fee_type': fee_type,
            'fee_percentage': fee_percentage,
            'fee_amount': fee_amount.quantize(Decimal('0.01')),
            'first_night_rate': first_night_rate.quantize(Decimal('0.01')),
            'days_before_checkin': days_before,
            'cancellation_date': cancellation_date,
        }

    @classmethod
    def create_for_booking(cls, booking, is_no_show=False):
        """Create a cancellation fee record once for a booking."""
        if is_no_show:
            fee_data = {
                'fee_type': 'full_booking',
                'fee_percentage': Decimal('100.00'),
                'fee_amount': Decimal(booking.total_price or 0).quantize(Decimal('0.01')),
                'first_night_rate': (
                    Decimal(booking.total_price or 0) / Decimal(max(booking.number_of_nights, 1))
                ).quantize(Decimal('0.01')),
                'days_before_checkin': 0,
                'cancellation_date': timezone.now(),
            }
        else:
            fee_data = cls.calculate_fee(booking)

        fee, _ = cls.objects.get_or_create(booking=booking, defaults=fee_data)
        return fee



class SavedCard(models.Model):
    """
    Saved payment cards for guests.

    For security (PCI compliance), we store:
    - Last 4 digits only (for display purposes)
    - Card type (for icon display)
    - Encrypted cardholder name
    - Encrypted expiry date
    - A unique token identifier (encrypted)

    We NEVER store:
    - Full card number
    - CVV/CVC
    """
    CARD_TYPE_CHOICES = [
        ('visa', 'Visa'),
        ('mastercard', 'Mastercard'),
        ('amex', 'American Express'),
        ('discover', 'Discover'),
        ('unknown', 'Unknown'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='saved_cards'
    )

    # Card display info (not sensitive)
    card_type = models.CharField(max_length=20, choices=CARD_TYPE_CHOICES, default='unknown')
    last_four = models.CharField(max_length=4)
    card_nickname = models.CharField(max_length=50, blank=True)

    # Encrypted sensitive data (max_length must accommodate encrypted values ~150+ chars)
    cardholder_name = EncryptedCharField(max_length=255)
    expiry_month = EncryptedCharField(max_length=255)  # Stored as "01"-"12"
    expiry_year = EncryptedCharField(max_length=255)   # Stored as "25", "26", etc.
    card_token = EncryptedCharField(max_length=500)    # Unique token for this card

    # Status
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_default', '-created_at']

    def __str__(self):
        return f"{self.get_card_type_display()} ending in {self.last_four}"

    def save(self, *args, **kwargs):
        # If this card is set as default, unset any other default cards for this user
        if self.is_default:
            SavedCard.objects.filter(
                user=self.user,
                is_default=True
            ).exclude(pk=self.pk).update(is_default=False)

        # Legacy local placeholder only. This is not a processor token and must never be used to charge a card.
        if not self.card_token:
            self.card_token = str(uuid.uuid4())

        super().save(*args, **kwargs)

    @property
    def display_name(self):
        """Return a display-friendly name for the card"""
        if self.card_nickname:
            return self.card_nickname
        return f"{self.get_card_type_display()} ****{self.last_four}"

    @property
    def expiry_display(self):
        """Return formatted expiry date for display"""
        return f"{self.expiry_month}/{self.expiry_year}"

    @property
    def is_expired(self):
        """Check if the card has expired"""
        from datetime import datetime
        try:
            exp_month = int(self.expiry_month)
            exp_year = int('20' + self.expiry_year)
            now = datetime.now()
            # Card expires at the end of the expiry month
            return (exp_year < now.year) or (exp_year == now.year and exp_month < now.month)
        except (ValueError, TypeError):
            return True

    @classmethod
    def detect_card_type(cls, card_number):
        """Detect card type from card number prefix"""
        num = card_number.replace(' ', '').replace('-', '')
        if num.startswith('4'):
            return 'visa'
        elif num.startswith(('51', '52', '53', '54', '55')) or (
            len(num) >= 4 and 2221 <= int(num[:4]) <= 2720
        ):
            return 'mastercard'
        elif num.startswith(('34', '37')):
            return 'amex'
        elif num.startswith(('6011', '65')) or (
            len(num) >= 6 and 622126 <= int(num[:6]) <= 622925
        ):
            return 'discover'
        return 'unknown'


class GatewayEvent(models.Model):
    """A verified, normalized payment-provider webhook event."""

    provider = models.CharField(max_length=50)
    event_id = models.CharField(max_length=200)
    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, related_name='gateway_events'
    )
    event_status = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3)
    transaction_id = models.CharField(max_length=100, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-received_at']
        constraints = [
            models.UniqueConstraint(
                fields=['provider', 'event_id'],
                name='unique_gateway_provider_event',
            ),
        ]

    def __str__(self):
        return f"{self.provider}:{self.event_id} ({self.event_status})"
