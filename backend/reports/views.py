# Edited By
# -> Ismail Wasiu Abdul Samad, UWE ID: 24050765

from datetime import date, timedelta
from decimal import Decimal
from collections import Counter
from django.db.models import Count, Sum, Avg, F, Q
from django.db.models.functions import TruncDate, TruncMonth, TruncYear, ExtractWeekDay
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError

from bookings.models import Booking, BookingRoom, CheckInRecord
from hotels.models import Hotel, Room
from payments.models import Payment, Invoice, BookingServiceCharge
from core.permissions import is_admin, is_manager, IsAdminOrManagerRole


class ReportsViewSet(viewsets.ViewSet):
    """
    Reports & Analytics API
    Provides occupancy rates, revenue reports, and guest demographics.

    Access is restricted to managers and administrators. Managers may only
    view data for the hotels they manage; administrators see all hotels.
    """
    permission_classes = [IsAuthenticated, IsAdminOrManagerRole]

    # ------------------------------------------------------------------
    # Scoping / validation helpers
    # ------------------------------------------------------------------
    def _hotel_scope(self, request, hotel_id):
        """
        Return (allowed_hotels_queryset, selected_hotel_or_None).
        Raises ValidationError for malformed IDs and returns an empty queryset
        when a manager requests a hotel they do not manage.
        """
        user = request.user
        if is_admin(user):
            hotels = Hotel.objects.all()
        elif is_manager(user):
            hotels = Hotel.objects.filter(manager=user)
        else:
            hotels = Hotel.objects.none()

        if hotel_id in (None, ''):
            return hotels, None

        try:
            hotel_pk = int(hotel_id)
        except (TypeError, ValueError):
            raise ValidationError({'hotel_id': 'Invalid hotel id.'})

        hotel = hotels.filter(id=hotel_pk).first()
        if hotel is None:
            # Do not disclose whether a hotel exists in another manager's scope.
            raise ValidationError({'hotel_id': 'Hotel not found or access denied.'})
        return hotels, hotel

    @staticmethod
    def _parse_date_range(request, default_days):
        try:
            end_param = request.query_params.get('end_date')
            start_param = request.query_params.get('start_date')
            end_date = date.fromisoformat(end_param) if end_param else date.today()
            start_date = (
                date.fromisoformat(start_param)
                if start_param
                else end_date - timedelta(days=default_days)
            )
        except (TypeError, ValueError):
            raise ValidationError(
                {'date': 'Dates must be in YYYY-MM-DD format.'}
            )
        if start_date > end_date:
            raise ValidationError(
                {'date': 'start_date must be on or before end_date.'}
            )
        return start_date, end_date

    @staticmethod
    def _occupied_room_ids(allowed_hotels, selected_hotel, today):
        """Return the set of room IDs currently occupied for the scope."""
        rooms = Room.objects.filter(is_active=True, hotel__in=allowed_hotels)
        if selected_hotel is not None:
            rooms = rooms.filter(hotel=selected_hotel)
        valid_room_ids = set(rooms.values_list('id', flat=True))

        booking_rooms = BookingRoom.objects.filter(
            booking__status='checked_in',
            booking__check_in_date__lte=today,
            booking__check_out_date__gt=today,
            booking__hotel__in=allowed_hotels,
        )
        if selected_hotel is not None:
            booking_rooms = booking_rooms.filter(booking__hotel=selected_hotel)
        occupied = set(
            booking_rooms.values_list('room_id', flat=True)
        )

        # Legacy bookings that only have the direct `room` FK populated.
        legacy = Booking.objects.filter(
            status='checked_in',
            room__isnull=False,
            check_in_date__lte=today,
            check_out_date__gt=today,
            hotel__in=allowed_hotels,
        )
        if selected_hotel is not None:
            legacy = legacy.filter(hotel=selected_hotel)
        occupied.update(legacy.values_list('room_id', flat=True))
        return occupied & valid_room_ids

    # ------------------------------------------------------------------
    # Endpoints
    # ------------------------------------------------------------------
    @action(detail=False, methods=['get'])
    def occupancy(self, request):
        """
        Get occupancy rates for hotels
        Query params:
        - hotel_id: Optional (if not provided, returns aggregate data for allowed hotels)
        - start_date: Start of period (default: 30 days ago)
        - end_date: End of period (default: today)
        """
        hotel_id = request.query_params.get('hotel_id')
        start_date, end_date = self._parse_date_range(request, 30)
        allowed_hotels, selected_hotel = self._hotel_scope(request, hotel_id)

        hotel_name = selected_hotel.name if selected_hotel else "All Hotels"

        room_filter = {'is_active': True, 'hotel__in': allowed_hotels}
        if selected_hotel is not None:
            room_filter['hotel'] = selected_hotel
        rooms_qs = Room.objects.filter(**room_filter)
        total_rooms = rooms_qs.count()

        if total_rooms == 0:
            return Response({
                'hotel_id': hotel_id,
                'hotel_name': hotel_name,
                'total_rooms': 0,
                'occupied_rooms': 0,
                'available_rooms': 0,
                'occupancy_rate': 0,
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat(),
                'by_room_type': [],
                'by_hotel': []
            })

        today = date.today()
        occupied_room_ids = self._occupied_room_ids(
            allowed_hotels, selected_hotel, today
        )
        occupied_rooms = len(occupied_room_ids)
        available_rooms = max(total_rooms - occupied_rooms, 0)
        occupancy_rate = (occupied_rooms / total_rooms) * 100 if total_rooms > 0 else 0

        # Occupancy by room type
        room_rows = list(rooms_qs.values('id', 'room_type_category'))
        type_totals = Counter(row['room_type_category'] for row in room_rows)
        room_category = {
            row['id']: row['room_type_category'] for row in room_rows
        }
        type_occupied = Counter(
            room_category[room_id] for room_id in occupied_room_ids
            if room_id in room_category
        )

        by_room_type = []
        for room_type, total_of_type in type_totals.items():
            occupied_of_type = type_occupied.get(room_type, 0)
            type_occupancy = (
                (occupied_of_type / total_of_type) * 100 if total_of_type > 0 else 0
            )
            by_room_type.append({
                'room_type': room_type or 'Unknown',
                'total': total_of_type,
                'occupied': occupied_of_type,
                'occupancy_rate': round(type_occupancy, 1)
            })

        # Occupancy by hotel (only when showing all hotels in scope)
        by_hotel = []
        if selected_hotel is None:
            for h in allowed_hotels.filter(is_active=True):
                h_total = Room.objects.filter(hotel=h, is_active=True).count()
                h_room_ids = set(
                    Room.objects.filter(hotel=h, is_active=True).values_list('id', flat=True)
                )
                h_occupied = len(
                    self._occupied_room_ids(
                        Hotel.objects.filter(id=h.id), h, today
                    )
                )
                h_available = max(h_total - h_occupied, 0)
                h_rate = (h_occupied / h_total) * 100 if h_total > 0 else 0

                by_hotel.append({
                    'id': h.id,
                    'name': h.name,
                    'total_rooms': h_total,
                    'occupied': h_occupied,
                    'available': h_available,
                    'occupancy_rate': round(h_rate, 1)
                })

        return Response({
            'hotel_id': hotel_id,
            'hotel_name': hotel_name,
            'total_rooms': total_rooms,
            'occupied_rooms': occupied_rooms,
            'available_rooms': available_rooms,
            'occupancy_rate': round(occupancy_rate, 1),
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'by_room_type': by_room_type,
            'by_hotel': by_hotel
        })

    @action(detail=False, methods=['get'])
    def revenue(self, request):
        """
        Get revenue reports
        Query params:
        - hotel_id: Optional (if not provided, returns aggregate data for allowed hotels)
        - start_date: Start of period
        - end_date: End of period
        """
        hotel_id = request.query_params.get('hotel_id')
        start_date, end_date = self._parse_date_range(request, 30)
        allowed_hotels, selected_hotel = self._hotel_scope(request, hotel_id)

        booking_filter = {
            'status__in': ['confirmed', 'checked_in', 'checked_out', 'completed'],
            'created_at__date__gte': start_date,
            'created_at__date__lte': end_date,
            'hotel__in': allowed_hotels,
        }
        if selected_hotel is not None:
            booking_filter['hotel'] = selected_hotel

        bookings = Booking.objects.filter(**booking_filter)

        totals = bookings.aggregate(
            total_revenue=Sum('total_price'),
            total_bookings=Count('id'),
            average_booking_value=Avg('total_price')
        )

        total_revenue = float(totals['total_revenue'] or 0)
        total_bookings = totals['total_bookings'] or 0
        average_booking_value = float(totals['average_booking_value'] or 0)

        pending_filter = {
            'payment_status': 'pending',
            'created_at__date__gte': start_date,
            'created_at__date__lte': end_date,
            'hotel__in': allowed_hotels,
        }
        if selected_hotel is not None:
            pending_filter['hotel'] = selected_hotel

        pending_revenue = Booking.objects.filter(**pending_filter).aggregate(
            total=Sum('total_price')
        )['total'] or 0

        by_payment_status = bookings.values('payment_status').annotate(
            count=Count('id'),
            total=Sum('total_price')
        ).order_by('-total')

        payment_status_data = [{
            'status': item['payment_status'] or 'unknown',
            'count': item['count'],
            'total': float(item['total'] or 0)
        } for item in by_payment_status]

        # Revenue by room type, preferring multi-room booking room entries.
        room_type_totals = {}
        for booking in bookings.prefetch_related('booking_rooms', 'room'):
            entries = list(booking.booking_rooms.all())
            if entries:
                for br in entries:
                    key = br.room_type_category or 'Unknown'
                    room_type_totals[key] = room_type_totals.get(key, Decimal('0')) + br.total_price
            elif booking.room is not None:
                key = booking.room.room_type_category or 'Unknown'
                room_type_totals[key] = (
                    room_type_totals.get(key, Decimal('0')) + booking.total_price
                )
            else:
                key = 'Unknown'
                room_type_totals[key] = (
                    room_type_totals.get(key, Decimal('0')) + booking.total_price
                )

        room_type_data = [{
            'room_type': room_type,
            'bookings': 0,
            'revenue': float(revenue or 0)
        } for room_type, revenue in sorted(
            room_type_totals.items(), key=lambda kv: kv[1], reverse=True
        )]

        by_hotel = []
        if selected_hotel is None:
            hotel_revenue = bookings.values(
                'hotel__id', 'hotel__name'
            ).annotate(
                bookings=Count('id'),
                revenue=Sum('total_price'),
                average=Avg('total_price')
            ).order_by('-revenue')

            for item in hotel_revenue:
                percentage = (
                    (float(item['revenue'] or 0) / total_revenue * 100)
                    if total_revenue > 0 else 0
                )
                by_hotel.append({
                    'id': item['hotel__id'],
                    'name': item['hotel__name'],
                    'bookings': item['bookings'],
                    'revenue': float(item['revenue'] or 0),
                    'average': float(item['average'] or 0),
                    'percentage': round(percentage, 1)
                })

        return Response({
            'hotel_id': hotel_id,
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'total_revenue': total_revenue,
            'total_bookings': total_bookings,
            'average_booking_value': average_booking_value,
            'pending_revenue': float(pending_revenue),
            'by_payment_status': payment_status_data,
            'by_room_type': room_type_data,
            'by_hotel': by_hotel
        })

    @action(detail=False, methods=['get'])
    def guest_demographics(self, request):
        """
        Get guest booking patterns and demographics
        Query params:
        - hotel_id: Optional (if not provided, returns aggregate data for allowed hotels)
        - start_date: Start of period
        - end_date: End of period
        """
        hotel_id = request.query_params.get('hotel_id')
        start_date, end_date = self._parse_date_range(request, 365)
        allowed_hotels, selected_hotel = self._hotel_scope(request, hotel_id)

        booking_filter = {
            'created_at__date__gte': start_date,
            'created_at__date__lte': end_date,
            'hotel__in': allowed_hotels,
        }
        if selected_hotel is not None:
            booking_filter['hotel'] = selected_hotel

        bookings = Booking.objects.filter(**booking_filter)
        total_bookings = bookings.count()

        checkin_filter = {
            'booking__created_at__date__gte': start_date,
            'booking__created_at__date__lte': end_date,
            'booking__hotel__in': allowed_hotels,
        }
        if selected_hotel is not None:
            checkin_filter['booking__hotel'] = selected_hotel

        by_country = CheckInRecord.objects.filter(
            **checkin_filter,
            guest_type='primary'
        ).values('nationality').annotate(
            count=Count('id')
        ).order_by('-count')

        total_checkins = sum(item['count'] for item in by_country)

        country_data = []
        for item in by_country:
            percentage = (item['count'] / total_checkins * 100) if total_checkins > 0 else 0
            country_data.append({
                'country': item['nationality'] or 'Unknown',
                'count': item['count'],
                'percentage': round(percentage, 1)
            })

        if not country_data:
            by_user_country = bookings.values(
                country=F('user__country')
            ).annotate(
                count=Count('id')
            ).order_by('-count')

            for item in by_user_country:
                if item['country']:
                    percentage = (item['count'] / total_bookings * 100) if total_bookings > 0 else 0
                    country_data.append({
                        'country': item['country'],
                        'count': item['count'],
                        'percentage': round(percentage, 1)
                    })

        day_of_week_data = bookings.annotate(
            day_of_week=ExtractWeekDay('check_in_date')
        ).values('day_of_week').annotate(
            count=Count('id')
        ).order_by('day_of_week')

        day_names = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
        bookings_by_day = [{
            'day': day_names[item['day_of_week'] - 1] if item['day_of_week'] else 'Unknown',
            'bookings': item['count']
        } for item in day_of_week_data]

        peak_day = max(bookings_by_day, key=lambda x: x['bookings'])['day'] if bookings_by_day else None

        stay_lengths = [booking.number_of_nights for booking in bookings]
        avg_stay_length = sum(stay_lengths) / len(stay_lengths) if stay_lengths else 0

        repeat_guests = bookings.values('user').annotate(
            booking_count=Count('id')
        ).filter(booking_count__gt=1).count()

        lead_times = []
        for booking in bookings:
            lead_time = (booking.check_in_date - booking.created_at.date()).days
            if lead_time >= 0:
                lead_times.append(lead_time)
        avg_lead_time = sum(lead_times) / len(lead_times) if lead_times else 0

        return Response({
            'hotel_id': hotel_id,
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'total_bookings': total_bookings,
            'by_country': country_data,
            'bookings_by_day_of_week': bookings_by_day,
            'booking_patterns': {
                'average_stay': round(avg_stay_length, 1),
                'repeat_guests': repeat_guests,
                'average_lead_time': round(avg_lead_time, 0),
                'peak_booking_day': peak_day
            }
        })

    @action(detail=False, methods=['get'])
    def dashboard_summary(self, request):
        """
        Get dashboard summary for managers
        Query params:
        - hotel_id: Optional (if not provided, returns aggregate data for allowed hotels)
        """
        hotel_id = request.query_params.get('hotel_id')
        allowed_hotels, selected_hotel = self._hotel_scope(request, hotel_id)

        today = date.today()

        booking_filter = {
            'status__in': ['confirmed', 'checked_in', 'checked_out', 'completed'],
            'hotel__in': allowed_hotels,
        }
        if selected_hotel is not None:
            booking_filter['hotel'] = selected_hotel

        all_bookings = Booking.objects.filter(**booking_filter)
        total_bookings = all_bookings.count()
        total_revenue = all_bookings.aggregate(total=Sum('total_price'))['total'] or 0

        active_filter = {'status': 'checked_in', 'hotel__in': allowed_hotels}
        if selected_hotel is not None:
            active_filter['hotel'] = selected_hotel
        active_guests = Booking.objects.filter(**active_filter).aggregate(
            total=Sum('guests_count')
        )['total'] or 0

        room_filter = {'is_active': True, 'hotel__in': allowed_hotels}
        if selected_hotel is not None:
            room_filter['hotel'] = selected_hotel
        total_rooms = Room.objects.filter(**room_filter).count()

        occupied_rooms = len(
            self._occupied_room_ids(allowed_hotels, selected_hotel, today)
        )
        occupancy_rate = (occupied_rooms / total_rooms) * 100 if total_rooms > 0 else 0

        status_filter = {'hotel__in': allowed_hotels}
        if selected_hotel is not None:
            status_filter['hotel'] = selected_hotel

        bookings_by_status = Booking.objects.filter(**status_filter).values('status').annotate(
            count=Count('id')
        )

        total_all = sum(item['count'] for item in bookings_by_status)
        status_data = []
        for item in bookings_by_status:
            percentage = (item['count'] / total_all * 100) if total_all > 0 else 0
            status_data.append({
                'status': item['status'],
                'count': item['count'],
                'percentage': round(percentage, 1)
            })

        top_hotels = []
        if selected_hotel is None:
            hotel_stats = Booking.objects.filter(
                status__in=['confirmed', 'checked_in', 'checked_out', 'completed'],
                hotel__in=allowed_hotels,
            ).values('hotel__id', 'hotel__name').annotate(
                bookings=Count('id'),
                revenue=Sum('total_price')
            ).order_by('-revenue')[:5]

            for item in hotel_stats:
                h_id = item['hotel__id']
                hotel_obj = allowed_hotels.filter(id=h_id).first()
                h_total_rooms = Room.objects.filter(hotel_id=h_id, is_active=True).count()
                h_occupied = len(
                    self._occupied_room_ids(
                        Hotel.objects.filter(id=h_id), hotel_obj, today
                    )
                ) if hotel_obj else 0
                h_occupancy = (h_occupied / h_total_rooms * 100) if h_total_rooms > 0 else 0

                top_hotels.append({
                    'id': h_id,
                    'name': item['hotel__name'],
                    'bookings': item['bookings'],
                    'revenue': float(item['revenue'] or 0),
                    'occupancy_rate': round(h_occupancy, 1)
                })

        return Response({
            'date': today.isoformat(),
            'hotel_id': hotel_id,
            'total_bookings': total_bookings,
            'total_revenue': float(total_revenue),
            'active_guests': active_guests,
            'occupancy_rate': round(occupancy_rate, 1),
            'bookings_by_status': status_data,
            'top_hotels': top_hotels
        })

    @action(detail=False, methods=['get'])
    def service_popularity(self, request):
        """
        Get service popularity data - which ancillary services are most selected by guests
        Query params:
        - hotel_id: Optional (filter by hotel)
        """
        hotel_id = request.query_params.get('hotel_id')
        allowed_hotels, selected_hotel = self._hotel_scope(request, hotel_id)

        filters = {'booking__hotel__in': allowed_hotels}
        if selected_hotel is not None:
            filters['booking__hotel'] = selected_hotel

        service_data = BookingServiceCharge.objects.filter(
            **filters
        ).values('service_name').annotate(
            total_bookings=Count('booking', distinct=True),
            total_quantity=Sum('quantity'),
            total_revenue=Sum('total_price')
        ).order_by('-total_bookings')

        services = [{
            'name': item['service_name'],
            'booking_count': item['total_bookings'],
            'quantity': item['total_quantity'],
            'total_revenue': float(item['total_revenue'] or 0)
        } for item in service_data]

        total_bookings_with_services = BookingServiceCharge.objects.filter(
            **filters
        ).values('booking').distinct().count()

        total_service_revenue = sum(d['total_revenue'] for d in services)

        return Response({
            'hotel_id': hotel_id,
            'services': services,
            'summary': {
                'total_bookings_with_services': total_bookings_with_services,
                'total_service_revenue': total_service_revenue,
                'most_popular_service': services[0]['name'] if services else None
            }
        })
