# Edited By
# -> Ahmed Looth Adam, UWE ID: 24050761

from rest_framework import permissions
from core.permissions import can_access_booking, is_staff_role


class IsOwnerOrStaff(permissions.BasePermission):
    """
    Allow users to access only their own bookings unless they are staff,
    manager or admin responsible for the booking's hotel.
    """
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        return can_access_booking(request.user, obj)

    @staticmethod
    def is_staff_user(user):
        return is_staff_role(user)
