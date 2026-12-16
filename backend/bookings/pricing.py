"""Server-side pricing helpers for bookings and ancillary services."""

from datetime import timedelta
from decimal import Decimal

from hotels.models import AncillaryService, RoomTypePricing, SeasonalPricing
from hotels.services.pricing_calculator import PricingCalculator

TWO_PLACES = Decimal('0.01')

SERVICE_FALLBACK_PRICES = {
    'airport_transfer': Decimal('50.00'),
    'breakfast': Decimal('20.00'),
    'spa': Decimal('35.00'),
    'late_checkout': Decimal('40.00'),
}

SERVICE_FALLBACK_NAMES = {
    'airport_transfer': 'Airport Transfer',
    'breakfast': 'Full English Breakfast',
    'spa': 'Spa Access',
    'late_checkout': 'Late Check-out',
}


def calculate_room_stay_price(room, check_in, check_out):
    """
    Calculate a room's total price for a stay entirely on the server.

    Returns:
        tuple: (total_price, average_price_per_night) as Decimals.
    """
    nights = (check_out - check_in).days
    if nights < 1:
        raise ValueError('Check-out date must be after check-in date.')

    try:
        pricing = PricingCalculator().calculate_room_price(
            room=room, check_in=check_in, check_out=check_out
        )
        total = Decimal(str(pricing['total_price']))
    except ValueError:
        # No RoomTypePricing row configured: fall back to the documented
        # default tariffs for the room category and seasonal rules.
        defaults = RoomTypePricing.DEFAULT_PRICES.get(
            room.room_type_category,
            {'off_peak': 100, 'peak': 150},
        )
        total = Decimal('0')
        current = check_in
        while current < check_out:
            is_peak = SeasonalPricing.objects.filter(
                hotel=room.hotel,
                start_date__lte=current,
                end_date__gte=current,
                is_peak_season=True,
                is_active=True,
            ).exists()
            total += Decimal(str(defaults['peak' if is_peak else 'off_peak']))
            current += timedelta(days=1)

    total = total.quantize(TWO_PLACES)
    average = (total / nights).quantize(TWO_PLACES)
    return total, average


def get_service_charge_details(hotel, service_type, days=1, persons=1, quantity=1):
    """
    Resolve an ancillary service from the database (or documented default
    tariff) and compute its charge on the server.
    """
    service = AncillaryService.objects.filter(
        hotel=hotel,
        service_type=service_type,
        is_active=True,
    ).first()

    days = max(int(days or 1), 1)
    persons = max(int(persons or 1), 1)
    quantity = max(int(quantity or 1), 1)

    if service:
        total = Decimal(str(service.calculate_charge(
            quantity=quantity, days=days, persons=persons
        ))).quantize(TWO_PLACES)
        charge_persons = persons if service.pricing_type in ('per_person', 'per_person_per_day') else 1
        charge_days = days if service.pricing_type in ('per_day', 'per_person_per_day') else 1
        charge_quantity = quantity if service.pricing_type in ('per_booking', 'one_time') else 1
        return {
            'service': service,
            'service_name': service.name,
            'unit_price': service.price,
            'total_price': total,
            'quantity': charge_quantity,
            'persons': charge_persons,
            'days': charge_days,
        }

    unit_price = SERVICE_FALLBACK_PRICES.get(service_type)
    if unit_price is None:
        return None

    if service_type in ('breakfast', 'spa'):
        total = unit_price * persons * days
        charge_persons, charge_days, charge_quantity = persons, days, 1
    else:
        total = unit_price * quantity
        charge_persons, charge_days, charge_quantity = 1, 1, quantity

    return {
        'service': None,
        'service_name': SERVICE_FALLBACK_NAMES.get(service_type, service_type),
        'unit_price': unit_price,
        'total_price': total.quantize(TWO_PLACES),
        'quantity': charge_quantity,
        'persons': charge_persons,
        'days': charge_days,
    }


def create_service_charges_for_booking(
    booking, service_types, days=1, guests=1, added_by=None
):
    """
    Create BookingServiceCharge rows for the given service types using
    server-side pricing. Returns the total charge as a Decimal.
    """
    from payments.models import BookingServiceCharge

    total = Decimal('0.00')
    for service_type in service_types or []:
        details = get_service_charge_details(
            booking.hotel,
            service_type,
            days=days,
            persons=guests,
            quantity=1,
        )
        if not details:
            continue
        BookingServiceCharge.objects.create(
            booking=booking,
            service=details['service'],
            service_name=details['service_name'],
            quantity=details['quantity'],
            persons=details['persons'],
            days=details['days'],
            unit_price=details['unit_price'],
            total_price=details['total_price'],
            added_by=added_by,
            source_type='booking_selection',
        )
        total += Decimal(str(details['total_price']))
    return total.quantize(TWO_PLACES)
