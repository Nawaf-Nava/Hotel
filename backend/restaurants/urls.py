from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    RestaurantViewSet, MenuCategoryViewSet, MenuItemViewSet,
    InventoryItemViewSet, RestaurantTableViewSet, RestaurantOrderViewSet,
    BuffetSessionViewSet, BuffetBookingViewSet,
)

router = DefaultRouter()
router.register(r'restaurants', RestaurantViewSet, basename='restaurant')
router.register(r'menu-categories', MenuCategoryViewSet, basename='menu-category')
router.register(r'menu-items', MenuItemViewSet, basename='menu-item')
router.register(r'inventory', InventoryItemViewSet, basename='restaurant-inventory')
router.register(r'tables', RestaurantTableViewSet, basename='restaurant-table')
router.register(r'orders', RestaurantOrderViewSet, basename='restaurant-order')
router.register(r'buffet-sessions', BuffetSessionViewSet, basename='buffet-session')
router.register(r'buffet-bookings', BuffetBookingViewSet, basename='buffet-booking')

urlpatterns = [
    path('', include(router.urls)),
]
