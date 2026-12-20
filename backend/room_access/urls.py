from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import LockEventViewSet, RoomAccessCredentialViewSet, SmartLockViewSet

router = DefaultRouter()
router.register(r'locks', SmartLockViewSet, basename='smart-lock')
router.register(r'credentials', RoomAccessCredentialViewSet, basename='room-access-credential')
router.register(r'events', LockEventViewSet, basename='lock-event')

urlpatterns = [
    path('', include(router.urls)),
]
