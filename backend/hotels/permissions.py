from rest_framework import permissions

from core.permissions import (
    is_admin,
    is_manager,
    is_staff_role,
    can_manage_hotel,
    get_obj_hotel,
)


class IsStaffOrReadOnly(permissions.BasePermission):
    """
    Staff roles (front desk, manager, admin) can perform write actions.
    Non-staff users can only read (GET, HEAD, OPTIONS).
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_staff_role(request.user)


class IsHotelManager(permissions.BasePermission):
    """
    Allow hotel managers and administrators only.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return is_manager(request.user) or is_admin(request.user)


class IsAssignedManager(permissions.BasePermission):
    """
    Only managers assigned to a specific hotel (or admins) can access its data.
    """

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if is_admin(request.user):
            return True
        hotel = get_obj_hotel(obj)
        return hotel is not None and hotel.manager_id == request.user.id


class CanManageBooking(permissions.BasePermission):
    """
    Booking owner or staff responsible for the hotel can manage a booking.
    """

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(obj, 'user_id', None) == request.user.id:
            return True
        return can_manage_hotel(request.user, getattr(obj, 'hotel', None))


class IsAdminUser(permissions.BasePermission):
    """Only administrators can access."""

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsOwnerOrStaff(permissions.BasePermission):
    """Object owner or staff responsible for the object's hotel can access."""

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(obj, 'user_id', None) == request.user.id:
            return True
        if is_admin(request.user):
            return True
        return can_manage_hotel(request.user, get_obj_hotel(obj))


class HotelObjectPermission(permissions.BasePermission):
    """
    Read access is public; writes require admin or the manager/front-desk
    staff responsible for the object's hotel.
    """

    allow_front_desk = True

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        if is_admin(request.user):
            return True
        hotel = get_obj_hotel(obj)
        if hotel is None:
            return is_staff_role(request.user)
        return can_manage_hotel(
            request.user, hotel, allow_front_desk=self.allow_front_desk
        )


class ManagerAdminHotelScopedPermission(HotelObjectPermission):
    """Hotel-scoped writes reserved for managers/admins (e.g. pricing/policies)."""

    allow_front_desk = False
