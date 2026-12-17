"""Shared helpers for charging restaurant / extra-service orders to bookings."""

from decimal import Decimal

from django.db import transaction

from core.audit import log_security_event
from payments.models import (
    BookingServiceCharge, Invoice, InvoiceItem, sync_booking_payment_status,
)
from bookings.models import Booking


def _find_open_invoice(booking):
    """Return the booking's current open invoice, if one has been issued."""
    return Invoice.objects.filter(
        booking=booking,
        status__in=['draft', 'issued', 'partially_paid', 'paid'],
    ).order_by('-created_at').first()


@transaction.atomic
def add_charge_to_booking(
    booking,
    *,
    service_name,
    amount,
    item_type='other',
    description=None,
    added_by=None,
    service=None,
    quantity=1,
    notes='',
    source_type='',
    source_id=None,
):
    """Record a booking service charge and add a line to an existing invoice.

    Invoice generation is owned by the payments module. If the booking already
    has an open invoice we append the line immediately; otherwise the
    BookingServiceCharge is picked up when the invoice is later generated.
    That avoids creating an incomplete draft invoice and prevents double
    counting.

    The amount must already be calculated server-side by the caller.
    Returns the created BookingServiceCharge.
    """
    amount = Decimal(str(amount)).quantize(Decimal('0.01'))
    if amount < 0:
        raise ValueError('Charge amount cannot be negative.')

    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    charge = BookingServiceCharge.objects.create(
        booking=booking,
        service=service,
        service_name=service_name,
        quantity=quantity,
        unit_price=amount,
        total_price=amount,
        added_by=added_by,
        notes=notes,
        source_type=source_type or '',
        source_id=source_id,
    )

    invoice = _find_open_invoice(booking)
    if invoice is not None:
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=item_type,
            description=description or service_name,
            quantity=quantity,
            unit_price=amount,
            total_price=amount,
            date=charge.date_added,
            service=service,
            source_type=source_type or '',
            source_id=source_id,
        )
        # Preserve legacy invoice balances that may not yet have room
        # line items; this helper appends one incremental charge.
        invoice.subtotal = Decimal(invoice.subtotal) + amount
        invoice.total_amount = (
            invoice.subtotal + invoice.tax_amount - invoice.discount_amount
        )
        if invoice.total_amount > 0 and invoice.amount_paid >= invoice.total_amount:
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
    sync_booking_payment_status(booking)
    return charge


@transaction.atomic
def reverse_charge_from_booking(
    booking,
    *,
    source_type,
    source_id,
    user=None,
    description='',
):
    """Reverse a booking charge created for a restaurant/guest-service source.

    Removes the matching BookingServiceCharge and any invoice line linked to
    the same source, recalculates the affected invoice(s), and reduces the
    booking's additional_charges total. Returns the reversed amount.
    """
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    charges = BookingServiceCharge.objects.filter(
        booking=booking,
        source_type=source_type,
        source_id=source_id,
    )
    reversed_amount = sum(
        (Decimal(charge.total_price) for charge in charges),
        Decimal('0.00'),
    ).quantize(Decimal('0.01'))
    charges.delete()

    items = InvoiceItem.objects.filter(
        invoice__booking=booking,
        source_type=source_type,
        source_id=source_id,
    )
    invoice_ids = list(items.values_list('invoice_id', flat=True).distinct())
    for invoice_id in invoice_ids:
        invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
        linked_total = sum(
            (
                Decimal(value)
                for value in items.filter(invoice_id=invoice_id).values_list(
                    'total_price', flat=True
                )
            ),
            Decimal('0.00'),
        )
        invoice.subtotal = max(
            Decimal('0.00'),
            Decimal(invoice.subtotal) - linked_total,
        )
        invoice.total_amount = (
            invoice.subtotal + invoice.tax_amount - invoice.discount_amount
        )
        if invoice.total_amount > 0 and invoice.amount_paid >= invoice.total_amount:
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
    items.delete()

    sync_booking_payment_status(booking)

    # Charges are represented by BookingServiceCharge and invoice items.
    # Do not subtract them from additional_charges: that field stores
    # independent checkout adjustments, not this linked service ledger.

    if user is not None:
        log_security_event(
            user,
            'financial',
            'charge_reversed',
            description=description or (
                f'Reversed {source_type or "charge"} #{source_id} '
                f'({reversed_amount}) on booking {booking.booking_reference}'
            ),
            metadata={
                'booking_id': booking.id,
                'source_type': source_type,
                'source_id': source_id,
                'amount': str(reversed_amount),
            },
        )
    return reversed_amount
