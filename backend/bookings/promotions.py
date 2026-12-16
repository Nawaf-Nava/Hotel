"""Server-side promotion validation and redemption."""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import PromoCode, PromoCodeRedemption


@transaction.atomic
def apply_promotion(*, code, hotel, user, booking, subtotal, now=None):
    """Validate, calculate and atomically redeem one promotion for a booking."""
    normalized = (code or '').strip().upper()
    if not normalized:
        return Decimal('0.00')

    now = now or timezone.now()
    try:
        promo = PromoCode.objects.select_for_update().get(code__iexact=normalized)
    except PromoCode.DoesNotExist:
        raise ValidationError({'promo_code': 'The promotion code is invalid or unavailable.'})

    if not promo.is_active or (promo.hotel_id and promo.hotel_id != hotel.id):
        raise ValidationError({'promo_code': 'The promotion code is invalid or unavailable.'})
    if now < promo.starts_at or (promo.expires_at and now >= promo.expires_at):
        raise ValidationError({'promo_code': 'The promotion code is not currently valid.'})
    if subtotal < promo.minimum_booking_amount:
        raise ValidationError({
            'promo_code': 'The booking does not meet the minimum amount for this promotion.'
        })

    if promo.usage_limit is not None and promo.redemptions.count() >= promo.usage_limit:
        raise ValidationError({'promo_code': 'The promotion usage limit has been reached.'})
    user_uses = PromoCodeRedemption.objects.filter(promo=promo, user=user).count()
    if user_uses >= promo.usage_limit_per_user:
        raise ValidationError({'promo_code': 'You have already used this promotion the maximum number of times.'})

    if promo.discount_type == 'percentage':
        discount = (subtotal * promo.discount_value / Decimal('100')).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )
    else:
        discount = min(subtotal, promo.discount_value)

    if promo.max_discount is not None:
        discount = min(discount, promo.max_discount)
    discount = min(subtotal, discount).quantize(Decimal('0.01'))
    if discount <= 0:
        raise ValidationError({'promo_code': 'The promotion does not produce a valid discount.'})

    PromoCodeRedemption.objects.create(
        promo=promo,
        booking=booking,
        user=user,
        code_snapshot=promo.code,
        subtotal=subtotal,
        discount_amount=discount,
    )
    return discount
