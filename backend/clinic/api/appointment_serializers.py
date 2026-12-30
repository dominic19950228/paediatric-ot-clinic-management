"""Read-only serializers for daily appointment API responses."""

from rest_framework import serializers
from zoneinfo import ZoneInfo

SYDNEY_TIMEZONE = ZoneInfo("Australia/Sydney")


class AppointmentClientSerializer(serializers.Serializer):
    """Serialize the limited client summary exposed on appointments."""

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class DailyAppointmentSerializer(serializers.Serializer):
    """Serialize one appointment for the daily schedule.

    Reference codes come only from pre-authorised queryset annotations named
    ``visible_therapist_code`` and ``visible_room_code``. Missing or null
    annotations produce null JSON values rather than falling back to related
    model data.
    """

    code = serializers.CharField(read_only=True)
    start = serializers.DateTimeField(
        read_only=True,
        format="iso-8601",
        default_timezone=SYDNEY_TIMEZONE,
    )
    end = serializers.DateTimeField(
        read_only=True,
        format="iso-8601",
        default_timezone=SYDNEY_TIMEZONE,
    )
    status = serializers.CharField(read_only=True)
    client = AppointmentClientSerializer(read_only=True)
    therapist_code = serializers.CharField(
        read_only=True,
        allow_null=True,
        source="visible_therapist_code",
    )
    room_code = serializers.CharField(
        read_only=True,
        allow_null=True,
        source="visible_room_code",
    )
