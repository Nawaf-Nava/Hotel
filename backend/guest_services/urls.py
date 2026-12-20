from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    FacilityBookingViewSet, FacilityViewSet, LaundryItemPriceViewSet,
    LaundryOrderViewSet, ServiceRequestViewSet,
)

router = DefaultRouter()
router.register(r'requests', ServiceRequestViewSet, basename='service-request')
router.register(r'facilities', FacilityViewSet, basename='facility')
router.register(r'facility-bookings', FacilityBookingViewSet, basename='facility-booking')
router.register(r'laundry-prices', LaundryItemPriceViewSet, basename='laundry-price')
router.register(r'laundry-orders', LaundryOrderViewSet, basename='laundry-order')

urlpatterns = [
    path('', include(router.urls)),
]
