"""Security alert creation and notification fan-out."""

from django.utils import timezone

from core.audit import log_security_event
from core.models import Notification, SecurityAlert


def raise_security_alert(
    *,
    title,
    message,
    category='other',
    severity='warning',
    hotel=None,
    source='',
    metadata=None,
    related_user=None,
    actor=None,
    request=None,
    notify=True,
    audit=True,
):
    """Persist a security alert, push an in-app notification, and audit it.

    Never include secrets or raw credentials in ``metadata``.
    """
    if severity not in dict(SecurityAlert.SEVERITY_CHOICES):
        severity = 'warning'
    if category not in dict(SecurityAlert.CATEGORY_CHOICES):
        category = 'other'
    metadata = dict(metadata or {})

    alert = SecurityAlert.objects.create(
        hotel=hotel,
        category=category,
        severity=severity,
        title=str(title)[:200],
        message=str(message),
        source=str(source)[:50],
        metadata=metadata,
        related_user=related_user,
    )

    if notify:
        roles = ('admin', 'manager') if severity == 'critical' else ('all',)
        for role in roles:
            Notification.objects.create(
                notification_type='security_alert',
                title=f'Security Alert: {alert.title}',
                message=alert.message,
                link='/security',
                target_role=role,
                target_hotel=hotel,
            )

    if audit:
        log_security_event(
            actor,
            'security',
            'security_alert_raised',
            description=f'[{severity}:{category}] {title}',
            request=request,
            metadata={
                'alert_id': alert.id,
                'category': category,
                'severity': severity,
                'source': source,
                **metadata,
            },
            target_user=related_user,
        )
    return alert


def acknowledge_alert(alert, *, user):
    if alert.acknowledged_at is None:
        alert.acknowledged_by = user
        alert.acknowledged_at = timezone.now()
        alert.save(update_fields=['acknowledged_by', 'acknowledged_at'])
    return alert
