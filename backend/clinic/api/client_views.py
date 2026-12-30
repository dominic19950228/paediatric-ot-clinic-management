"""Client profile API views."""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from clinic.models import Client
from clinic.selectors import client_profiles_for

from .appointment_views import DailyAppointmentContentNegotiation
from .client_serializers import ClientProfileSerializer
from .permissions import HasClientProfileReadAccess, HasClinicWorkspaceAccess

_UNSUPPORTED_PARAMETER_ERROR = "Unsupported query parameter."
_NOT_FOUND_ERROR = "Not found."


@method_decorator(never_cache, name="dispatch")
class ClientProfileView(APIView):
    """Return one visible client's profile and permitted family contacts."""

    authentication_classes = [SessionAuthentication]
    permission_classes = [
        IsAuthenticated,
        HasClinicWorkspaceAccess,
        HasClientProfileReadAccess,
    ]
    renderer_classes = [JSONRenderer]
    content_negotiation_class = DailyAppointmentContentNegotiation
    http_method_names = ["get", "head", "options"]

    def get(self, request, code):
        if request.query_params:
            return Response(
                {"detail": _UNSUPPORTED_PARAMETER_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        code_max_length = Client._meta.get_field("code").max_length
        if len(code) > code_max_length:
            return Response(
                {"detail": _NOT_FOUND_ERROR},
                status=status.HTTP_404_NOT_FOUND,
            )

        client = client_profiles_for(request.user).filter(code=code).first()
        if client is None:
            return Response(
                {"detail": _NOT_FOUND_ERROR},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = ClientProfileSerializer(client)
        return Response(serializer.data)
