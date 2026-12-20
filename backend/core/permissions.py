"""
Shared role-based access control helpers and DRF permission classes.
"""

from rest_framework import permissions


class IsAuthenticatedOrScopedOAuth(permissions.BasePermission):
    """Preserve JWT access and require method scopes on OAuth access tokens."""

    def has_permission(self, request, view):
        if not is_authenticated(request.user):
            return False
        if not hasattr(request.auth, 'scope'):
            return True

        from oauth2_provider.contrib.rest_framework import TokenHasReadWriteScope

        return TokenHasReadWriteScope().has_permission(request, view)


STAFF_ROLES = {'staff', 'manager', 'admin'}


def get_role(user):
    return getattr(user, 'role', None)


def is_authenticated(user):
    return bool(user and getattr(user, 'is_authenticated', False))


def is_admin(user):
    return is_authenticated(user) and (
        getattr(user, 'is_superuser', False) or get_role(user) == 'admin'
    )


def is_manager(user):
    return is_authenticated(user) and get_role(user) == 'manager'


def is_staff_role(user):
    """Any operational staff role (front desk, manager, admin)."""
    return is_authenticated(user) and (
        getattr(user, 'is_superuser', False) or get_role(user) in STAFF_ROLES
    )


def can_manage_hotel(user, hotel, allow_front_desk=True):
    """Return True if the user is allowed to manage the given hotel."""
    if not is_authenticated(user) or hotel is None:
        return False
    if is_admin(user):
        return True

    role = get_role(user)
    if role == 'manager':
        return getattr(hotel, 'manager_id', None) == user.id
    if role == 'staff' and allow_front_desk:
        assigned_hotel_id = getattr(user, 'assigned_hotel_id', None)
        if assigned_hotel_id:
            return assigned_hotel_id == hotel.id
        # Single-property deployments keep a safe fallback for unassigned
        # front-desk accounts. In multi-hotel deployments unassigned staff
        # receive no access until an administrator assigns them to a hotel.
        from hotels.models import Hotel
        if Hotel.objects.count() == 1:
            return Hotel.objects.filter(id=hotel.id).exists()
        return False
    return False


def can_access_booking(user, booking):
    if not is_authenticated(user) or booking is None:
        return False
    if booking.user_id == user.id:
        return True
    return can_manage_hotel(user, booking.hotel)


def accessible_hotels(user):
    """Return a queryset of hotels the user may access.

    Admins see all hotels; managers see hotels they manage; front-desk staff
    are limited to their assigned hotel (or all hotels when unassigned, for
    single-property deployments); guests get none.
    """
    from hotels.models import Hotel

    if not is_authenticated(user):
        return Hotel.objects.none()
    if is_admin(user):
        return Hotel.objects.all()
    role = get_role(user)
    if role == 'manager':
        return Hotel.objects.filter(manager=user)
    if role == 'staff':
        assigned = getattr(user, 'assigned_hotel_id', None)
        if assigned:
            return Hotel.objects.filter(id=assigned)
        if Hotel.objects.count() == 1:
            return Hotel.objects.all()
        return Hotel.objects.none()
    return Hotel.objects.none()


def get_obj_hotel(obj):
    """Best-effort extraction of the hotel related to a model instance."""
    from hotels.models import Hotel

    if isinstance(obj, Hotel):
        return obj

    hotel = getattr(obj, 'hotel', None)
    if hotel is not None:
        return hotel

    for attr in ('booking', 'room', 'gallery', 'category', 'amenity', 'service'):
        related = getattr(obj, attr, None)
        if related is not None:
            hotel = get_obj_hotel(related)
            if hotel is not None:
                return hotel
    return None


class IsStaffRoleOrReadOnly(permissions.BasePermission):
    """Authenticated staff roles can write; everyone with read access can read."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_staff_role(request.user)


class IsAdminOrManagerRole(permissions.BasePermission):
    """Allow only admin or manager roles."""

    def has_permission(self, request, view):
        return bool(
            is_admin(request.user) or is_manager(request.user)
        )


class IsAdminRole(permissions.BasePermission):
    """Allow only administrators."""

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsManagerOrAdminOrReadOnly(permissions.BasePermission):
    """Allow read-only access publicly and writes only for managers/admins."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(is_admin(request.user) or is_manager(request.user))


class HotelScopedObjectPermission(permissions.BasePermission):
    """
    Restrict writes on hotel-scoped objects to administrators or the
    manager/staff member responsible for that object's hotel.
    """

    allow_front_desk = True

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if is_admin(request.user):
            return True
        hotel = get_obj_hotel(obj)
        if hotel is None:
            # Global configuration objects (e.g. RoomType) are editable by
            # operational staff roles.
            return is_staff_role(request.user)
        return can_manage_hotel(
            request.user, hotel, allow_front_desk=self.allow_front_desk
        )


class IsHotelManagerOrAdminRole(permissions.BasePermission):
    """Allow manager or admin roles only (hotel-scoped checks are separate)."""

    def has_permission(self, request, view):
        return bool(is_admin(request.user) or is_manager(request.user))


# Least-privilege module matrix.  Each module maps to the roles that may use
# it and (optionally) the roles that may perform write/privileged actions.
MODULE_ACCESS = {
    'bookings': {'staff', 'manager', 'admin'},
    'rooms': {'staff', 'manager', 'admin'},
    'restaurants': {'staff', 'manager', 'admin'},
    'extra_services': {'staff', 'manager', 'admin'},
    'payments': {'manager', 'admin'},
    'invoices': {'staff', 'manager', 'admin'},
    'staff': {'manager', 'admin'},
    'reports': {'manager', 'admin'},
    'audit': {'admin'},
}

# Modules where front-desk staff may only perform safe read or operational
# actions, while managers/admins have full control.
FINANCIAL_ADMIN_ONLY = {'payments', 'reports', 'staff', 'audit'}


class HasModuleRole(permissions.BasePermission):
    """Check the requesting user's role against a module permission matrix.

    Usage::

        class MyViewSet(viewsets.ModelViewSet):
            permission_classes = [IsAuthenticated, HasModuleRole]
            module = 'restaurants'
            write_roles = {'manager', 'admin'}  # optional override
    """

    message = 'You do not have permission to access this module.'

    def has_permission(self, request, view):
        user = request.user
        if not is_authenticated(user):
            return False
        if is_admin(user) or getattr(user, 'is_superuser', False):
            return True
        module = getattr(view, 'module', None)
        if not module:
            raise RuntimeError('View using HasModuleRole must define `module`.')
        role = get_role(user)
        allowed = MODULE_ACCESS.get(module, set())
        if role not in allowed:
            return False
        if request.method not in permissions.SAFE_METHODS:
            write_roles = getattr(view, 'write_roles', None)
            if write_roles is not None:
                return role in write_roles
            if module in FINANCIAL_ADMIN_ONLY:
                return role in {'manager', 'admin'}
        return True


def ensure_hotel_access(user, hotel):
    """Shallow helper used by views to validate hotel scoping."""
    return can_manage_hotel(user, hotel)
