from django.contrib import admin
from django.http import JsonResponse
from django.views.decorators.http import require_safe
from django.contrib.auth import views as auth_views
from django.urls import include, path
from warehouse.views import dashboard

@require_safe
def healthz(request):
    return JsonResponse({"status": "ok"})

urlpatterns = [
    path("healthz/", healthz, name="healthz"),
    path("", dashboard, name="dashboard"),
    path("login/", auth_views.LoginView.as_view(template_name="warehouse/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
    path("api/", include("warehouse.urls")),
]
