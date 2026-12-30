"""Daily appointment API views."""

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.settings import APISettings
from rest_framework.views import APIView

from clinic.selectors import daily_appointments_for

from .appointment_serializers import DailyAppointmentSerializer
from .permissions import HasClinicWorkspaceAccess, HasDailyAppointmentReadAccess
from .schedule_dates import sydney_day_bounds

_UNSUPPORTED_PARAMETER_ERROR = "Unsupported query parameter."
_DATE_PARAMETER_COUNT_ERROR = "Provide exactly one date parameter."
_INVALID_DATE_ERROR = "Provide a valid Sydney date in YYYY-MM-DD format."


class DailyAppointmentContentNegotiation(DefaultContentNegotiation):
    """Content negotiation without DRF's query-string format override."""

    settings = APISettings({"URL_FORMAT_OVERRIDE": None})


@method_decorator(never_cache, name="dispatch")
class DailyAppointmentListView(APIView):
    """List visible appointments starting on one Sydney calendar date."""

    authentication_classes = [SessionAuthentication]
    permission_classes = [
        IsAuthenticated,
        HasClinicWorkspaceAccess,
        HasDailyAppointmentReadAccess,
    ]
    renderer_classes = [JSONRenderer]
    content_negotiation_class = DailyAppointmentContentNegotiation
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        if any(key != "date" for key in request.query_params):
            return Response(
                {"detail": _UNSUPPORTED_PARAMETER_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        date_values = request.query_params.getlist("date")
        if len(date_values) != 1:
            return Response(
                {"detail": _DATE_PARAMETER_COUNT_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        requested_date = date_values[0]
        try:
            start_utc, end_utc = sydney_day_bounds(requested_date)
        except ValueError:
            return Response(
                {"detail": _INVALID_DATE_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        appointments = daily_appointments_for(request.user).filter(
            start__gte=start_utc,
            start__lt=end_utc,
        )
        serializer = DailyAppointmentSerializer(appointments, many=True)
        return Response(
            {
                "date": requested_date,
                "timezone": "Australia/Sydney",
                "results": serializer.data,
            }
        )
