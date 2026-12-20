# Edited By
# -> Ismail Wasiu Abdul Samad, UWE ID: 24050765

from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from decimal import Decimal, InvalidOperation
import uuid

from .models import (
    Payment, Invoice, InvoiceItem, BookingServiceCharge, CancellationFee,
    SavedCard, GatewayEvent, sync_booking_payment_status,
)
from .gateways import GatewayNotConfigured, GatewayConfigurationError, get_payment_gateway, get_webhook_gateway
from .serializers import (
    PaymentSerializer, InvoiceSerializer, InvoiceItemSerializer,
    BookingServiceChargeSerializer, CancellationFeeSerializer,
    CreateInvoiceSerializer, SavedCardSerializer, SavedCardUpdateSerializer
)
from bookings.models import Booking
from hotels.models import AncillaryService
from core.permissions import (
    is_admin, is_manager, is_staff_role, can_manage_hotel,
)
from core.audit import log_event


def _scoped_bookings(user):
    """Return a Booking queryset limited to what the user may access."""
    from hotels.models import Hotel

    if not getattr(user, 'is_authenticated', False):
        return Booking.objects.none()
    if is_admin(user):
        return Booking.objects.all()
    if is_manager(user):
        return Booking.objects.filter(hotel__in=Hotel.objects.filter(manager=user))
    if is_staff_role(user):
        from core.permissions import accessible_hotels
        return Booking.objects.filter(hotel__in=accessible_hotels(user))
    return Booking.objects.filter(user=user)


def _require_staff(request):
    if not is_staff_role(request.user):
        raise PermissionDenied('Only hotel staff can perform this action.')


def _require_hotel_manager_or_staff(request, booking, manager_only=False):
    _require_staff(request)
    if manager_only and not (is_admin(request.user) or is_manager(request.user)):
        raise PermissionDenied('Only hotel managers or administrators can perform this action.')
    hotel = getattr(booking, 'hotel', None)
    if hotel is None and getattr(booking, 'room', None):
        hotel = booking.room.hotel
    if not can_manage_hotel(request.user, hotel):
        raise PermissionDenied('You do not have access to this hotel.')


def _sync_invoice_service_charge(charge, delete=False):
    """Keep an existing booking invoice aligned with a later staff add-on."""
    invoice = Invoice.objects.select_for_update().filter(
        booking=charge.booking
    ).exclude(status='cancelled').order_by('-created_at', '-id').first()
    if invoice is None:
        return

    line = invoice.items.filter(
        source_type=charge.source_type,
        source_id=charge.pk,
    ).first()
    delta = Decimal('0.00')
    if delete:
        if line:
            delta = -Decimal(line.total_price)
            line.delete()
    else:
        values = {
            'item_type': 'extra_service',
            'description': charge.service_name,
            'quantity': charge.quantity,
            'unit_price': charge.unit_price,
            'total_price': charge.total_price,
            'date': charge.date_added,
            'service': charge.service,
            'source_type': charge.source_type,
            'source_id': charge.pk,
        }
        if line:
            delta = Decimal(charge.total_price) - Decimal(line.total_price)
            for field, value in values.items():
                setattr(line, field, value)
            line.save(update_fields=list(values.keys()))
        else:
            InvoiceItem.objects.create(invoice=invoice, **values)
            delta = Decimal(charge.total_price)

    # Apply only the changed line amount so legacy invoices that predate
    # itemization retain their existing balance rather than being reset.
    updated_subtotal = max(
        Decimal('0.00'),
        Decimal(invoice.subtotal) + delta,
    )
    updated_total = (
        updated_subtotal + invoice.tax_amount - invoice.discount_amount
    )
    if Decimal(invoice.amount_paid) > updated_total:
        raise ValidationError({
            'invoice': 'This change would reduce the invoice below the amount already paid. Record the required refund or credit adjustment first.'
        })
    invoice.subtotal = updated_subtotal
    invoice.total_amount = updated_total
    if invoice.amount_paid > 0 and invoice.amount_paid >= invoice.total_amount:
        invoice.status = 'paid'
    elif invoice.amount_paid > 0:
        invoice.status = 'partially_paid'
    elif invoice.issued_date:
        invoice.status = 'issued'
    else:
        invoice.status = 'draft'
    invoice.save(update_fields=[
        'subtotal', 'total_amount', 'status', 'updated_at',
    ])


class PaymentViewSet(viewsets.ModelViewSet):
    """ViewSet for managing payments"""
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Payment.objects.filter(
            booking__in=_scoped_bookings(self.request.user)
        ).select_related('booking', 'processed_by')

        booking_id = self.request.query_params.get('booking')
        if booking_id:
            queryset = queryset.filter(booking_id=booking_id)

        payment_status = self.request.query_params.get('status')
        if payment_status:
            queryset = queryset.filter(status=payment_status)

        return queryset.order_by('-created_at')

    def create(self, request, *args, **kwargs):
        forbidden_fields = {
            'card_number', 'pan', 'cvv', 'cvc', 'expiry_date',
            'expiry_month', 'expiry_year', 'cardholder_name', 'saved_card_id',
        }
        supplied_fields = forbidden_fields.intersection(request.data.keys())
        if supplied_fields:
            raise ValidationError({
                'payment': 'Raw card data is not accepted. Use a configured hosted payment provider.'
            })

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = serializer.validated_data['booking']
        user = request.user

        is_owner = booking.user_id == user.id
        is_hotel_staff = is_staff_role(user) and can_manage_hotel(user, booking.hotel)
        if not (is_owner or is_hotel_staff):
            raise PermissionDenied('You can only initiate payments for your own bookings.')

        amount = serializer.validated_data['amount']
        if amount <= 0:
            raise ValidationError({'amount': 'Payment amount must be positive.'})

        invoice = serializer.validated_data.get('invoice')
        if invoice is not None and invoice.booking_id != booking.id:
            raise ValidationError({'invoice': 'Invoice must belong to the selected booking.'})
        if invoice is None:
            open_invoices = [
                item for item in Invoice.objects.filter(booking=booking).exclude(status='cancelled')
                if item.balance_due > 0
            ]
            if len(open_invoices) > 1:
                raise ValidationError({
                    'invoice': 'This booking has multiple outstanding invoices. Select the invoice to pay.'
                })
            invoice = open_invoices[0] if open_invoices else None

        # Serialize payment initiation per booking to prevent concurrent
        # requests from reserving more than the outstanding balance.
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(pk=booking.pk)
            total_paid = sum(
                (p.amount - p.refund_amount)
                for p in booking.payments.filter(
                    status__in=['completed', 'partially_refunded']
                )
            )
            outstanding = max(
                Decimal('0.00'),
                booking.amount_due - total_paid,
            )
            if amount > outstanding:
                raise ValidationError(
                    {'amount': 'Payment amount cannot exceed the outstanding balance.'}
                )

            if invoice is not None:
                invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
                if invoice.booking_id != booking.id or invoice.status == 'cancelled':
                    raise ValidationError({'invoice': 'Selected invoice is not payable.'})
                if amount > invoice.balance_due:
                    raise ValidationError({'amount': 'Payment amount cannot exceed this invoice balance.'})

            # Creating a payment only initiates a payment attempt. It must not
            # mark money as received; a verified gateway result or an
            # authorized staff confirmation is required for settlement.
            payment = serializer.save(
                booking=booking,
                invoice=invoice,
                status='pending',
                processed_by=None,
                processed_at=None,
                transaction_id='',
            )
            log_event(
                request,
                action='payment_initiated',
                target=payment,
                hotel=booking.hotel,
                description=(
                    f'Payment {payment.payment_reference} of {payment.amount} '
                    f'initiated for booking {booking.booking_reference}'
                ),
                metadata={
                    'booking_id': booking.id,
                    'amount': str(amount),
                    'payment_status': 'pending',
                },
            )

        response_data = PaymentSerializer(payment).data
        return Response(
            response_data,
            status=status.HTTP_201_CREATED,
            headers=self.get_success_headers(response_data),
        )

    @action(detail=True, methods=['post'])
    def checkout(self, request, pk=None):
        """Create a hosted checkout session through the configured provider."""
        payment = self.get_object()
        if payment.status != 'pending':
            raise ValidationError({'payment': 'Only pending payments can start checkout.'})

        success_url = getattr(settings, 'PAYMENT_SUCCESS_URL', '')
        cancel_url = getattr(settings, 'PAYMENT_CANCEL_URL', '')
        from urllib.parse import urlsplit
        if (
            not success_url or not cancel_url
            or any(
                urlsplit(value).scheme != 'https' or not urlsplit(value).netloc
                for value in (success_url, cancel_url)
            )
        ):
            return Response(
                {'detail': 'Valid HTTPS hosted-checkout return URLs are not configured.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            gateway = get_payment_gateway()
            session = gateway.create_checkout_session(
                payment=payment,
                success_url=success_url,
                cancel_url=cancel_url,
                idempotency_key=payment.payment_reference,
            )
        except GatewayNotConfigured as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except GatewayConfigurationError:
            return Response(
                {'detail': 'The configured payment provider is invalid.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            # Provider errors must not leak credentials, signatures, or raw responses.
            return Response(
                {'detail': 'The payment provider could not create a checkout session.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        checkout_url = getattr(session, 'checkout_url', '')
        session_id = getattr(session, 'provider_session_id', '')
        parsed_url = urlsplit(checkout_url)
        if (
            not session_id
            or len(session_id) > 200
            or parsed_url.scheme != 'https'
            or not parsed_url.netloc
        ):
            return Response(
                {'detail': 'The payment provider returned an invalid checkout session.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        with transaction.atomic():
            locked_payment = Payment.objects.select_for_update().get(pk=payment.pk)
            if locked_payment.status != 'pending':
                raise ValidationError({'payment': 'Payment is no longer pending.'})
            locked_payment.gateway_response = {
                'provider': getattr(gateway, 'provider_name', ''),
                'checkout_session_id': session_id,
            }
            locked_payment.save(update_fields=['gateway_response', 'updated_at'])

        return Response({
            'payment_reference': payment.payment_reference,
            'checkout_url': checkout_url,
            'expires_at': getattr(session, 'expires_at', None),
        }, status=status.HTTP_200_OK)

    def update(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('Payments cannot be modified after creation.')
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('Payments cannot be modified after creation.')
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('Only administrators can delete payments.')
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def process(self, request, pk=None):
        """Confirm settlement of a pending payment by authorized hotel staff."""
        payment = self.get_object()
        _require_hotel_manager_or_staff(request, payment.booking)

        with transaction.atomic():
            # Lock both records so duplicate or concurrent confirmations
            # cannot settle the same payment twice or overpay a booking.
            payment = Payment.objects.select_for_update().get(pk=payment.pk)
            booking = Booking.objects.select_for_update().get(pk=payment.booking_id)
            payment.booking = booking

            if payment.status != 'pending':
                return Response(
                    {'error': 'Only pending payments can be processed'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            if (
                isinstance(payment.gateway_response, dict)
                and payment.gateway_response.get('checkout_session_id')
            ):
                return Response(
                    {'error': 'Hosted-checkout payments must be settled by a verified provider webhook, not manual confirmation.'},
                    status=status.HTTP_409_CONFLICT
                )

            total_paid = sum(
                (p.amount - p.refund_amount)
                for p in booking.payments.filter(
                    status__in=['completed', 'partially_refunded']
                )
            )
            outstanding = max(
                Decimal('0.00'),
                booking.amount_due - total_paid,
            )
            if payment.amount > outstanding:
                return Response(
                    {'error': 'Payment exceeds the remaining booking balance.'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            invoice = None
            if payment.invoice_id:
                invoice = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
            else:
                # Legacy pending payments have no allocation. Resolve only when
                # there is exactly one outstanding invoice; never guess by date.
                open_invoices = [
                    item for item in Invoice.objects.select_for_update().filter(
                        booking=booking
                    ).exclude(status='cancelled')
                    if item.balance_due > 0
                ]
                if len(open_invoices) > 1:
                    return Response(
                        {'error': 'This legacy payment must be explicitly allocated to an invoice before settlement.'},
                        status=status.HTTP_409_CONFLICT
                    )
                if open_invoices:
                    invoice = open_invoices[0]
                    payment.invoice = invoice
                    payment.save(update_fields=['invoice', 'updated_at'])

            if invoice is not None:
                if invoice.booking_id != booking.id or invoice.status == 'cancelled':
                    return Response(
                        {'error': 'The payment invoice is no longer payable.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                if payment.amount > invoice.balance_due:
                    return Response(
                        {'error': 'Payment exceeds the selected invoice balance.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                # This endpoint is a staff confirmation workflow, not an online
                # gateway integration. A gateway transaction ID must come from
                # the actual provider callback, never a fabricated local value.
                payment.process_payment(staff_user=request.user)
                invoice.mark_paid(payment.amount)
            else:
                # Preserve the existing manual settlement workflow for bookings
                # that do not yet have an invoice generated.
                payment.process_payment(staff_user=request.user)
            log_event(
                request,
                action='payment_process',
                target=payment,
                hotel=booking.hotel,
                description=(
                    f'Payment {payment.payment_reference} confirmed by '
                    f'{request.user.username}'
                ),
                metadata={
                    'booking_id': booking.id,
                    'amount': str(payment.amount),
                    'confirmation_type': 'staff',
                },
            )

        return Response(PaymentSerializer(payment).data)

    @action(detail=True, methods=['post'])
    def refund(self, request, pk=None):
        """Record a manager-approved refund against a settled payment."""
        payment = self.get_object()
        _require_hotel_manager_or_staff(request, payment.booking, manager_only=True)

        try:
            raw_amount = request.data.get('amount')
            refund_amount = Decimal(
                str(payment.amount if raw_amount in (None, '') else raw_amount)
            )
            if not refund_amount.is_finite():
                raise InvalidOperation
            refund_amount = refund_amount.quantize(Decimal('0.01'))
        except (InvalidOperation, TypeError, ValueError):
            return Response(
                {'error': 'Invalid refund amount'},
                status=status.HTTP_400_BAD_REQUEST
            )

        refund_reason = str(request.data.get('reason', '')).strip()
        if len(refund_reason) > 2000:
            return Response(
                {'error': 'Refund reason must not exceed 2000 characters.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if refund_amount <= 0:
            return Response(
                {'error': 'Refund amount must be positive'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                # Lock in the same order used by payment settlement. This
                # serializes concurrent refunds and prevents a stale balance
                # check from approving the same refundable amount twice.
                payment = Payment.objects.select_for_update().select_related(
                    'booking'
                ).get(pk=payment.pk)
                booking = Booking.objects.select_for_update().get(
                    pk=payment.booking_id
                )
                payment.booking = booking

                if payment.status not in ['completed', 'partially_refunded']:
                    return Response(
                        {'error': 'Only completed payments can be refunded'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                remaining = (
                    Decimal(payment.amount) -
                    Decimal(payment.refund_amount or 0)
                ).quantize(Decimal('0.01'))
                if refund_amount > remaining:
                    return Response(
                        {'error': 'Refund amount cannot exceed the remaining refundable amount'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                invoice = None
                if payment.invoice_id:
                    invoice = Invoice.objects.select_for_update().get(
                        pk=payment.invoice_id
                    )
                else:
                    # A legacy payment can be inferred only when one invoice
                    # has a refundable paid balance. Multiple candidates are
                    # ambiguous and must be reconciled by an administrator.
                    paid_invoices = list(
                        Invoice.objects.select_for_update().filter(
                            booking=booking, amount_paid__gt=0
                        ).exclude(status='cancelled')
                    )
                    if len(paid_invoices) > 1:
                        return Response(
                            {'error': 'This legacy payment is not allocated to a unique invoice. Reconcile it before refunding.'},
                            status=status.HTTP_409_CONFLICT
                        )
                    if paid_invoices:
                        invoice = paid_invoices[0]
                        payment.invoice = invoice
                        payment.save(update_fields=['invoice', 'updated_at'])

                if invoice is not None and invoice.status == 'cancelled':
                    return Response(
                        {'error': 'A cancelled invoice cannot receive a refund allocation.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                if invoice is not None and refund_amount > invoice.amount_paid:
                    return Response(
                        {'error': 'Refund exceeds the amount recorded as paid on the linked invoice.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                payment.process_refund(
                    refund_amount, refund_reason, staff_user=request.user
                )
                payment._update_booking_payment_status()

                if invoice is not None:
                    invoice.amount_paid = (
                        Decimal(invoice.amount_paid) - refund_amount
                    ).quantize(Decimal('0.01'))
                    if invoice.amount_paid > 0 and invoice.amount_paid >= invoice.total_amount:
                        invoice.status = 'paid'
                    elif invoice.amount_paid > 0:
                        invoice.status = 'partially_paid'
                    elif invoice.issued_date:
                        invoice.status = 'issued'
                    else:
                        invoice.status = 'draft'
                    invoice.save(
                        update_fields=['amount_paid', 'status', 'updated_at']
                    )

                log_event(
                    request,
                    action='payment_refund',
                    target=payment,
                    hotel=booking.hotel,
                    description=(
                        f'Manual refund of {refund_amount} recorded for '
                        f'payment {payment.payment_reference}'
                    ),
                    severity='warning',
                    metadata={
                        'booking_id': booking.id,
                        'refund_amount': str(refund_amount),
                        'remaining_after': str(
                            Decimal(payment.amount) - Decimal(payment.refund_amount)
                        ),
                        'reason': refund_reason,
                        'confirmation_type': 'staff_manual',
                        'gateway_refund': False,
                    },
                )
        except ValueError as exc:
            return Response(
                {'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST
            )

        return Response(PaymentSerializer(payment).data)


class InvoiceViewSet(viewsets.ModelViewSet):
    """ViewSet for managing invoices"""
    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = Invoice.objects.filter(
            booking__in=_scoped_bookings(self.request.user)
        ).select_related('booking').prefetch_related('items')

        booking_id = self.request.query_params.get('booking')
        if booking_id:
            queryset = queryset.filter(booking_id=booking_id)

        invoice_status = self.request.query_params.get('status')
        if invoice_status:
            queryset = queryset.filter(status=invoice_status)

        return queryset.order_by('-created_at')

    def create(self, request, *args, **kwargs):
        _require_staff(request)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = serializer.validated_data.get('booking')
        if booking is None:
            raise ValidationError({'booking': 'A booking is required.'})

        with transaction.atomic():
            booking = Booking.objects.select_for_update(of=('self',)).select_related(
                'hotel', 'room', 'room__hotel'
            ).get(pk=booking.pk)
            hotel = booking.hotel or (booking.room.hotel if booking.room else None)
            if not can_manage_hotel(request.user, hotel):
                raise PermissionDenied('You do not have access to this hotel.')
            if Invoice.objects.filter(booking=booking).exists():
                return Response(
                    {'error': 'Invoice already exists for this booking'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        _require_hotel_manager_or_staff(request, self.get_object().booking)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        _require_hotel_manager_or_staff(request, self.get_object().booking)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        invoice = self.get_object()
        _require_hotel_manager_or_staff(request, invoice.booking, manager_only=True)
        if invoice.payments.exists():
            return Response(
                {'error': 'An invoice linked to payment records cannot be deleted. Issue a credit or cancellation adjustment instead.'},
                status=status.HTTP_409_CONFLICT
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=['post'])
    def generate(self, request):
        """Generate an itemized invoice for a booking (staff only)"""
        _require_staff(request)
        serializer = CreateInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking_id = serializer.validated_data['booking_id']
        include_service_charges = serializer.validated_data.get('include_service_charges', True)
        notes = serializer.validated_data.get('notes', '')

        try:
            booking = Booking.objects.select_related(
                'user', 'hotel', 'room', 'room__hotel'
            ).prefetch_related('booking_rooms__room').get(id=booking_id)
        except Booking.DoesNotExist:
            return Response(
                {'error': 'Booking not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        hotel = booking.hotel or (booking.room.hotel if booking.room else None)
        if not can_manage_hotel(request.user, hotel):
            raise PermissionDenied('You do not have access to this hotel.')

        guest = booking.user
        guest_name = guest.get_full_name() or guest.username
        guest_address = ' '.join(filter(None, [
            getattr(guest, 'address', ''),
            getattr(guest, 'city', ''),
            getattr(guest, 'postal_code', ''),
            getattr(guest, 'country', ''),
        ])).strip()
        hotel_name = hotel.name if hotel else 'Hotel'
        hotel_address = ''
        if hotel:
            hotel_address = ' '.join(filter(None, [
                hotel.address, hotel.city, hotel.country
            ])).strip() or hotel.location

        nights = max(booking.number_of_nights, 1)

        with transaction.atomic():
            # Serialize invoice generation per booking. The existence check
            # must happen after acquiring the booking row lock so concurrent
            # requests cannot create duplicate invoices.
            booking = Booking.objects.select_for_update(of=('self',)).select_related(
                'user', 'hotel', 'room', 'room__hotel'
            ).prefetch_related('booking_rooms__room').get(pk=booking.pk)
            hotel = booking.hotel or (booking.room.hotel if booking.room else None)
            if not can_manage_hotel(request.user, hotel):
                raise PermissionDenied('You do not have access to this hotel.')
            if Invoice.objects.filter(booking=booking).exists():
                return Response(
                    {'error': 'Invoice already exists for this booking'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            invoice = Invoice.objects.create(
                booking=booking,
                subtotal=Decimal('0.00'),
                tax_amount=Decimal('0.00'),
                discount_amount=(
                    Decimal('0.00')
                    if booking.status in ['cancelled', 'no_show']
                    else (booking.discount_amount or Decimal('0.00'))
                ),
                total_amount=Decimal('0.00'),
                guest_name=guest_name,
                guest_email=guest.email or '',
                guest_address=guest_address,
                hotel_name=hotel_name,
                hotel_address=hotel_address or 'N/A',
                notes=notes,
            )

            subtotal = Decimal('0.00')
            booking_rooms = list(booking.booking_rooms.select_related('room'))
            if booking_rooms and booking.status not in ['cancelled', 'no_show']:
                for br in booking_rooms:
                    br_nights = br.number_of_nights or nights
                    rate = br.price_per_night
                    line_total = br.total_price
                    room_label = br.room_type_category or (
                        br.room.room_type_category if br.room else 'Room'
                    )
                    room_number = br.room.room_number if br.room else ''
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        item_type='room_charge',
                        description=f"{room_label} Room {room_number} - {br_nights} night(s)".strip(),
                        quantity=br_nights,
                        unit_price=rate,
                        total_price=line_total,
                        date=br.check_in_date or booking.check_in_date,
                    )
                    subtotal += line_total
            elif not booking_rooms and booking.status not in ['cancelled', 'no_show']:
                # Legacy single-room bookings may store the gross booking
                # subtotal (room plus originally selected ancillary services)
                # without BookingRoom rows. Separate those original services
                # from the room line before adding service lines below.
                gross_booking_total = booking.subtotal_price or booking.total_price
                initial_service_total = sum(
                    (
                        charge.total_price
                        for charge in BookingServiceCharge.objects.filter(
                            booking=booking, source_type='booking_selection'
                        )
                    ),
                    Decimal('0.00'),
                )
                room_total = max(
                    Decimal('0.00'),
                    gross_booking_total - initial_service_total,
                )
                room_description = (
                    f"{booking.room.room_type_category} Room "
                    f"{booking.room.room_number} - {nights} night(s)"
                    if booking.room else f"Room charges - {nights} night(s)"
                )
                InvoiceItem.objects.create(
                    invoice=invoice,
                    item_type='room_charge',
                    description=room_description,
                    quantity=nights,
                    unit_price=(room_total / nights) if nights else room_total,
                    total_price=room_total,
                    date=booking.check_in_date,
                )
                subtotal += room_total

            item_type_by_source = {
                'restaurant_order': 'restaurant',
                'service_request': 'extra_service',
            }
            service_charges = BookingServiceCharge.objects.filter(booking=booking)
            if booking.status in ['cancelled', 'no_show']:
                # Reservation-selected services are reversed with the stay.
                # Only separately consumed services remain billable, unless
                # the caller explicitly excluded service charges altogether.
                service_charges = (
                    service_charges.exclude(source_type='booking_selection')
                    if include_service_charges
                    else service_charges.none()
                )
            elif not include_service_charges:
                # For active stays, preserve booking-selected services while
                # excluding later add-ons when requested.
                service_charges = service_charges.filter(source_type='booking_selection')
            for charge in service_charges:
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        item_type=item_type_by_source.get(
                            charge.source_type, 'ancillary_service'
                        ),
                        description=charge.service_name,
                        quantity=charge.quantity,
                        unit_price=charge.unit_price,
                        total_price=charge.total_price,
                        date=charge.date_added,
                        service=charge.service,
                        source_type=charge.source_type,
                        source_id=charge.source_id,
                    )
                    subtotal += charge.total_price

            if booking.additional_charges and booking.additional_charges > 0:
                checkout_date = (
                    booking.checked_out_at.date()
                    if booking.checked_out_at else booking.check_out_date
                )
                InvoiceItem.objects.create(
                    invoice=invoice,
                    item_type='other',
                    description='Additional checkout charges',
                    quantity=1,
                    unit_price=booking.additional_charges,
                    total_price=booking.additional_charges,
                    date=checkout_date,
                )
                subtotal += booking.additional_charges

            try:
                cancellation_fee = CancellationFee.objects.get(booking=booking, waived=False)
                InvoiceItem.objects.create(
                    invoice=invoice,
                    item_type='cancellation_fee',
                    description=f"Cancellation Fee ({cancellation_fee.get_fee_type_display()})",
                    quantity=1,
                    unit_price=cancellation_fee.fee_amount,
                    total_price=cancellation_fee.fee_amount,
                    date=cancellation_fee.cancellation_date.date(),
                )
                subtotal += cancellation_fee.fee_amount
            except CancellationFee.DoesNotExist:
                pass

            invoice.subtotal = subtotal
            invoice.total_amount = subtotal + invoice.tax_amount - invoice.discount_amount
            invoice.save(update_fields=['subtotal', 'total_amount'])
            # Generating an invoice is the staff action that issues it.
            # Draft invoices are reserved for manually prepared records.
            invoice.issue()
            log_event(
                request,
                action='invoice_generate',
                target=invoice,
                hotel=hotel,
                description=f'Invoice {invoice.invoice_number} generated for booking {booking.booking_reference}',
                metadata={'booking_id': booking.id, 'total': str(invoice.total_amount)},
            )

        return Response(InvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def send_email(self, request, pk=None):
        """Send the invoice to the guest email address on record."""
        invoice = self.get_object()
        _require_hotel_manager_or_staff(request, invoice.booking)
        recipient = (invoice.guest_email or '').strip()
        if not recipient:
            raise ValidationError({'guest_email': 'Invoice has no guest email address.'})

        lines = [
            f'Invoice {invoice.invoice_number}',
            f'Issue date: {invoice.issued_date or invoice.created_at.date()}',
            f'Due date: {invoice.due_date or "Due on receipt"}',
            f'Hotel: {invoice.hotel_name}',
            f'Hotel address: {invoice.hotel_address}',
            f'Guest: {invoice.guest_name}',
            f'Guest email: {invoice.guest_email}',
            '',
            'Charges:',
        ]
        for item in invoice.items.all():
            lines.append(
                f'- {item.description} | Qty: {item.quantity} | '
                f'Unit: {invoice.currency} {item.unit_price} | '
                f'Total: {invoice.currency} {item.total_price}'
            )
        lines.extend([
            '',
            f'Subtotal: {invoice.currency} {invoice.subtotal}',
            f'Discount: {invoice.currency} {invoice.discount_amount}',
            f'Tax: {invoice.currency} {invoice.tax_amount}',
            f'Total: {invoice.currency} {invoice.total_amount}',
            f'Amount paid: {invoice.currency} {invoice.amount_paid}',
            f'Balance due: {invoice.currency} {invoice.balance_due}',
            f'Status: {invoice.get_status_display()}',
        ])
        try:
            sent = send_mail(
                subject=f'Invoice {invoice.invoice_number} - {invoice.hotel_name}',
                message='\n'.join(lines),
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
                recipient_list=[recipient],
                fail_silently=False,
            )
        except Exception:
            raise ValidationError(
                {'detail': 'Invoice email could not be sent. Check mail configuration.'}
            )
        if not sent:
            raise ValidationError({'detail': 'Invoice email was not accepted by the mail backend.'})

        log_event(
            request,
            action='invoice_email_sent',
            target=invoice,
            hotel=invoice.booking.hotel,
            description=f'Invoice {invoice.invoice_number} emailed to {recipient}',
            metadata={'invoice_id': invoice.id, 'recipient': recipient},
        )
        return Response({
            'message': f'Invoice {invoice.invoice_number} sent to {recipient}',
            'sent': True,
        })


class BookingServiceChargeViewSet(viewsets.ModelViewSet):
    """ViewSet for managing booking service charges"""
    serializer_class = BookingServiceChargeSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = BookingServiceCharge.objects.filter(
            booking__in=_scoped_bookings(self.request.user)
        ).select_related('booking', 'service', 'added_by')

        booking_id = self.request.query_params.get('booking')
        if booking_id:
            queryset = queryset.filter(booking_id=booking_id)

        return queryset.order_by('-created_at')

    def create(self, request, *args, **kwargs):
        _require_staff(request)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = serializer.validated_data.get('booking')
        service = serializer.validated_data.get('service')
        if booking is None:
            raise ValidationError({'booking': 'Booking is required.'})
        if not can_manage_hotel(request.user, booking.hotel):
            raise PermissionDenied('You do not have access to this hotel.')
        if booking.status in ['cancelled', 'no_show']:
            raise ValidationError({'booking': 'Cannot add services to a cancelled or no-show booking.'})
        if service is None:
            raise ValidationError({'service': 'Service is required.'})
        if service.hotel_id != booking.hotel_id:
            raise ValidationError({'service': 'Service does not belong to the booking hotel.'})
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        charge = self.get_object()
        _require_hotel_manager_or_staff(request, charge.booking)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        charge = self.get_object()
        _require_hotel_manager_or_staff(request, charge.booking)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        charge = self.get_object()
        _require_hotel_manager_or_staff(request, charge.booking)
        return super().destroy(request, *args, **kwargs)

    @staticmethod
    def _calculate_total(service, quantity, persons, days):
        unit_price = Decimal(service.price)
        if service.pricing_type == 'per_booking':
            total = unit_price * quantity
        elif service.pricing_type == 'per_person':
            total = unit_price * persons * quantity
        elif service.pricing_type == 'per_person_per_day':
            total = unit_price * persons * days * quantity
        elif service.pricing_type == 'per_day':
            total = unit_price * days * quantity
        else:
            total = unit_price * quantity
        return unit_price, total.quantize(Decimal('0.01'))

    def perform_create(self, serializer):
        service = serializer.validated_data['service']
        quantity = serializer.validated_data.get('quantity', 1)
        persons = serializer.validated_data.get('persons', 1)
        days = serializer.validated_data.get('days', 1)
        unit_price, total_price = self._calculate_total(
            service, quantity, persons, days
        )

        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(
                pk=serializer.validated_data['booking'].pk
            )
            if booking.status in ['cancelled', 'no_show']:
                raise ValidationError({'booking': 'Cannot add services to a cancelled or no-show booking.'})
            if service is None or service.hotel_id != booking.hotel_id:
                raise ValidationError({'service': 'Service must belong to the booking hotel.'})
            charge = serializer.save(
                booking=booking,
                added_by=self.request.user,
                service_name=service.name,
                unit_price=unit_price,
                total_price=total_price,
                source_type='staff_addon',
            )
            charge.source_id = charge.pk
            charge.save(update_fields=['source_id'])
            _sync_invoice_service_charge(charge)
            sync_booking_payment_status(booking)

    def perform_update(self, serializer):
        if serializer.instance.source_type != 'staff_addon':
            raise ValidationError({'detail': 'Only staff-added service charges can be edited here.'})
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(
                pk=serializer.instance.booking_id
            )
            requested_booking = serializer.validated_data.get('booking', booking)
            if requested_booking.pk != booking.pk:
                raise ValidationError({'booking': 'A service charge cannot be moved to another booking.'})
            if booking.status in ['cancelled', 'no_show']:
                raise ValidationError({'booking': 'Cannot modify services on a cancelled or no-show booking.'})

            service = serializer.validated_data.get(
                'service', serializer.instance.service
            )
            quantity = serializer.validated_data.get(
                'quantity', serializer.instance.quantity
            )
            persons = serializer.validated_data.get(
                'persons', serializer.instance.persons
            )
            days = serializer.validated_data.get(
                'days', serializer.instance.days
            )
            if service is None or service.hotel_id != booking.hotel_id:
                raise ValidationError({'service': 'Service must belong to the booking hotel.'})
            unit_price, total_price = self._calculate_total(
                service, quantity, persons, days
            )

            charge = serializer.save(
                booking=booking,
                service=service,
                service_name=service.name,
                unit_price=unit_price,
                total_price=total_price,
                source_id=serializer.instance.pk,
            )
            _sync_invoice_service_charge(charge)
            sync_booking_payment_status(booking)

    def perform_destroy(self, instance):
        if instance.source_type != 'staff_addon':
            raise ValidationError({'detail': 'Only staff-added service charges can be deleted here.'})
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(
                pk=instance.booking_id
            )
            _sync_invoice_service_charge(instance, delete=True)
            instance.delete()
            sync_booking_payment_status(booking)

    @action(detail=False, methods=['get'])
    def available_services(self, request):
        """Return the active service catalogue for one explicitly selected hotel."""
        hotel_id = request.query_params.get('hotel')
        try:
            hotel_id = int(hotel_id)
        except (TypeError, ValueError):
            raise ValidationError({
                'hotel': 'A valid hotel ID is required to view its service catalogue.'
            })

        from hotels.models import Hotel
        hotel = Hotel.objects.filter(pk=hotel_id, is_active=True).first()
        if hotel is None:
            return Response(
                {'detail': 'Hotel not found or inactive.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = request.user
        if is_staff_role(user) and not can_manage_hotel(user, hotel):
            raise PermissionDenied('You do not have access to this hotel.')
        if not (is_admin(user) or is_staff_role(user) or getattr(user, 'role', None) == 'guest'):
            raise PermissionDenied('You cannot view hotel service catalogues.')

        services = AncillaryService.objects.filter(
            hotel=hotel, is_active=True
        ).values(
            'id', 'name', 'service_type', 'description',
            'price', 'pricing_type', 'hotel__name'
        )
        return Response(list(services))


class SavedCardViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing saved payment cards.

    Users can:
    - List their saved cards
    - Add a new card
    - Update card preferences (nickname, default)
    - Delete a saved card
    """
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """Return only cards belonging to the current user"""
        return SavedCard.objects.filter(
            user=self.request.user,
            is_active=True
        ).order_by('-is_default', '-created_at')

    def get_serializer_class(self):
        """Return appropriate serializer based on action"""
        if self.action in ['update', 'partial_update']:
            return SavedCardUpdateSerializer
        return SavedCardSerializer

    def create(self, request, *args, **kwargs):
        """Do not accept card details until a real payment provider is configured."""
        return Response(
            {
                'detail': (
                    'Saving payment cards is unavailable until a hosted payment '
                    'provider is configured.'
                )
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    def perform_destroy(self, instance):
        """Soft delete by marking as inactive"""
        instance.is_active = False
        instance.save()

    @action(detail=True, methods=['post'])
    def set_default(self, request, pk=None):
        """Set a card as the default payment method (only one per user)."""
        card = self.get_object()
        with transaction.atomic():
            SavedCard.objects.filter(
                user=request.user, is_default=True
            ).exclude(pk=card.pk).update(is_default=False)
            card.is_default = True
            card.save()
        return Response(SavedCardSerializer(card).data)

    @action(detail=False, methods=['get'])
    def default(self, request):
        """Get the user's default card"""
        card = SavedCard.objects.filter(
            user=request.user,
            is_default=True,
            is_active=True
        ).first()
        if card is None:
            return Response(
                {'error': 'No default card set'},
                status=status.HTTP_404_NOT_FOUND
            )
        return Response(SavedCardSerializer(card).data)



def _raise_webhook_failure_alert(
    request, provider, reason, *, payment=None, event_id=''
):
    """Emit an audited security alert for suspicious/failed webhook activity."""
    try:
        from core.alerts import raise_security_alert

        metadata = {'provider': provider, 'reason': reason}
        if event_id:
            metadata['event_id'] = event_id
        hotel = None
        related_user = None
        message = f'Payment provider webhook failure ({provider}): {reason}.'
        if payment is not None:
            metadata.update({
                'payment_reference': payment.payment_reference,
                'payment_id': payment.id,
            })
            hotel = payment.booking.hotel if payment.booking_id else None
            related_user = payment.booking.user if payment.booking_id else None
            message = (
                f'Payment {payment.payment_reference} failed via '
                f'{provider} webhook ({reason}).'
            )
        raise_security_alert(
            title='Payment Webhook Failure',
            message=message,
            category='payment',
            severity='warning',
            hotel=hotel,
            source='payments.webhook',
            metadata=metadata,
            related_user=related_user,
            request=request,
        )
    except Exception:
        pass


class GatewayWebhookView(APIView):
    """Receive provider callbacks; payment settlement requires a verified event."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, provider):
        if len(provider) > 50 or not provider.replace('-', '').replace('_', '').isalnum():
            return Response({'detail': 'Unknown payment provider.'}, status=status.HTTP_404_NOT_FOUND)

        try:
            gateway = get_webhook_gateway(provider)
            event = gateway.verify_webhook(
                headers=request.headers,
                raw_body=request.body,
            )
        except GatewayNotConfigured:
            return Response(
                {'detail': 'Payment provider is not configured.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        except GatewayConfigurationError:
            return Response(
                {'detail': 'Payment provider configuration is invalid.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except Exception:
            _raise_webhook_failure_alert(
                request, provider, 'signature_verification_failed'
            )
            return Response(
                {'detail': 'Webhook signature verification failed.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            event_amount = Decimal(str(event.amount))
            if not event_amount.is_finite() or event_amount <= 0:
                raise InvalidOperation
        except (InvalidOperation, TypeError, ValueError):
            return Response({'detail': 'Invalid webhook amount.'}, status=status.HTTP_400_BAD_REQUEST)

        event_id = str(getattr(event, 'event_id', '')).strip()
        payment_reference = str(getattr(event, 'payment_reference', '')).strip()
        event_status = str(getattr(event, 'status', '')).strip().lower()
        currency = str(getattr(event, 'currency', '')).strip().upper()
        transaction_id = str(getattr(event, 'transaction_id', '') or '').strip()
        successful_statuses = {'success', 'succeeded', 'completed', 'paid'}
        failed_statuses = {'failed', 'declined', 'cancelled', 'canceled'}

        if (
            not event_id or len(event_id) > 200
            or not payment_reference
            or event_status not in successful_statuses | failed_statuses
            or len(currency) != 3 or not currency.isalpha()
            or len(transaction_id) > 100
        ):
            return Response({'detail': 'Invalid normalized webhook event.'}, status=status.HTTP_400_BAD_REQUEST)

        from django.db import IntegrityError
        from django.utils import timezone

        with transaction.atomic():
            try:
                payment = Payment.objects.select_for_update().get(
                    payment_reference=payment_reference
                )
            except Payment.DoesNotExist:
                return Response({'detail': 'Payment reference was not found.'}, status=status.HTTP_404_NOT_FOUND)

            # A previously settled payment is never changed by a later callback.
            if payment.status != 'pending':
                return Response(
                    {'detail': 'Payment was already settled or is no longer pending.'},
                    status=status.HTTP_200_OK,
                )

            # Reject mismatched data before recording the event as consumed.
            if event_amount != payment.amount or currency != payment.currency.upper():
                return Response(
                    {'detail': 'Webhook amount or currency does not match the payment.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            booking = Booking.objects.select_for_update().get(pk=payment.booking_id)
            invoice = None
            if event_status in successful_statuses:
                total_paid = sum(
                    (item.amount - item.refund_amount)
                    for item in booking.payments.filter(
                        status__in=['completed', 'partially_refunded']
                    )
                )
                outstanding = max(
                    Decimal('0.00'),
                    booking.amount_due - total_paid,
                )
                if event_amount > outstanding:
                    return Response(
                        {'detail': 'Verified payment exceeds the outstanding booking balance.'},
                        status=status.HTTP_409_CONFLICT,
                    )

                if payment.invoice_id:
                    invoice = Invoice.objects.select_for_update().get(pk=payment.invoice_id)
                else:
                    open_invoices = [
                        item for item in Invoice.objects.select_for_update().filter(
                            booking=booking
                        ).exclude(status='cancelled')
                        if item.balance_due > 0
                    ]
                    if len(open_invoices) > 1:
                        return Response(
                            {'detail': 'Payment must be allocated to one invoice before settlement.'},
                            status=status.HTTP_409_CONFLICT,
                        )
                    if open_invoices:
                        invoice = open_invoices[0]

                if invoice is not None and (
                    invoice.status == 'cancelled'
                    or event_amount > invoice.balance_due
                    or invoice.currency.upper() != currency
                ):
                    return Response(
                        {'detail': 'Payment invoice is no longer payable for this amount and currency.'},
                        status=status.HTTP_409_CONFLICT,
                    )

            try:
                with transaction.atomic():
                    gateway_event = GatewayEvent.objects.create(
                        provider=provider,
                        event_id=event_id,
                        payment=payment,
                        event_status=event_status,
                        amount=event_amount,
                        currency=currency,
                        transaction_id=transaction_id,
                    )
            except IntegrityError:
                return Response({'detail': 'Webhook event already processed.'}, status=status.HTTP_200_OK)

            if event_status in failed_statuses:
                payment.status = 'failed'
                payment.gateway_response = {'provider': provider, 'event_id': event_id}
                payment.save(update_fields=['status', 'gateway_response', 'updated_at'])
                gateway_event.processed_at = timezone.now()
                gateway_event.save(update_fields=['processed_at'])
                _raise_webhook_failure_alert(
                    request, provider, 'provider_reported_failure',
                    payment=payment, event_id=event_id,
                )
                return Response({'detail': 'Payment failure recorded.'}, status=status.HTTP_200_OK)

            if invoice is not None:
                payment.invoice = invoice
            payment.transaction_id = transaction_id
            payment.gateway_response = {'provider': provider, 'event_id': event_id}
            payment.process_payment()
            if invoice is not None:
                invoice.mark_paid(event_amount)

            gateway_event.processed_at = timezone.now()
            gateway_event.save(update_fields=['processed_at'])
            log_event(
                request,
                action='payment_gateway_settled',
                target=payment,
                hotel=booking.hotel,
                description=f'Payment {payment.payment_reference} settled by verified provider event.',
                metadata={
                    'provider': provider,
                    'event_id': event_id,
                    'amount': str(event_amount),
                    'currency': currency,
                },
            )

        return Response({'detail': 'Verified payment event processed.'}, status=status.HTTP_200_OK)
