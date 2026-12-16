from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    RestaurantViewSet, MenuCategoryViewSet, MenuItemViewSet,
    InventoryItemViewSet, RestaurantTableViewSet, RestaurantOrderViewSet,
)

router = DefaultRouter()
router.register(r'restaurants', RestaurantViewSet, basename='restaurant')
router.register(r'menu-categories', MenuCategoryViewSet, basename='menu-category')
router.register(r'menu-items', MenuItemViewSet, basename='menu-item')
router.register(r'inventory', InventoryItemViewSet, basename='restaurant-inventory')
router.register(r'tables', RestaurantTableViewSet, basename='restaurant-table')
router.register(r'orders', RestaurantOrderViewSet, basename='restaurant-order')

urlpatterns = [
    path('', include(router.urls)),
]
