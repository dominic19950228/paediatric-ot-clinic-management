"""Root URL configuration for the Paediatric OT Clinic Management System."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("clinic.api.urls")),
]
