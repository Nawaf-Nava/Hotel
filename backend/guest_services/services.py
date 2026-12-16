from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from core.audit import log_security_event
from .models import ServiceRequest

ALLOWED_TRANSITIONS = {
    'requested': {'approved', 'rejected', 'cancelled'},
    'approved': {'scheduled', 'assigned', 'in_progress', 'cancelled'},
    'scheduled': {'assigned', 'in_progress', 'cancelled'},
    'assigned': {'in_progress', 'cancelled'},
    'in_progress': {'completed', 'cancelled'},
    'completed': set(),
    'cancelled': set(),
    'rejected': set(),
}


class GuestServiceManager:
    """Server-side pricing and lifecycle rules for ancillary service requests."""

    @staticmethod
    @transaction.atomic
    def create_request(
        *,
        service,
        hotel,
        booking=None,
        guest=None,
        user=None,
        quantity=1,
        persons=1,
        days=1,
        notes='',
        scheduled_for=None,
        kwargs_name=None,
    ):
        if service is not None:
            if not service.is_active:
                raise ValueError('The requested service is not available.')
            if service.hotel_id != hotel.id:
                raise ValueError('Service does not belong to the selected hotel.')
        try:
            quantity = int(quantity)
            persons = int(persons)
            days = int(days)
        except (TypeError, ValueError):
            raise ValueError('Quantity, persons and days must be integers.')
        if not (1 <= quantity <= 100 and 1 <= persons <= 100 and 1 <= days <= 365):
            raise ValueError('Invalid service quantities.')

        if booking is not None:
            if booking.hotel_id != hotel.id:
                raise ValueError('Booking does not belong to this hotel.')
            if booking.status not in ('confirmed', 'checked_in'):
                raise ValueError('Services can only be charged to active bookings.')
            guest = guest or booking.user

        if service is not None:
            total = Decimal(str(service.calculate_charge(
                quantity=quantity, days=days, persons=persons
            ))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            service_name = service.name
            service_type = service.service_type
            description = service.description
            unit_price = service.price
        else:
            total = Decimal('0.00')
            service_name = kwargs_name or 'Special request'
            service_type = 'special_request'
            description = ''
            unit_price = Decimal('0.00')

        request = ServiceRequest.objects.create(
            hotel=hotel,
            booking=booking,
            guest=guest,
            service=service,
            service_name=service_name,
            service_type=service_type,
            description=description,
            quantity=quantity,
            persons=persons,
            days=days,
            unit_price=unit_price,
            total_price=total,
            notes=notes,
            scheduled_for=scheduled_for,
            created_by=user,
        )
        return request

    ALLOWED_TRANSITIONS = ALLOWED_TRANSITIONS

    @staticmethod
    @transaction.atomic
    def update_status(request_obj, new_status, user=None, staff_notes='', assigned_staff=None):
        if new_status not in dict(ServiceRequest.STATUS_CHOICES):
            raise ValueError('Invalid service request status.')
        if new_status not in ALLOWED_TRANSITIONS.get(request_obj.status, set()):
            raise ValueError(
                f'Cannot change status from {request_obj.status} to {new_status}.'
            )
        if assigned_staff is not None:
            request_obj.assigned_staff = assigned_staff
        if staff_notes:
            request_obj.staff_notes = (f'{request_obj.staff_notes}\n{staff_notes}').strip()

        if new_status == 'completed':
            request_obj.completed_at = timezone.now()
            if request_obj.booking_id and request_obj.total_price > 0:
                GuestServiceManager._charge_to_room(request_obj, user=user)
            elif request_obj.payment_status == 'unpaid':
                request_obj.payment_status = 'paid'

        if new_status == 'cancelled':
            if request_obj.payment_status == 'charged_to_room' and request_obj.booking_id:
                from payments.services import reverse_charge_from_booking
                reverse_charge_from_booking(
                    request_obj.booking,
                    source_type='service_request',
                    source_id=request_obj.id,
                    user=user,
                    description=(
                        f'Reversed room charge for cancelled service request '
                        f'{request_obj.request_reference}'
                    ),
                )
                request_obj.payment_status = 'refunded'
            elif request_obj.payment_status == 'paid':
                request_obj.payment_status = 'refunded'

        request_obj.status = new_status
        request_obj.save()
        return request_obj

    @staticmethod
    @transaction.atomic
    def _charge_to_room(request_obj, user=None):
        if request_obj.payment_status == 'charged_to_room':
            raise ValueError('Service request is already charged to a room.')
        if request_obj.payment_status != 'unpaid':
            raise ValueError('Only unpaid service requests can be charged to a room.')
        if request_obj.status in ('cancelled', 'rejected'):
            raise ValueError('Closed service requests cannot be charged.')
        if request_obj.total_price is None or Decimal(request_obj.total_price) <= 0:
            raise ValueError('No chargeable amount for this service request.')
        booking = request_obj.booking
        if booking is None:
            raise ValueError('Service request is not linked to a booking.')
        if booking.hotel_id != request_obj.hotel_id:
            raise ValueError('Booking belongs to a different hotel.')
        if booking.status not in ('confirmed', 'checked_in'):
            raise ValueError('Services can only be charged to active bookings.')

        booking.additional_charges = (
            Decimal(booking.additional_charges or 0) + Decimal(request_obj.total_price)
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        booking.save(update_fields=['additional_charges'])
        request_obj.payment_status = 'charged_to_room'
        request_obj.save(update_fields=['payment_status', 'updated_at'])

        from payments.services import add_charge_to_booking

        add_charge_to_booking(
            booking,
            service_name=request_obj.service_name,
            amount=request_obj.total_price,
            item_type='extra_service',
            description=(
                f'Service request {request_obj.request_reference} - '
                f'{request_obj.service_name}'
            ),
            added_by=user,
            service=request_obj.service,
            notes=request_obj.notes,
            source_type='service_request',
            source_id=request_obj.id,
        )

        log_security_event(
            user, 'financial', 'guest_service_charged',
            description=(
                f'Charged service {request_obj.service_name} '
                f'({request_obj.total_price}) to booking {booking.booking_reference}'
            ),
            metadata={
                'service_request_id': request_obj.id,
                'booking_id': booking.id,
                'amount': str(request_obj.total_price),
            },
        )

    @staticmethod
    @transaction.atomic
    def settle_request(request_obj, user=None):
        if request_obj.payment_status == 'paid':
            raise ValueError('Service request is already paid.')
        if request_obj.payment_status == 'charged_to_room':
            raise ValueError('Service request is already charged to a room.')
        if request_obj.status in ('cancelled', 'rejected'):
            raise ValueError('Closed service requests cannot be settled.')
        if request_obj.total_price is None or Decimal(request_obj.total_price) <= 0:
            raise ValueError('No settleable amount for this service request.')
        request_obj.payment_status = 'paid'
        request_obj.save(update_fields=['payment_status', 'updated_at'])
        log_security_event(
            user, 'financial', 'guest_service_settled',
            description=(
                f'Settled service request {request_obj.request_reference} '
                f'({request_obj.total_price})'
            ),
            metadata={'service_request_id': request_obj.id},
        )
        return request_obj
