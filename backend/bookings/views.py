# Edited By
# -> Ahmed Looth Adam, UWE ID: 24050761
# -> Ismail Wasiu Abdul Samad, UWE ID: 24050765 (Added notification signals)

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.db.models import Q, Exists, OuterRef
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from .models import Booking, BookingGuest, CheckInRecord, Order
from .serializers import (
    BookingSerializer, BookingListSerializer, BookingDetailSerializer,
    CheckInSerializer, CheckInRecordSerializer, OrderSerializer, OrderCreateSerializer
)
from .permissions import IsOwnerOrStaff
from core.signals import booking_created, booking_cancelled, booking_checked_in, booking_checked_out
from core.permissions import (
    is_admin, is_manager, is_staff_role, can_manage_hotel, accessible_hotels,
)
from rest_framework.exceptions import PermissionDenied, ValidationError
from core.audit import log_event


class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]

    def _require_staff(self, request, booking=None):
        if not is_staff_role(request.user):
            raise PermissionDenied('Only hotel staff can perform this action.')
        if booking is not None and not can_manage_hotel(request.user, booking.hotel):
            raise PermissionDenied('You do not have access to this hotel.')

    def update(self, request, *args, **kwargs):
        booking = self.get_object()
        self._require_staff(request, booking)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        booking = self.get_object()
        self._require_staff(request, booking)
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        booking = self.get_object()
        if not (is_admin(request.user) or (
            is_manager(request.user) and can_manage_hotel(request.user, booking.hotel)
        )):
            raise PermissionDenied('Only hotel managers or administrators can delete bookings.')
        return super().destroy(request, *args, **kwargs)

    def get_serializer_class(self):
        if self.action == 'list':
            return BookingListSerializer
        if self.action == 'retrieve':
            return BookingDetailSerializer
        return BookingSerializer

    def perform_create(self, serializer):
        booking = serializer.save(user=self.request.user)
        log_event(
            self.request,
            action='booking_create',
            target=booking,
            hotel=booking.hotel,
            description=f'Booking {booking.booking_reference} created for {booking.user.username}',
            metadata={'total_price': str(booking.total_price)},
        )
        # Send notification signal for new booking
        booking_created.send(sender=self.__class__, booking=booking)

    def get_queryset(self):
        user = self.request.user
        user_role = getattr(user, 'role', None)

        # Admins can see all bookings
        if is_admin(user):
            queryset = Booking.objects.all()
        # Managers can see bookings for hotels they manage
        elif user_role == 'manager':
            from hotels.models import Hotel
            managed_hotels = Hotel.objects.filter(manager=user)
            queryset = Booking.objects.filter(hotel__in=managed_hotels)
        # Front desk staff are restricted to hotels they may access.
        elif is_staff_role(user):
            from hotels.models import Hotel
            from core.permissions import accessible_hotels
            queryset = Booking.objects.filter(hotel__in=accessible_hotels(user))
        # Guests can only see their own bookings
        else:
            queryset = Booking.objects.filter(user=user)

        # Apply filters from query parameters
        hotel = self.request.query_params.get('hotel')
        status_filter = self.request.query_params.get('status')
        search = self.request.query_params.get('search')
        date_from = self.request.query_params.get('date_from')
        date_to = self.request.query_params.get('date_to')

        if hotel:
            queryset = queryset.filter(hotel_id=hotel)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        if search:
            queryset = queryset.filter(
                Q(booking_reference__icontains=search) |
                Q(user__first_name__icontains=search) |
                Q(user__last_name__icontains=search) |
                Q(user__username__icontains=search)
            )
        if date_from:
            queryset = queryset.filter(check_in_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(check_in_date__lte=date_to)

        # Checkout date filters
        checkout_from = self.request.query_params.get('checkout_from')
        checkout_to = self.request.query_params.get('checkout_to')

        if checkout_from:
            queryset = queryset.filter(check_out_date__gte=checkout_from)
        if checkout_to:
            queryset = queryset.filter(check_out_date__lte=checkout_to)

        return queryset

    def calculate_cancellation_fee(self, booking):
        """Return the fee dictated by the single authoritative cancellation policy."""
        from payments.models import CancellationFee

        fee = CancellationFee.calculate_fee(booking)
        fee_type = fee['fee_type']
        descriptions = {
            'free': 'Free cancellation (more than 14 days notice)',
            'partial': '50% of first-night room charges (3-14 days notice)',
            'full_first_night': '100% of first-night room charges (within 3 calendar days)',
            'full_booking': '100% of the booking value (check-in date reached or passed)',
        }
        return fee['fee_amount'], fee_type, descriptions[fee_type]

    @action(detail=True, methods=['get'], url_path='cancellation-quote')
    def cancellation_quote(self, request, pk=None):
        """Return the authoritative server-calculated cancellation fee before confirmation."""
        booking = self.get_object()
        if booking.status in ['cancelled', 'checked_out', 'completed', 'no_show', 'checked_in']:
            raise ValidationError({
                'detail': f'Cancellation is unavailable for booking status: {booking.status}.'
            })

        from payments.models import CancellationFee
        fee = CancellationFee.calculate_fee(booking)
        descriptions = {
            'free': 'Free cancellation (more than 14 days notice)',
            'partial': '50% of first-night room charges (3-14 days notice)',
            'full_first_night': '100% of first-night room charges (within 3 calendar days)',
            'full_booking': '100% of the booking value (check-in date has passed)',
        }
        return Response({
            'booking_reference': booking.booking_reference,
            'fee_type': fee['fee_type'],
            'fee_amount': str(fee['fee_amount']),
            'fee_percentage': str(fee['fee_percentage']),
            'first_night_rate': str(fee['first_night_rate']),
            'days_before_checkin': fee['days_before_checkin'],
            'description': descriptions[fee['fee_type']],
            'calculated_at': fee['cancellation_date'],
        })

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Cancel a booking atomically and persist its policy fee for accounting."""
        reason = request.data.get('reason', '')
        if not isinstance(reason, str) or len(reason) > 2000:
            return Response(
                {'detail': 'Cancellation reason must be text of at most 2000 characters.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from payments.models import (
            CancellationFee, Invoice, InvoiceItem, sync_booking_payment_status,
        )

        with transaction.atomic():
            # Lock the booking so concurrent cancellation requests cannot both
            # create side effects or race with check-in/payment operations.
            booking = Booking.objects.select_for_update(of=('self',)).get(
                pk=self.get_object().pk
            )

            if booking.status in ['cancelled', 'checked_out', 'completed', 'no_show']:
                return Response(
                    {'detail': f'Cannot cancel a booking with status: {booking.status}'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if booking.status == 'checked_in':
                return Response(
                    {'detail': 'Cannot cancel a booking that has already checked in'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            fee_data = CancellationFee.calculate_fee(booking)
            fee, created = CancellationFee.objects.get_or_create(
                booking=booking,
                defaults=fee_data,
            )
            if not created:
                return Response(
                    {'detail': 'A cancellation fee record already exists for this booking.'},
                    status=status.HTTP_409_CONFLICT,
                )

            booking.status = 'cancelled'
            booking.cancelled_at = fee.cancellation_date
            booking.cancellation_reason = reason.strip()
            booking.save(update_fields=[
                'status', 'cancelled_at', 'cancellation_reason', 'updated_at',
            ])

            # If an invoice already exists, reverse the cancelled stay lines
            # and retain the paid amount plus any separately consumed services.
            invoice = Invoice.objects.select_for_update().filter(
                booking=booking
            ).exclude(status='cancelled').order_by('-created_at', '-id').first()
            if invoice:
                # Reverse the original reservation lines. Post-booking services
                # remain payable, while the cancellation fee replaces the
                # cancelled room and booking-selection charges.
                InvoiceItem.objects.filter(
                    invoice=invoice,
                    item_type='room_charge',
                ).delete()
                InvoiceItem.objects.filter(
                    invoice=invoice,
                    source_type='booking_selection',
                ).delete()
                if fee.fee_amount > 0:
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        item_type='cancellation_fee',
                        description=f'Cancellation Fee ({fee.get_fee_type_display()})',
                        quantity=1,
                        unit_price=fee.fee_amount,
                        total_price=fee.fee_amount,
                        date=fee.cancellation_date.date(),
                    )
                from django.db.models import Sum
                remaining_subtotal = invoice.items.aggregate(
                    total=Sum('total_price')
                )['total'] or Decimal('0.00')
                invoice.subtotal = remaining_subtotal
                # The booking promotion applied to the cancelled stay must
                # not discount a cancellation fee or unrelated add-on charges.
                invoice.discount_amount = Decimal('0.00')
                invoice.total_amount = remaining_subtotal + invoice.tax_amount
                if invoice.amount_paid > 0 and invoice.amount_paid >= invoice.total_amount:
                    invoice.status = 'paid'
                elif invoice.amount_paid > 0:
                    invoice.status = 'partially_paid'
                elif invoice.issued_date:
                    invoice.status = 'issued'
                else:
                    invoice.status = 'draft'
                invoice.save(update_fields=[
                    'subtotal', 'discount_amount', 'total_amount',
                    'status', 'updated_at',
                ])

            if booking.room_id:
                from hotels.models import Room
                Room.objects.filter(pk=booking.room_id).update(status='available')

            sync_booking_payment_status(booking)

            from room_access.services import revoke_booking_access
            revoke_booking_access(
                booking, actor=request.user,
                reason='Booking cancelled', request=request,
            )

            log_event(
                request,
                action='booking_cancel',
                target=booking,
                hotel=booking.hotel,
                description=(
                    f'Booking {booking.booking_reference} cancelled '
                    f'(fee: {fee.fee_amount})'
                ),
                metadata={
                    'fee_type': fee.fee_type,
                    'cancellation_fee': str(fee.fee_amount),
                    'cancellation_fee_recorded': True,
                    'invoice_adjusted': bool(invoice and fee.fee_amount > 0),
                },
            )
            transaction.on_commit(
                lambda: booking_cancelled.send(
                    sender=self.__class__, booking=booking
                )
            )

        return Response({
            'success': True,
            'message': 'Booking cancelled successfully',
            'booking_reference': booking.booking_reference,
            'cancellation_fee': str(fee.fee_amount),
            'fee_type': fee.fee_type,
            'fee_description': self.calculate_cancellation_fee(booking)[2],
            'cancelled_at': booking.cancelled_at,
        })
    @action(detail=True, methods=['get'])
    def available_rooms(self, request, pk=None):
        """
        Get available rooms for check-in for this booking.
        Returns rooms of the same type that are available for the booking dates.
        """
        from hotels.models import Room

        booking = self.get_object()
        self._require_staff(request, booking)

        # Check if booking can be checked in
        if booking.status != 'confirmed':
            return Response(
                {'detail': f'Cannot check in a booking with status: {booking.status}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Get available rooms for this hotel and room type
        rooms = Room.objects.filter(
            hotel=booking.hotel,
            is_active=True,
            status='available'
        )

        # Filter by room type if requested
        if booking.room_type_requested:
            rooms = rooms.filter(room_type_category=booking.room_type_requested)

        # Check availability for the booking dates
        available_rooms = []
        for room in rooms:
            if room.is_available_for_dates(booking.check_in_date, booking.check_out_date, exclude_booking_id=booking.id):
                available_rooms.append({
                    'id': room.id,
                    'room_number': room.room_number,
                    'floor': room.floor,
                    'room_type': room.room_type_category,
                    'room_type_display': room.get_room_type_category_display(),
                    'bed_size': room.bed_size,
                    'bed_count': room.bed_count,
                    'max_occupancy': room.max_occupancy,
                    'view': room.view.name if room.view else None,
                    'status': room.status,
                })

        return Response({
            'booking_id': booking.id,
            'booking_reference': booking.booking_reference,
            'hotel_name': booking.hotel.name if booking.hotel else None,
            'check_in_date': booking.check_in_date,
            'check_out_date': booking.check_out_date,
            'room_type_requested': booking.room_type_requested,
            'guests_count': booking.guests_count,
            'available_rooms': available_rooms,
        })

    @action(detail=True, methods=['post'])
    def check_in(self, request, pk=None):
        """
        Process check-in for a booking.
        Requires guest details (passport/ID info) and room assignment.
        """
        from hotels.models import Room

        booking = self.get_object()
        self._require_staff(request, booking)

        # Check if booking can be checked in
        if booking.status != 'confirmed':
            return Response(
                {'detail': f'Cannot check in a booking with status: {booking.status}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate request data
        serializer = CheckInSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        room_id = data['room_id']
        guests = data['guests']
        notes = data.get('notes', '')

        # Validate room
        try:
            room = Room.objects.get(id=room_id, hotel=booking.hotel)
        except Room.DoesNotExist:
            return Response(
                {'detail': 'Room not found or does not belong to this hotel'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check room availability
        if not room.is_available_for_dates(booking.check_in_date, booking.check_out_date, exclude_booking_id=booking.id):
            return Response(
                {'detail': 'Room is not available for the booking dates'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if room.status != 'available':
            return Response(
                {'detail': f'Room is currently {room.status} and cannot be assigned'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if room.max_occupancy and len(guests) > room.max_occupancy:
            return Response(
                {'detail': 'Number of guests exceeds room capacity'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create check-in records for all guests
        check_in_records = []
        for guest_data in guests:
            record = CheckInRecord.objects.create(
                booking=booking,
                guest_type=guest_data['guest_type'],
                full_name=guest_data['full_name'],
                date_of_birth=guest_data['date_of_birth'],
                nationality=guest_data['nationality'],
                id_type=guest_data['id_type'],
                id_number=guest_data['id_number'],
                id_expiry_date=guest_data.get('id_expiry_date'),
                address=guest_data['address'],
                phone=guest_data.get('phone', ''),
                email=guest_data.get('email', ''),
                verified_by=request.user,
                notes=notes if guest_data['guest_type'] == 'primary' else '',
            )
            check_in_records.append(record)

        # Update booking
        booking.status = 'checked_in'
        booking.checked_in_at = timezone.now()
        booking.checked_in_by = request.user
        booking.check_in_notes = notes
        booking.room = room
        booking.room_number = room.room_number
        booking.actual_guests_checked_in = len(guests)
        booking.save()

        # Update room status to occupied
        room.status = 'occupied'
        room.save()

        log_event(
            request,
            action='booking_check_in',
            target=booking,
            hotel=booking.hotel,
            description=f'Booking {booking.booking_reference} checked in to room {room.room_number}',
            metadata={'room_id': room.id, 'guests': len(guests)},
        )

        # Issue a time-limited smart-lock credential for the assigned room.
        access_credentials = []
        try:
            from room_access.serializers import RoomAccessCredentialSerializer
            from room_access.services import issue_access_for_booking_on_checkin

            credential = issue_access_for_booking_on_checkin(
                booking, actor=request.user, request=request,
            )
            if credential is not None:
                access_credentials = RoomAccessCredentialSerializer([credential], many=True).data
        except Exception:
            # Hardware/provider failures must not block the check-in itself.
            import logging
            from core.alerts import raise_security_alert

            logging.getLogger('security').exception(
                'Failed to issue room access credential for booking %s',
                booking.booking_reference,
            )
            raise_security_alert(
                title='Room Access Issuance Failed',
                message=(
                    f'Could not issue a smart-lock credential for booking '
                    f'{booking.booking_reference} (room {room.room_number}).'
                ),
                category='lock',
                severity='warning',
                hotel=booking.hotel,
                source='bookings',
                actor=request.user,
                request=request,
            )

        # Send notification signal for check-in
        booking_checked_in.send(sender=self.__class__, booking=booking)

        return Response({
            'success': True,
            'message': 'Guest checked in successfully',
            'booking_reference': booking.booking_reference,
            'room_number': room.room_number,
            'checked_in_at': booking.checked_in_at,
            'checked_in_by': request.user.get_full_name() or request.user.username,
            'guests_checked_in': len(guests),
            'check_in_records': CheckInRecordSerializer(check_in_records, many=True).data,
            'access_credentials': access_credentials,
        })

    @action(detail=True, methods=['post'])
    def check_out(self, request, pk=None):
        """Check out a guest and record validated additional charges."""
        booking = self.get_object()
        self._require_staff(request, booking)

        try:
            additional_charges = Decimal(str(request.data.get('additional_charges', '0')))
            if (
                not additional_charges.is_finite()
                or additional_charges < 0
                or additional_charges > Decimal('99999999.99')
                or additional_charges != additional_charges.quantize(Decimal('0.01'))
            ):
                raise InvalidOperation
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError({
                'additional_charges': (
                    'Additional charges must be a non-negative amount '
                    'with no more than two decimal places.'
                )
            })

        notes = str(request.data.get('notes', '') or '')
        room_condition = str(request.data.get('room_condition', '') or '')

        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(pk=booking.pk)
            if not can_manage_hotel(request.user, booking.hotel):
                raise PermissionDenied('You do not have access to this hotel.')
            if booking.status != 'checked_in':
                return Response(
                    {'detail': f'Cannot check out a booking with status: {booking.status}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # A completed check-out must not leave an unpaid balance. Include
            # charges submitted in this request and reconcile against the
            # latest active invoice when one exists.
            from payments.models import Invoice, Payment
            invoice = Invoice.objects.select_for_update().filter(
                booking=booking
            ).exclude(status='cancelled').order_by('-created_at', '-id').first()
            invoice_line = (
                invoice.items.filter(
                    item_type='other',
                    description='Additional checkout charges',
                ).first()
                if invoice else None
            )
            previous_invoice_charge = (
                Decimal(invoice_line.total_price) if invoice_line else Decimal('0.00')
            )
            if invoice:
                checkout_total = max(
                    Decimal('0.00'),
                    Decimal(invoice.total_amount)
                    + additional_charges - previous_invoice_charge,
                )
            else:
                checkout_total = max(
                    Decimal('0.00'),
                    Decimal(booking.amount_due)
                    - Decimal(booking.additional_charges or '0.00')
                    + additional_charges,
                )
            paid_total = sum(
                (
                    Decimal(payment.amount) - Decimal(payment.refund_amount or '0.00')
                    for payment in Payment.objects.select_for_update().filter(
                        booking=booking,
                        status__in=['completed', 'partially_refunded'],
                    )
                ),
                Decimal('0.00'),
            )
            if paid_total < checkout_total:
                from core.alerts import raise_security_alert
                raise_security_alert(
                    title='Check-out blocked by unpaid balance',
                    message=(
                        f'Booking {booking.booking_reference} has an outstanding '
                        f'balance of {checkout_total - paid_total}.'
                    ),
                    category='payment',
                    severity='warning',
                    hotel=booking.hotel,
                    source='booking.check_out',
                    metadata={
                        'booking_id': booking.pk,
                        'balance_due': str(checkout_total - paid_total),
                    },
                    related_user=booking.user,
                    actor=request.user,
                    request=request,
                )
                return Response({
                    'payment': 'Check-out is blocked until all booking charges are paid.',
                    'amount_due': str(checkout_total),
                    'amount_paid': str(paid_total),
                    'balance_due': str(checkout_total - paid_total),
                }, status=status.HTTP_409_CONFLICT)

            booking.status = 'checked_out'
            booking.checked_out_at = timezone.now()
            booking.checked_out_by = request.user
            booking.check_out_notes = notes
            booking.room_condition = room_condition
            booking.additional_charges = additional_charges
            booking.save(update_fields=[
                'status', 'checked_out_at', 'checked_out_by',
                'check_out_notes', 'room_condition', 'additional_charges',
                'updated_at',
            ])

            # Legacy single-room bookings keep the room-level status in sync.
            if booking.room:
                booking.room.status = 'cleaning'
                booking.room.save(update_fields=['status', 'updated_at'])

            # If the invoice was already issued before check-out, reconcile its
            # additional checkout charge now instead of leaving a stale total.
            from payments.models import InvoiceItem, sync_booking_payment_status
            invoice_adjusted = False
            if invoice:
                line = invoice.items.filter(
                    item_type='other',
                    description='Additional checkout charges',
                ).first()
                previous_charge = Decimal(line.total_price) if line else Decimal('0.00')
                delta = additional_charges - previous_charge
                if additional_charges > 0:
                    if line:
                        line.quantity = 1
                        line.unit_price = additional_charges
                        line.total_price = additional_charges
                        line.date = booking.checked_out_at.date()
                        line.save(update_fields=[
                            'quantity', 'unit_price', 'total_price', 'date',
                        ])
                    else:
                        InvoiceItem.objects.create(
                            invoice=invoice,
                            item_type='other',
                            description='Additional checkout charges',
                            quantity=1,
                            unit_price=additional_charges,
                            total_price=additional_charges,
                            date=booking.checked_out_at.date(),
                        )
                elif line:
                    line.delete()

                if delta:
                    invoice.subtotal = max(
                        Decimal('0.00'),
                        Decimal(invoice.subtotal) + delta,
                    )
                    invoice.total_amount = (
                        invoice.subtotal + invoice.tax_amount - invoice.discount_amount
                    )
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
                    invoice_adjusted = True

            sync_booking_payment_status(booking)

            # Revoke all smart-lock credentials for the completed stay.
            from room_access.services import revoke_booking_access
            revoke_booking_access(
                booking, actor=request.user,
                reason='Guest checked out', request=request,
            )

            log_event(
                request,
                action='booking_check_out',
                target=booking,
                hotel=booking.hotel,
                description=f'Booking {booking.booking_reference} checked out',
                metadata={
                    'additional_charges': str(additional_charges),
                    'invoice_adjusted': invoice_adjusted,
                },
            )

        booking_checked_out.send(sender=self.__class__, booking=booking)
        return Response({
            'success': True,
            'message': 'Guest checked out successfully',
            'booking_reference': booking.booking_reference,
            'checked_out_at': booking.checked_out_at,
            'checked_out_by': request.user.get_full_name() or request.user.username,
            'additional_charges': float(additional_charges),
            'amount_due': str(booking.amount_due),
        })

    @action(detail=True, methods=['post'])
    def no_show(self, request, pk=None):
        """Mark a booking as no-show and persist its full-booking fee atomically."""
        booking = self.get_object()
        self._require_staff(request, booking)

        notes = request.data.get('notes', '')
        if not isinstance(notes, str) or len(notes) > 2000:
            raise ValidationError({
                'notes': 'No-show notes must be text of at most 2000 characters.'
            })

        from payments.models import (
            CancellationFee, Invoice, InvoiceItem, sync_booking_payment_status,
        )
        with transaction.atomic():
            booking = Booking.objects.select_for_update(of=('self',)).get(
                pk=booking.pk
            )
            if not can_manage_hotel(request.user, booking.hotel):
                raise PermissionDenied('You do not have access to this hotel.')
            if booking.status != 'confirmed':
                return Response(
                    {'detail': f'Cannot mark as no-show a booking with status: {booking.status}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if timezone.now().date() < booking.check_in_date:
                return Response(
                    {'detail': 'Cannot mark as no-show before the check-in date'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            booking.status = 'no_show'
            booking.no_show_at = timezone.now()
            booking.no_show_by = request.user
            booking.no_show_notes = notes
            booking.save(update_fields=[
                'status', 'no_show_at', 'no_show_by', 'no_show_notes',
                'updated_at',
            ])

            fee = CancellationFee.create_for_booking(
                booking, is_no_show=True
            )

            invoice = Invoice.objects.select_for_update().filter(
                booking=booking
            ).exclude(status='cancelled').order_by('-created_at', '-id').first()
            invoice_adjusted = False
            if invoice:
                InvoiceItem.objects.filter(
                    invoice=invoice,
                    item_type='room_charge',
                ).delete()
                InvoiceItem.objects.filter(
                    invoice=invoice,
                    source_type='booking_selection',
                ).delete()
                if fee.fee_amount > 0:
                    InvoiceItem.objects.create(
                        invoice=invoice,
                        item_type='cancellation_fee',
                        description='No-show Fee (100% of booking value)',
                        quantity=1,
                        unit_price=fee.fee_amount,
                        total_price=fee.fee_amount,
                        date=fee.cancellation_date.date(),
                    )
                from django.db.models import Sum
                invoice.subtotal = invoice.items.aggregate(
                    total=Sum('total_price')
                )['total'] or Decimal('0.00')
                invoice.discount_amount = Decimal('0.00')
                invoice.total_amount = invoice.subtotal + invoice.tax_amount
                if invoice.amount_paid > 0 and invoice.amount_paid >= invoice.total_amount:
                    invoice.status = 'paid'
                elif invoice.amount_paid > 0:
                    invoice.status = 'partially_paid'
                elif invoice.issued_date:
                    invoice.status = 'issued'
                else:
                    invoice.status = 'draft'
                invoice.save(update_fields=[
                    'subtotal', 'discount_amount', 'total_amount',
                    'status', 'updated_at',
                ])
                invoice_adjusted = True

            sync_booking_payment_status(booking)

            if booking.room_id:
                from hotels.models import Room
                Room.objects.filter(pk=booking.room_id).update(status='available')

            from room_access.services import revoke_booking_access
            revoke_booking_access(
                booking, actor=request.user,
                reason='Booking marked as no-show', request=request,
            )

            log_event(
                request,
                action='booking_no_show',
                target=booking,
                hotel=booking.hotel,
                description=f'Booking {booking.booking_reference} marked as no-show',
                severity='warning',
                metadata={
                    'no_show_fee': str(fee.fee_amount),
                    'invoice_adjusted': invoice_adjusted,
                },
            )

        return Response({
            'success': True,
            'message': 'Booking marked as no-show',
            'booking_reference': booking.booking_reference,
            'no_show_at': booking.no_show_at,
            'marked_by': request.user.get_full_name() or request.user.username,
            'no_show_fee': str(fee.fee_amount),
            'amount_due': str(booking.amount_due),
        })


class OrderViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing orders (grouped bookings from cart checkout).
    """
    queryset = Order.objects.all()
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user

        if is_admin(user):
            return Order.objects.all()

        # Staff can access orders containing bookings at hotels they manage.
        if is_staff_role(user):
            return Order.objects.filter(bookings__hotel__in=accessible_hotels(user)).distinct()
        return Order.objects.filter(user=user)

    def update(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('You cannot modify orders directly.')
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('You cannot modify orders directly.')
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('Only administrators can delete orders.')
        return super().destroy(request, *args, **kwargs)

    def get_serializer_class(self):
        if self.action == 'create':
            return OrderCreateSerializer
        return OrderSerializer

    @action(detail=False, methods=['get'], url_path='guest-search')
    def guest_search(self, request):
        """Search only guest accounts with prior bookings in hotels accessible to this staff member."""
        if not is_staff_role(request.user):
            raise PermissionDenied('Only authorized hotel staff can search guest accounts.')

        query = str(request.query_params.get('q', '')).strip()
        if len(query) < 3:
            return Response(
                {'q': 'Enter at least 3 characters to search guest records.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            hotel_id = int(request.query_params.get('hotel'))
        except (TypeError, ValueError):
            return Response(
                {'hotel': 'Select a hotel before searching its guest records.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from hotels.models import Hotel
        hotel = Hotel.objects.filter(pk=hotel_id, is_active=True).first()
        if hotel is None:
            return Response({'hotel': 'Hotel not found or inactive.'}, status=status.HTTP_404_NOT_FOUND)
        if not can_manage_hotel(request.user, hotel):
            raise PermissionDenied('You do not have access to this hotel.')

        User = get_user_model()
        hotel_bookings = Booking.objects.filter(
            user=OuterRef('pk'),
            hotel=hotel,
        )
        matching_booking_contact = hotel_bookings.filter(
            Q(booking_guests__full_name__icontains=query) |
            Q(booking_guests__email__icontains=query) |
            Q(booking_guests__phone__icontains=query)
        )
        guests = User.objects.filter(
            role='guest',
            is_active=True,
        ).annotate(
            _has_booking_at_hotel=Exists(hotel_bookings),
        ).filter(
            _has_booking_at_hotel=True,
        ).filter(
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(username__icontains=query) |
            Q(email__icontains=query) |
            Q(phone_number__icontains=query) |
            Exists(matching_booking_contact)
        ).order_by('first_name', 'last_name')[:10]

        return Response([
            {
                'id': guest.id,
                'full_name': (guest.get_full_name() or guest.username),
                'email': guest.email,
                'phone': guest.phone_number,
            }
            for guest in guests
        ])

    @action(detail=False, methods=['post'], url_path='phone-booking')
    def phone_booking(self, request):
        """Create a phone booking for an existing guest or a new non-login guest profile."""
        if not is_staff_role(request.user):
            raise PermissionDenied('Only authorized hotel staff can create phone bookings.')

        rooms = request.data.get('rooms')
        if not isinstance(rooms, list) or not rooms:
            return Response({'rooms': 'At least one room is required.'}, status=status.HTTP_400_BAD_REQUEST)

        from hotels.models import Hotel
        try:
            hotel_ids = {int(item.get('hotel_id')) for item in rooms}
        except (AttributeError, TypeError, ValueError):
            return Response({'rooms': 'Each room must contain a valid hotel_id.'}, status=status.HTTP_400_BAD_REQUEST)

        hotels = Hotel.objects.filter(id__in=hotel_ids, is_active=True)
        if not hotel_ids or hotels.count() != len(hotel_ids) or any(
            not can_manage_hotel(request.user, hotel) for hotel in hotels
        ):
            raise PermissionDenied('You do not have access to one or more selected hotels.')

        primary_guest = request.data.get('primary_guest') or {}
        if not isinstance(primary_guest, dict) or not str(primary_guest.get('full_name', '')).strip():
            return Response({'primary_guest': {'full_name': 'Guest full name is required.'}}, status=status.HTTP_400_BAD_REQUEST)

        full_name = str(primary_guest.get('full_name', '')).strip()
        email = str(primary_guest.get('email', '') or '').strip()
        phone = str(primary_guest.get('phone', '') or '').strip()
        if len(full_name) > 200:
            return Response({'primary_guest': {'full_name': 'Must be at most 200 characters.'}}, status=status.HTTP_400_BAD_REQUEST)
        if len(email) > 254:
            return Response({'primary_guest': {'email': 'Must be at most 254 characters.'}}, status=status.HTTP_400_BAD_REQUEST)
        if email:
            try:
                validate_email(email)
            except DjangoValidationError:
                return Response({'primary_guest': {'email': 'Enter a valid email address.'}}, status=status.HTTP_400_BAD_REQUEST)
        if len(phone) > 20:
            return Response({'primary_guest': {'phone': 'Must be at most 20 characters.'}}, status=status.HTTP_400_BAD_REQUEST)

        guest_user_id = request.data.get('guest_user_id')
        create_guest_account = request.data.get('create_guest_account', False)
        if not isinstance(create_guest_account, bool):
            return Response({'create_guest_account': 'Must be a boolean.'}, status=status.HTTP_400_BAD_REQUEST)
        if guest_user_id and create_guest_account:
            return Response({'guest_user_id': 'Select an existing guest or request a new guest profile, not both.'}, status=status.HTTP_400_BAD_REQUEST)
        if not guest_user_id and not create_guest_account:
            return Response({
                'guest_user_id': 'Select an existing guest, or set create_guest_account to true for a new phone guest.'
            }, status=status.HTTP_400_BAD_REQUEST)

        User = get_user_model()
        guest_user = None
        if guest_user_id:
            try:
                guest_user = User.objects.filter(
                    pk=guest_user_id,
                    role='guest',
                    is_active=True,
                    bookings__hotel__in=hotels,
                ).distinct().get()
            except (User.DoesNotExist, ValueError, TypeError):
                return Response(
                    {'guest_user_id': 'Select an active guest with a booking history in one of the selected hotels.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = OrderCreateSerializer(
            data={'rooms': rooms},
            context={'request': request, 'booking_user': guest_user},
        )
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            if create_guest_account:
                name_parts = full_name.split()
                username = f"phone_guest_{uuid4().hex}"
                guest_user = User.objects.create_user(
                    username=username,
                    email=email,
                    first_name=name_parts[0][:150],
                    last_name=' '.join(name_parts[1:])[:150],
                    role='guest',
                    phone_number=phone,
                    is_active=True,
                    email_verified=False,
                )
                guest_user.set_unusable_password()
                guest_user.save(update_fields=['password'])

            # Bind the selected/created guest as booking owner while retaining staff as actor.
            serializer.context['booking_user'] = guest_user
            order = serializer.save()
            for booking in order.bookings.all():
                BookingGuest.objects.create(
                    booking=booking,
                    guest_type='primary',
                    full_name=full_name,
                    email=email,
                    phone=phone,
                )
                log_event(
                    request,
                    action='phone_booking_create',
                    target=booking,
                    hotel=booking.hotel,
                    target_user=guest_user,
                    description=f'Phone booking {booking.booking_reference} created by staff for guest account {guest_user.pk}',
                    metadata={
                        'total_price': str(booking.total_price),
                        'channel': 'phone',
                        'guest_profile_created': create_guest_account,
                    },
                )
                booking_created.send(sender=self.__class__, booking=booking)

        return Response(OrderSerializer(order, context={'request': request}).data, status=status.HTTP_201_CREATED)

    def create(self, request, *args, **kwargs):
        """Create an order with multiple rooms from cart"""
        serializer = self.get_serializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        order = serializer.save()

        # Return the full order details
        return Response(
            OrderSerializer(order, context={'request': request}).data,
            status=status.HTTP_201_CREATED
        )


# ============== Promotions / Promo Codes ==============

from .serializers import PromoCodeSerializer
from .models import PromoCode


class PromoCodeViewSet(viewsets.ModelViewSet):
    """Hotel-scoped promotions manage promotional codes and usage limits."""

    serializer_class = PromoCodeSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [permissions.IsAuthenticated()]
        from core.permissions import IsAdminOrManagerRole
        return [permissions.IsAuthenticated(), IsAdminOrManagerRole()]

    def get_queryset(self):
        user = self.request.user
        from django.db.models import Q
        if is_admin(user):
            qs = PromoCode.objects.select_related('hotel').all()
        elif is_manager(user):
            qs = PromoCode.objects.select_related('hotel').filter(
                Q(hotel__manager=user) | Q(hotel__isnull=True)
            )
        else:
            return PromoCode.objects.none()
        for param, field in (
            ('hotel', 'hotel_id'), ('is_active', 'is_active'),
            ('discount_type', 'discount_type'),
        ):
            value = self.request.query_params.get(param)
            if value:
                if field == 'is_active':
                    value = value.lower() == 'true'
                qs = qs.filter(**{field: value})
        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(Q(code__icontains=search) | Q(description__icontains=search))
        return qs.order_by('-created_at')

    def _require_manager(self, hotel=None):
        user = self.request.user
        if not (is_admin(user) or is_manager(user)):
            raise PermissionDenied('Manager or administrator access required.')
        if not is_admin(user) and hotel is None:
            raise PermissionDenied('Managers must select a hotel they manage.')
        if hotel is not None and not can_manage_hotel(user, hotel):
            raise PermissionDenied('You do not have access to this hotel.')

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data.get('hotel'))
        promo = serializer.save()
        log_event(
            self.request, action='promo_code_create', target=promo,
            hotel=promo.hotel,
            description=f'Promotion {promo.code} created',
            metadata={
                'discount_type': promo.discount_type,
                'discount_value': str(promo.discount_value),
            },
        )

    def perform_update(self, serializer):
        self._require_manager(serializer.instance.hotel)
        promo = serializer.save()
        log_event(
            self.request, action='promo_code_update', target=promo,
            hotel=promo.hotel,
            description=f'Promotion {promo.code} updated',
        )

    def perform_destroy(self, instance):
        self._require_manager(instance.hotel)
        if instance.redemptions.exists():
            raise ValidationError({
                'detail': 'Redeemed promotions cannot be deleted; deactivate them instead.'
            })
        code = instance.code
        instance.delete()
        log_event(
            self.request, action='promo_code_delete', hotel=None,
            description=f'Promotion {code} deleted',
        )
