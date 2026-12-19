from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import MaterialViewSet, IssueOrderViewSet, categories
router = DefaultRouter()
router.register("materials", MaterialViewSet, basename="material")
router.register("orders", IssueOrderViewSet, basename="order")
urlpatterns = [path("categories/", categories, name="categories")] + router.urls
