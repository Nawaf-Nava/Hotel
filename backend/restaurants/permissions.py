from rest_framework import permissions
from core.permissions import (
    is_admin, is_staff_role, can_manage_hotel, can_access_booking,
)


class IsRestaurantStaffOrReadOnly(permissions.BasePermission):
    """Anyone may read menus; only hotel staff/managers/admins may modify."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_staff_role(request.user)


class RestaurantScopedObjectPermission(permissions.BasePermission):
    """Writes are limited to staff responsible for the object's hotel."""

    allow_front_desk = True

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if is_admin(request.user):
            return True
        hotel = getattr(obj, 'hotel', None)
        if hotel is None:
            restaurant = getattr(obj, 'restaurant', None)
            hotel = getattr(restaurant, 'hotel', None)
        if hotel is None:
            return False
        return can_manage_hotel(
            request.user, hotel, allow_front_desk=self.allow_front_desk
        )


class IsRestaurantOrderParticipant(permissions.BasePermission):
    """Guests access only their own orders; staff only their hotel's orders."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if is_admin(user):
            return True
        if is_staff_role(user):
            return can_manage_hotel(user, obj.hotel)
        return (
            obj.guest_id == user.id
            or (obj.booking_id and obj.booking.user_id == user.id)
        )


class CanChargeOrderToBooking(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)
