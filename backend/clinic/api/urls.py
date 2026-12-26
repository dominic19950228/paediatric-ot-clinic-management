"""URL routing for the clinic REST API."""

from django.urls import path

from .views import HealthCheckView

app_name = "clinic_api"

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health"),
]
