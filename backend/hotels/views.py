from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from datetime import date

from .models import (
    Hotel, Room, RoomType, RoomView,
    AmenityCategory, Amenity, RoomAmenity,
    RoomTypePricing, SeasonalPricing, HotelPolicy, Gallery, GalleryImage,
    AncillaryService
)
from .serializers import (
    HotelSerializer, HotelListSerializer, HotelDetailSerializer,
    RoomSerializer, RoomListSerializer, RoomDetailSerializer,
    RoomTypeSerializer, RoomViewSerializer,
    AmenityCategorySerializer, AmenitySerializer, RoomAmenitySerializer,
    RoomTypePricingSerializer, SeasonalPricingSerializer, HotelPolicySerializer,
    GallerySerializer, GalleryImageSerializer,
    PricingCalculationRequestSerializer, RoomAvailabilityRequestSerializer,
    AncillaryServiceSerializer, RoomStatusSerializer
)
from .permissions import (
    IsStaffOrReadOnly, IsHotelManager, HotelObjectPermission,
    ManagerAdminHotelScopedPermission,
)
from core.permissions import (
    HotelScopedObjectPermission, is_admin, is_staff_role, can_manage_hotel,
)
from rest_framework.exceptions import PermissionDenied
from .services import PricingCalculator, BookingService
from .pagination import FlexiblePageNumberPagination


class HotelScopedWriteMixin:
    """Enforce hotel-level access control on create() for scoped models."""
    allow_front_desk = True

    def _resolve_hotel(self, validated_data):
        hotel = validated_data.get('hotel')
        if hotel is not None:
            return hotel
        for key in ('room', 'gallery', 'category', 'amenity', 'service'):
            related = validated_data.get(key)
            if related is None:
                continue
            hotel = getattr(related, 'hotel', None)
            if hotel is not None:
                return hotel
        return None

    def perform_create(self, serializer):
        hotel = self._resolve_hotel(serializer.validated_data)
        if hotel is not None and not can_manage_hotel(
            self.request.user, hotel, allow_front_desk=self.allow_front_desk
        ):
            raise PermissionDenied('You do not have access to this hotel.')
        serializer.save()


# ============== Hotel ViewSets ==============

class HotelViewSet(viewsets.ModelViewSet):
    """ViewSet for Hotel CRUD operations"""
    queryset = Hotel.objects.all()
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly,
        IsStaffOrReadOnly,
        ManagerAdminHotelScopedPermission,
    ]

    def create(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('Only administrators can create hotels.')
        return super().create(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('Only administrators can delete hotels.')
        return super().destroy(request, *args, **kwargs)

    def get_serializer_class(self):
        if self.action == 'list':
            return HotelListSerializer
        if self.action == 'retrieve':
            return HotelDetailSerializer
        return HotelSerializer

    def get_queryset(self):
        queryset = Hotel.objects.all()

        # Filter by manager role - managers can only see hotels they manage
        if self.request.user.is_authenticated:
            user_role = getattr(self.request.user, 'role', None)
            if user_role == 'manager':
                # Managers can only see hotels assigned to them
                queryset = queryset.filter(manager=self.request.user)
            # Admins and staff can see all hotels (no filter)

        # Filter by active status
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')

        # Filter by city
        city = self.request.query_params.get('city')
        if city:
            queryset = queryset.filter(city__icontains=city)

        return queryset


# ============== Room ViewSets ==============

class RoomViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Room CRUD operations"""
    queryset = Room.objects.all()
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly,
        IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]
    pagination_class = FlexiblePageNumberPagination

    def get_serializer_class(self):
        if self.action == 'list':
            return RoomListSerializer
        if self.action == 'retrieve':
            return RoomDetailSerializer
        return RoomSerializer

    def get_queryset(self):
        queryset = Room.objects.select_related('hotel', 'room_type', 'view', 'gallery')

        # Filter by hotel
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)

        # Filter by room type category
        room_type = self.request.query_params.get('room_type')
        if room_type:
            queryset = queryset.filter(room_type_category=room_type)

        # Filter by status
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # Filter by active
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')

        return queryset

    @action(detail=True, methods=['post'], url_path='set-status')
    def set_status(self, request, pk=None):
        """Change housekeeping/maintenance state through the audited workflow."""
        from .services.room_operations import change_room_status

        room = self.get_object()
        serializer = RoomStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated_room = change_room_status(
            room_id=room.pk,
            new_status=serializer.validated_data['status'],
            actor=request.user,
            request=request,
            reason=serializer.validated_data.get('reason', ''),
        )
        return Response(RoomDetailSerializer(updated_room, context=self.get_serializer_context()).data)


class RoomViewViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Room View types"""
    queryset = RoomView.objects.all()
    serializer_class = RoomViewSerializer
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]

    def get_queryset(self):
        queryset = RoomView.objects.all()
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        return queryset


class RoomTypeViewSet(viewsets.ModelViewSet):
    """ViewSet for Room Types"""
    queryset = RoomType.objects.all()
    serializer_class = RoomTypeSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly]


# ============== Amenity ViewSets ==============

class AmenityCategoryViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Amenity Categories"""
    queryset = AmenityCategory.objects.all()
    serializer_class = AmenityCategorySerializer
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]

    def get_queryset(self):
        queryset = AmenityCategory.objects.all()
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        return queryset


class AmenityViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Amenities"""
    queryset = Amenity.objects.all()
    serializer_class = AmenitySerializer
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]

    def get_queryset(self):
        queryset = Amenity.objects.select_related('category')
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        category_id = self.request.query_params.get('category')
        if category_id:
            queryset = queryset.filter(category_id=category_id)
        return queryset


class RoomAmenityViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Room-Amenity assignments"""
    queryset = RoomAmenity.objects.all()
    serializer_class = RoomAmenitySerializer
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]

    def get_queryset(self):
        queryset = RoomAmenity.objects.select_related('room', 'amenity')
        room_id = self.request.query_params.get('room')
        if room_id:
            queryset = queryset.filter(room_id=room_id)
        return queryset


# ============== Pricing ViewSets ==============

class RoomTypePricingViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Room Type Pricing"""
    queryset = RoomTypePricing.objects.all()
    serializer_class = RoomTypePricingSerializer
    allow_front_desk = False
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        ManagerAdminHotelScopedPermission,
    ]

    def get_queryset(self):
        queryset = RoomTypePricing.objects.all()
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        return queryset


class SeasonalPricingViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Seasonal Pricing"""
    queryset = SeasonalPricing.objects.all()
    serializer_class = SeasonalPricingSerializer
    allow_front_desk = False
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        ManagerAdminHotelScopedPermission,
    ]

    def get_queryset(self):
        queryset = SeasonalPricing.objects.all()
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        return queryset


# ============== Policy ViewSets ==============

class HotelPolicyViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Hotel Policies"""
    queryset = HotelPolicy.objects.all()
    serializer_class = HotelPolicySerializer
    allow_front_desk = False
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        ManagerAdminHotelScopedPermission,
    ]

    def get_queryset(self):
        queryset = HotelPolicy.objects.all()
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        policy_type = self.request.query_params.get('policy_type')
        if policy_type:
            queryset = queryset.filter(policy_type=policy_type)
        return queryset


# ============== Gallery ViewSets ==============

class GalleryViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Galleries"""
    queryset = Gallery.objects.all()
    serializer_class = GallerySerializer
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]

    def get_queryset(self):
        queryset = Gallery.objects.prefetch_related('images', 'rooms')
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)
        gallery_type = self.request.query_params.get('gallery_type')
        if gallery_type:
            queryset = queryset.filter(gallery_type=gallery_type)
        return queryset

    def destroy(self, request, *args, **kwargs):
        """Prevent deletion of hotel galleries"""
        instance = self.get_object()
        if instance.gallery_type == 'hotel':
            return Response(
                {'error': 'Cannot delete hotel gallery'},
                status=status.HTTP_400_BAD_REQUEST
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def assign_rooms(self, request, pk=None):
        """Assign rooms to a gallery"""
        gallery = self.get_object()
        if gallery.gallery_type == 'hotel':
            return Response(
                {'error': 'Cannot assign rooms to hotel gallery'},
                status=status.HTTP_400_BAD_REQUEST
            )

        room_ids = request.data.get('room_ids', [])
        if not isinstance(room_ids, list):
            return Response(
                {'error': 'room_ids must be a list'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update rooms to point to this gallery
        rooms = Room.objects.filter(id__in=room_ids, hotel=gallery.hotel)
        rooms.update(gallery=gallery)

        return Response({
            'message': f'Assigned {rooms.count()} rooms to gallery',
            'gallery': GallerySerializer(gallery).data
        })

    @action(detail=True, methods=['post'])
    def unassign_rooms(self, request, pk=None):
        """Unassign rooms from a gallery"""
        gallery = self.get_object()

        room_ids = request.data.get('room_ids', [])
        if not isinstance(room_ids, list):
            return Response(
                {'error': 'room_ids must be a list'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Remove gallery reference from rooms
        rooms = Room.objects.filter(id__in=room_ids, gallery=gallery)
        count = rooms.count()
        rooms.update(gallery=None)

        return Response({
            'message': f'Unassigned {count} rooms from gallery',
            'gallery': GallerySerializer(gallery).data
        })


class GalleryImageViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Gallery Images"""
    queryset = GalleryImage.objects.all()
    serializer_class = GalleryImageSerializer
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        HotelScopedObjectPermission,
    ]

    def get_queryset(self):
        queryset = GalleryImage.objects.select_related('gallery')
        gallery_id = self.request.query_params.get('gallery')
        if gallery_id:
            queryset = queryset.filter(gallery_id=gallery_id)
        return queryset


# ============== Custom API Views ==============

class PricingCalculationView(APIView):
    """API view for calculating room prices"""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PricingCalculationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        room = get_object_or_404(Room, id=serializer.validated_data['room_id'])
        calculator = PricingCalculator()

        try:
            pricing = calculator.calculate_room_price(
                room=room,
                check_in=serializer.validated_data['check_in'],
                check_out=serializer.validated_data['check_out']
            )
            return Response(pricing)
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class RoomAvailabilityView(APIView):
    """API view for checking room availability"""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = RoomAvailabilityRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        hotel = get_object_or_404(Hotel, id=serializer.validated_data['hotel_id'])
        service = BookingService()

        rooms = service.get_available_rooms(
            hotel=hotel,
            check_in=serializer.validated_data['check_in'],
            check_out=serializer.validated_data['check_out'],
            room_type=serializer.validated_data.get('room_type'),
            view_id=serializer.validated_data.get('view_id'),
            min_occupancy=serializer.validated_data.get('min_occupancy'),
            bed_size=serializer.validated_data.get('bed_size')
        )

        return Response({
            'available_rooms': RoomListSerializer(rooms, many=True).data,
            'count': len(rooms),
            'check_in': serializer.validated_data['check_in'].isoformat(),
            'check_out': serializer.validated_data['check_out'].isoformat(),
        })


class OperationsDashboardView(APIView):
    """API view for operations dashboard data"""
    permission_classes = [permissions.IsAuthenticated, IsHotelManager]

    def get(self, request):
        hotel_id = request.query_params.get('hotel')
        if not hotel_id:
            return Response({'error': 'Hotel ID is required'}, status=status.HTTP_400_BAD_REQUEST)

        hotel = get_object_or_404(Hotel, id=hotel_id)
        if not can_manage_hotel(request.user, hotel):
            raise PermissionDenied('You do not have access to this hotel.')
        service = BookingService()

        today = date.today()
        checkins = service.get_today_checkins(hotel)
        checkouts = service.get_today_checkouts(hotel)
        occupancy = service.get_current_occupancy(hotel)

        from bookings.serializers import BookingListSerializer

        return Response({
            'date': today.isoformat(),
            'hotel': HotelListSerializer(hotel).data,
            'occupancy': occupancy,
            'today_checkins': {
                'count': len(checkins),
                'bookings': BookingListSerializer(checkins, many=True).data
            },
            'today_checkouts': {
                'count': len(checkouts),
                'bookings': BookingListSerializer(checkouts, many=True).data
            }
        })


# ============== Ancillary Service ViewSets ==============

class AncillaryServiceViewSet(HotelScopedWriteMixin, viewsets.ModelViewSet):
    """ViewSet for Ancillary Services (Airport Transfer, Breakfast, Spa, Late Checkout, etc.)"""
    queryset = AncillaryService.objects.all()
    serializer_class = AncillaryServiceSerializer
    allow_front_desk = False
    permission_classes = [
        permissions.IsAuthenticatedOrReadOnly, IsStaffOrReadOnly,
        ManagerAdminHotelScopedPermission,
    ]

    def get_queryset(self):
        queryset = AncillaryService.objects.select_related('hotel')

        # Filter by hotel
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            queryset = queryset.filter(hotel_id=hotel_id)

        # Filter by service type
        service_type = self.request.query_params.get('service_type')
        if service_type:
            queryset = queryset.filter(service_type=service_type)

        # Filter by active status
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            queryset = queryset.filter(is_active=is_active.lower() == 'true')

        return queryset.order_by('hotel', 'name')
