"""URL routing for the clinic REST API."""

from django.urls import path

from .appointment_views import DailyAppointmentListView
from .auth_views import (
    CsrfTokenView,
    CurrentUserView,
    LoginView,
    LogoutView,
)
from .client_views import ClientProfileView
from .views import HealthCheckView

app_name = "clinic_api"

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health"),
    path("auth/csrf/", CsrfTokenView.as_view(), name="auth-csrf"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/me/", CurrentUserView.as_view(), name="auth-me"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path(
        "appointments/",
        DailyAppointmentListView.as_view(),
        name="appointment-list",
    ),
    path(
        "clients/<str:code>/",
        ClientProfileView.as_view(),
        name="client-detail",
    ),
]
