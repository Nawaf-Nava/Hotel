"""
Core Views - Notification API endpoints

Created By: Ismail Wasiu Abdul Samad, UWE ID: 24050765
"""

from django.db.models import Q
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from .models import AuditLog, Notification, NotificationRead, SecurityAlert
from .serializers import (
    AuditLogSerializer, NotificationSerializer, SecurityAlertSerializer,
)
from .permissions import IsAdminRole
from hotels.pagination import FlexiblePageNumberPagination


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    API endpoint for managing notifications.

    Notifications are filtered based on:
    - User's role (admin sees all, manager/staff see their hotel's)
    - Target role of the notification
    - Target hotel (for managers/staff)
    """

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        """
        Filter notifications based on user role and assigned hotel.
        """
        user = self.request.user
        user_role = user.role

        # Base queryset
        queryset = Notification.objects.all()

        # Admins see all notifications targeted to admin or all
        if user_role == 'admin':
            queryset = queryset.filter(
                Q(target_role='admin') | Q(target_role='all')
            )

        # Managers see notifications for hotels they manage + all manager notifications
        elif user_role == 'manager':
            from hotels.models import Hotel
            managed_ids = list(
                Hotel.objects.filter(manager=user).values_list('id', flat=True)
            )
            hotel_filter = Q(target_hotel__isnull=True) | Q(target_hotel_id__in=managed_ids)
            role_filter = Q(target_role='manager') | Q(target_role='all')
            queryset = queryset.filter(hotel_filter & role_filter)

        # Staff see notifications for their hotel + all staff notifications
        elif user_role == 'staff':
            hotel_filter = Q(target_hotel__isnull=True) | Q(target_hotel=user.assigned_hotel)
            role_filter = Q(target_role='staff') | Q(target_role='all')
            queryset = queryset.filter(hotel_filter & role_filter)

        # Guests don't see staff notifications
        else:
            return Notification.objects.none()

        # Also include notifications specifically targeted to this user
        queryset = queryset | Notification.objects.filter(target_user=user)

        return queryset.distinct().order_by('-created_at')

    def list(self, request, *args, **kwargs):
        """Override list to limit results to 50 notifications."""
        queryset = self.filter_queryset(self.get_queryset())[:50]
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        """Get count of unread notifications for the current user."""
        queryset = self.get_queryset()
        read_ids = NotificationRead.objects.filter(
            user=request.user
        ).values_list('notification_id', flat=True)

        unread_count = queryset.exclude(id__in=read_ids).count()

        return Response({'unread_count': unread_count})

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark a specific notification as read."""
        notification = self.get_object()

        NotificationRead.objects.get_or_create(
            notification=notification,
            user=request.user
        )

        return Response({'status': 'marked as read'})

    @action(detail=False, methods=['post'])
    def mark_all_read(self, request):
        """Mark all notifications as read for the current user."""
        queryset = self.get_queryset()

        # Get notifications not yet read
        read_ids = NotificationRead.objects.filter(
            user=request.user
        ).values_list('notification_id', flat=True)

        unread = queryset.exclude(id__in=read_ids)

        # Create read records for all unread
        read_records = [
            NotificationRead(notification=n, user=request.user)
            for n in unread
        ]
        NotificationRead.objects.bulk_create(read_records, ignore_conflicts=True)

        return Response({'status': 'all marked as read'})

    @action(detail=False, methods=['post'])
    def clear_all(self, request):
        """
        Clear all notifications for the current user.
        This marks them as read (doesn't delete them).
        """
        return self.mark_all_read(request)


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only audit log API. Append-only: only admins may view."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated, IsAdminRole]
    pagination_class = FlexiblePageNumberPagination

    def get_queryset(self):
        qs = AuditLog.objects.select_related(
            'actor', 'target_user', 'hotel'
        ).order_by('-action_time')
        for param, field in (
            ('action', 'action_type__icontains'),
            ('action_type', 'action_type__icontains'),
            ('severity', 'severity'),
            ('hotel', 'hotel_id'),
            ('actor', 'actor_id'),
            ('success', 'success'),
        ):
            value = self.request.query_params.get(param)
            if value is not None and value != '':
                if field == 'success':
                    value = value.lower() in ('true', '1', 'yes')
                qs = qs.filter(**{field: value})
        return qs


class SecurityAlertViewSet(viewsets.ReadOnlyModelViewSet):
    """Real-time security alerts scoped to staff-accessible hotels."""

    serializer_class = SecurityAlertSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = FlexiblePageNumberPagination

    def get_queryset(self):
        from core.models import SecurityAlert
        from core.permissions import accessible_hotels, is_admin, is_staff_role
        from django.db.models import Q

        user = self.request.user
        if not is_staff_role(user):
            return SecurityAlert.objects.none()
        qs = SecurityAlert.objects.select_related(
            'hotel', 'related_user', 'acknowledged_by'
        )
        if not is_admin(user):
            hotel_ids = list(accessible_hotels(user).values_list('id', flat=True))
            qs = qs.filter(Q(hotel_id__in=hotel_ids) | Q(hotel__isnull=True, related_user=user))
        for param, field in (
            ('category', 'category'),
            ('severity', 'severity'),
            ('hotel', 'hotel_id'),
            ('source', 'source'),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        acknowledged = self.request.query_params.get('acknowledged')
        if acknowledged is not None and acknowledged != '':
            if acknowledged.lower() in ('true', '1', 'yes'):
                qs = qs.filter(acknowledged_at__isnull=False)
            elif acknowledged.lower() in ('false', '0', 'no'):
                qs = qs.filter(acknowledged_at__isnull=True)
        return qs.order_by('-created_at')

    @action(detail=False, methods=['get'])
    def unacknowledged_count(self, request):
        return Response({
            'unacknowledged_count': self.get_queryset().filter(
                acknowledged_at__isnull=True
            ).count()
        })

    @action(detail=True, methods=['post'])
    def acknowledge(self, request, pk=None):
        from core.permissions import can_manage_hotel, is_admin
        from .alerts import acknowledge_alert

        alert = self.get_object()
        allowed = is_admin(request.user) or (
            alert.hotel is not None and can_manage_hotel(request.user, alert.hotel)
        )
        if not allowed:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('You do not have permission to acknowledge this alert.')
        alert = acknowledge_alert(alert, user=request.user)
        from core.audit import log_event
        log_event(
            request,
            action='security_alert_acknowledge',
            target=alert,
            hotel=alert.hotel,
            description=f'Security alert {alert.id} acknowledged',
            metadata={'alert_id': alert.id, 'severity': alert.severity},
        )
        return Response(self.get_serializer(alert).data)


_PROCESS_STARTED_MONOTONIC = __import__('time').monotonic()


class SystemMonitoringView(APIView):
    """Administrator monitoring: usage, security and performance snapshot."""

    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        from core.permissions import IsAdminRole
        return [IsAuthenticated(), IsAdminRole()]

    def get(self, request):
        import time as _time
        from datetime import timedelta
        from django.contrib.auth import get_user_model
        from django.core.cache import cache
        from django.db import connection
        from django.db.models import Q
        from django.utils import timezone

        started = getattr(request, '_monitoring_started', None)
        started = started if started is not None else _time.perf_counter()

        now = timezone.now()
        since_24h = now - timedelta(hours=24)
        User = get_user_model()

        try:
            from bookings.models import Booking
            from hotels.models import Hotel, Room
            from payments.models import Payment
            from core.models import AuditLog, SecurityAlert
            from authentication.models import LoginAuditLog
            from room_access.models import LockEvent, RoomAccessCredential, SmartLock

            active_bookings = Booking.objects.filter(
                status__in=['confirmed', 'checked_in']
            ).count()
            pending_payments = Payment.objects.filter(status='pending').count()
            active_locks = SmartLock.objects.filter(is_active=True).count()
            active_credentials = RoomAccessCredential.objects.filter(
                status='active', valid_until__gte=now
            ).count()
            open_alerts = SecurityAlert.objects.filter(
                acknowledged_at__isnull=True
            ).count()
            critical_alerts_24h = SecurityAlert.objects.filter(
                severity='critical', created_at__gte=since_24h
            ).count()
            audit_events_24h = AuditLog.objects.filter(
                action_time__gte=since_24h
            ).count()
            security_events_24h = AuditLog.objects.filter(
                action_time__gte=since_24h,
                severity__in=['warning', 'critical'],
            ).count()
            failed_logins_24h = LoginAuditLog.objects.filter(
                timestamp__gte=since_24h,
                event_type__in=['login_failed', 'account_locked'],
            ).count()
            lock_events_24h = LockEvent.objects.filter(
                occurred_at__gte=since_24h
            ).count()
            recent_alerts = list(
                SecurityAlert.objects.order_by('-created_at')[:10].values(
                    'id', 'category', 'severity', 'title', 'source',
                    'acknowledged_at', 'created_at',
                )
            )
            recent_events = list(
                AuditLog.objects.filter(
                    action_time__gte=since_24h
                ).order_by('-action_time')[:10].values(
                    'id', 'actor__username', 'action_type', 'severity',
                    'success', 'action_time',
                )
            )
            counts = {
                'users': User.objects.count(),
                'active_users': User.objects.filter(is_active=True).count(),
                'hotels': Hotel.objects.count(),
                'rooms': Room.objects.count(),
                'active_bookings': active_bookings,
                'pending_payments': pending_payments,
                'active_smart_locks': active_locks,
                'active_access_credentials': active_credentials,
            }
        except Exception:
            counts = {}
            open_alerts = 0
            critical_alerts_24h = 0
            audit_events_24h = 0
            security_events_24h = 0
            failed_logins_24h = 0
            lock_events_24h = 0
            recent_alerts = []
            recent_events = []

        cache_ok = True
        try:
            cache.set('monitoring:ping', 'ok', 5)
            cache_ok = cache.get('monitoring:ping') == 'ok'
        except Exception:
            cache_ok = False

        db_ok = True
        try:
            connection.ensure_connection()
        except Exception:
            db_ok = False

        return Response({
            'status': 'healthy' if db_ok and cache_ok else 'degraded',
            'generated_at': now,
            'uptime_seconds': int(_time.monotonic() - _PROCESS_STARTED_MONOTONIC),
            'database': {
                'ok': db_ok,
                'vendor': getattr(connection, 'vendor', 'unknown'),
            },
            'cache': {'ok': cache_ok},
            'response_time_ms': round(
                (_time.perf_counter() - started) * 1000, 2
            ),
            'counts': counts,
            'security': {
                'open_alerts': open_alerts,
                'critical_alerts_24h': critical_alerts_24h,
                'audit_events_24h': audit_events_24h,
                'security_events_24h': security_events_24h,
                'failed_logins_24h': failed_logins_24h,
                'lock_events_24h': lock_events_24h,
                'recent_alerts': recent_alerts,
                'recent_events': recent_events,
            },
            'polling': {'alert_interval_seconds': 10},
        })
