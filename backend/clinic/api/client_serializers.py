"""Read-only serializers for client profile API responses."""

from rest_framework import serializers


class ClientContactSerializer(serializers.Serializer):
    """Serialize one visible guardian link for a client profile."""

    code = serializers.CharField(read_only=True, source="guardian.code")
    name = serializers.CharField(read_only=True, source="guardian.name")
    email = serializers.CharField(read_only=True, source="guardian.email")
    is_primary = serializers.BooleanField(read_only=True)


class ClientProfileSerializer(serializers.Serializer):
    """Serialize one visible client profile with scoped family contacts.

    Reference and contact data come only from the queryset annotations and
    prefetched links prepared by ``client_profiles_for``. Missing therapist
    annotations produce a null JSON value; absent contacts produce an empty
    array.
    """

    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    assigned_therapist_code = serializers.CharField(
        read_only=True,
        allow_null=True,
        source="visible_assigned_therapist_code",
    )
    contacts = ClientContactSerializer(
        read_only=True,
        many=True,
        source="visible_contacts",
    )
