"""
Core URLs - Notification endpoints

Created By: Ismail Wasiu Abdul Samad, UWE ID: 24050765
"""

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    AuditLogViewSet, NotificationViewSet, SecurityAlertViewSet,
    SystemMonitoringView,
)

router = DefaultRouter()
router.register(r'notifications', NotificationViewSet, basename='notification')
router.register(r'audit-logs', AuditLogViewSet, basename='audit-log')
router.register(r'security-alerts', SecurityAlertViewSet, basename='security-alert')

urlpatterns = [
    path('monitoring/overview/', SystemMonitoringView.as_view(), name='monitoring-overview'),
    path('', include(router.urls)),
]
