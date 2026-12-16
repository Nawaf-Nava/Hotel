from rest_framework import permissions
from core.permissions import is_admin, is_staff_role, can_manage_hotel


class IsServiceRequestParticipant(permissions.BasePermission):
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
