"""
Audit Logger for Login Events
Provides centralized logging for authentication events

Edited By:
-> Ismail Wasiu Abdul Samad, UWE ID: 24050765
"""

import json
import logging

from django.contrib.auth import get_user_model
from django.utils import timezone
from authentication.models import LoginAuditLog


User = get_user_model()
security_logger = logging.getLogger('security')


class AuditLogger:
    """Centralized audit logging for authentication events"""

    @staticmethod
    def _get_client_ip(request):
        """Extract client IP address from request"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip

    @staticmethod
    def _get_user_agent(request):
        """Extract user agent from request"""
        return request.META.get('HTTP_USER_AGENT', '')[:500]  # Limit to 500 chars

    @staticmethod
    def _emit_event(event_type, request, username, success, failed_attempts=None):
        """Send authentication events to stdout for SIEM collection."""
        payload = {
            'timestamp': timezone.now().isoformat(),
            'event_type': event_type,
            'category': 'authentication',
            'action': event_type,
            'severity': 'warning' if not success or event_type == 'account_locked' else 'info',
            'success': success,
            'actor': username,
            'ip': AuditLogger._get_client_ip(request),
        }
        if failed_attempts is not None:
            payload['failed_attempts'] = failed_attempts
        security_logger.info(json.dumps(payload, ensure_ascii=False))

    @classmethod
    def log_login_success(cls, request, user):
        """
        Log successful login attempt

        Args:
            request: Django request object
            user: User instance
        """
        LoginAuditLog.objects.create(
            event_type='login_success',
            username=user.username,
            user=user,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=True
        )
        cls._emit_event('login_success', request, user.username, True)

    @classmethod
    def log_login_failed(cls, request, username, reason='Invalid credentials', failed_attempts=None):
        """
        Log failed login attempt

        Args:
            request: Django request object
            username: Attempted username
            reason: Reason for failure
            failed_attempts: Number of failed attempts
        """
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            user = None

        LoginAuditLog.objects.create(
            event_type='login_failed',
            username=username,
            user=user,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=False,
            failure_reason=reason,
            failed_attempts_count=failed_attempts
        )
        cls._emit_event('login_failed', request, username, False, failed_attempts)

    @classmethod
    def log_account_locked(cls, request, username, failed_attempts=None):
        """
        Log account lockout event

        Args:
            request: Django request object
            username: Username that was locked
            failed_attempts: Number of failed attempts that triggered lockout
        """
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            user = None

        LoginAuditLog.objects.create(
            event_type='account_locked',
            username=username,
            user=user,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=False,
            failure_reason='Account locked due to multiple failed attempts',
            failed_attempts_count=failed_attempts
        )
        cls._emit_event('account_locked', request, username, False, failed_attempts)

    @classmethod
    def log_logout(cls, request, user):
        """
        Log logout event

        Args:
            request: Django request object
            user: User instance
        """
        LoginAuditLog.objects.create(
            event_type='logout',
            username=user.username if hasattr(user, 'username') else 'unknown',
            user=user if hasattr(user, 'id') else None,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=True
        )
        cls._emit_event('logout', request, getattr(user, 'username', 'unknown'), True)

    
    @classmethod
    def log_password_change(cls, request, user):
        """
        Log password change event

        Args:
            request: Django request object
            user: User instance
        """
        LoginAuditLog.objects.create(
            event_type='password_change',
            username=user.username,
            user=user,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=True,
            failure_reason='password changed successfully changed by the user'
        )
        cls._emit_event('password_change', request, user.username, True)

    @classmethod
    def log_profile_update(cls, request, user, changed_fields_list):
        """
        Log profile update event

        Args:
            request: Django request object
            user: User instance
        """
        message = f'Profile updated. Changed fields: {", ".join(changed_fields_list)}'

        LoginAuditLog.objects.create(
            event_type='profile_update',
            username=user.username,
            user=user,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=True,
            failure_reason=message
        )
        cls._emit_event('profile_update', request, user.username, True)

    '''
    @classmethod
    def log_profile_update_signal(cls, user, source, details):
        """
        Log profile update triggered by a signal (no request object available).
        """
        LoginAuditLog.objects.create(
            event_type='profile_update', 
            username=user.username,
            user=user,
            # ip_address and user_agent will be NULL/blank as request is not available
            success=True,
            failure_reason=f'Source: {source}. Details: {details}'
        )
    '''



    @classmethod
    def log_token_refresh(cls, request, user):
        """
        Log token refresh event

        Args:
            request: Django request object
            user: User instance
        """
        LoginAuditLog.objects.create(
            event_type='token_refresh',
            username=user.username,
            user=user,
            ip_address=cls._get_client_ip(request),
            user_agent=cls._get_user_agent(request),
            success=True
        )
        cls._emit_event('token_refresh', request, user.username, True)

    @classmethod
    def get_recent_logs(cls, username=None, limit=50):
        """
        Get recent audit logs

        Args:
            username: Filter by username (optional)
            limit: Maximum number of logs to return

        Returns:
            QuerySet of LoginAuditLog objects
        """
        logs = LoginAuditLog.objects.all()

        if username:
            logs = logs.filter(username=username)

        return logs[:limit]

    @classmethod
    def get_failed_attempts(cls, username, hours=24):
        """
        Get failed login attempts for a username in the last N hours

        Args:
            username: Username to check
            hours: Number of hours to look back

        Returns:
            QuerySet of failed login attempts
        """
        from django.utils import timezone
        from datetime import timedelta

        since = timezone.now() - timedelta(hours=hours)

        return LoginAuditLog.objects.filter(
            username=username,
            event_type='login_failed',
            timestamp__gte=since
        )

    @classmethod
    def get_suspicious_activity(cls, threshold=5, hours=1):
        """
        Get usernames with suspicious activity (many failed attempts)

        Args:
            threshold: Minimum failed attempts to be considered suspicious
            hours: Time window in hours

        Returns:
            List of dictionaries with username and attempt count
        """
        from django.utils import timezone
        from datetime import timedelta
        from django.db.models import Count

        since = timezone.now() - timedelta(hours=hours)

        suspicious = LoginAuditLog.objects.filter(
            event_type='login_failed',
            timestamp__gte=since
        ).values('username').annotate(
            attempt_count=Count('id')
        ).filter(
            attempt_count__gte=threshold
        ).order_by('-attempt_count')

        return list(suspicious)
