# Edited By
# -> Ismail Wasiu Abdul Samad, UWE ID: 24050765

from rest_framework import serializers
from .models import Payment, Invoice, InvoiceItem, BookingServiceCharge, CancellationFee, SavedCard


class PaymentSerializer(serializers.ModelSerializer):
    gateway_checkout_active = serializers.SerializerMethodField()

    def get_gateway_checkout_active(self, obj):
        response = obj.gateway_response if isinstance(obj.gateway_response, dict) else {}
        return bool(response.get('checkout_session_id'))

    class Meta:
        model = Payment
        fields = [
            'id', 'booking', 'invoice', 'payment_reference', 'amount', 'currency',
            'status', 'transaction_id', 'description', 'gateway_checkout_active',
            'processed_by', 'processed_at', 'refund_amount', 'refund_reason',
            'refunded_at', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'payment_reference', 'status', 'transaction_id', 'processed_by',
            'processed_at', 'refund_amount', 'refund_reason', 'refunded_at',
            'created_at', 'updated_at'
        ]


class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = [
            'id', 'item_type', 'description', 'quantity', 'unit_price',
            'total_price', 'date', 'service', 'created_at'
        ]
        read_only_fields = ['created_at']


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    balance_due = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    credit_balance = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Invoice
        fields = [
            'id', 'booking', 'invoice_number', 'subtotal', 'tax_amount',
            'discount_amount', 'total_amount', 'amount_paid', 'balance_due', 'credit_balance',
            'currency', 'status', 'issued_date', 'due_date', 'guest_name',
            'guest_email', 'guest_address', 'hotel_name', 'hotel_address',
            'notes', 'items', 'created_at', 'updated_at'
        ]
        read_only_fields = ['invoice_number', 'created_at', 'updated_at']


class BookingServiceChargeSerializer(serializers.ModelSerializer):
    service_name_display = serializers.CharField(source='service.name', read_only=True)

    class Meta:
        model = BookingServiceCharge
        fields = [
            'id', 'booking', 'service', 'service_name', 'service_name_display',
            'quantity', 'persons', 'days', 'unit_price', 'total_price',
            'date_added', 'notes', 'added_by', 'created_at'
        ]
        read_only_fields = [
            'service_name', 'unit_price', 'total_price', 'date_added',
            'added_by', 'created_at'
        ]


class CancellationFeeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CancellationFee
        fields = [
            'id', 'booking', 'fee_type', 'fee_percentage', 'fee_amount',
            'first_night_rate', 'days_before_checkin', 'cancellation_date',
            'waived', 'waived_reason', 'waived_by', 'created_at'
        ]
        read_only_fields = ['created_at']


class CreateInvoiceSerializer(serializers.Serializer):
    """Serializer for creating an invoice from a booking"""
    booking_id = serializers.IntegerField()
    include_service_charges = serializers.BooleanField(default=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class SavedCardSerializer(serializers.ModelSerializer):
    """Serializer for displaying saved cards (read-only sensitive fields)"""
    display_name = serializers.CharField(read_only=True)
    expiry_display = serializers.CharField(read_only=True)
    is_expired = serializers.BooleanField(read_only=True)

    class Meta:
        model = SavedCard
        fields = [
            'id', 'card_type', 'last_four', 'card_nickname',
            'cardholder_name', 'expiry_display', 'is_default',
            'is_active', 'is_expired', 'display_name', 'created_at'
        ]
        read_only_fields = ['id', 'card_type', 'last_four', 'created_at']


class SavedCardUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating saved card preferences"""
    class Meta:
        model = SavedCard
        fields = ['card_nickname', 'is_default', 'is_active']
