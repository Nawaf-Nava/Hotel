from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import DepartmentViewSet, PositionViewSet, StaffShiftViewSet

router = DefaultRouter()
router.register(r'departments', DepartmentViewSet, basename='staff-department')
router.register(r'positions', PositionViewSet, basename='staff-position')
router.register(r'shifts', StaffShiftViewSet, basename='staff-shift')

urlpatterns = [
    path('', include(router.urls)),
]
