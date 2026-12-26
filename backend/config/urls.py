"""Root URL configuration for the Paediatric OT Clinic Management System."""
from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
]
