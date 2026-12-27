"""Serializers for the clinic authentication API."""

from django.contrib.auth import get_user_model
from rest_framework import serializers

from clinic.access import resolve_business_role, resolve_therapist
from clinic.roles import Role

_RECOGNISED_ROLES = frozenset(role.value for role in Role)


class StrictCharField(serializers.CharField):
    """CharField that rejects non-string JSON values instead of coercing them."""

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class LoginSerializer(serializers.Serializer):
    """Credentials accepted by the login endpoint.

    Only username and password are accepted; group names, role names and
    privilege flags are rejected so they can never influence authentication.
    """

    username = StrictCharField(
        max_length=get_user_model()._meta.get_field("username").max_length,
    )
    password = StrictCharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        unexpected = set(self.initial_data) - {"username", "password"}
        if unexpected:
            raise serializers.ValidationError("Unexpected fields.")
        return attrs


class UserProfileSerializer(serializers.Serializer):
    """Read-only profile of the authenticated user.

    Exposes identity and business-role information only. Passwords, email,
    session identifiers, staff/superuser flags and permission internals are
    deliberately omitted.
    """

    id = serializers.ReadOnlyField()
    username = serializers.ReadOnlyField()
    first_name = serializers.ReadOnlyField()
    last_name = serializers.ReadOnlyField()
    roles = serializers.SerializerMethodField()
    therapist_code = serializers.SerializerMethodField()
    effective_role = serializers.SerializerMethodField()

    def get_roles(self, user):
        return sorted(
            group.name
            for group in user.groups.all()
            if group.name in _RECOGNISED_ROLES
        )

    def get_therapist_code(self, user):
        profile = getattr(user, "therapist_profile", None)
        return profile.code if profile is not None else None

    def get_effective_role(self, user):
        """Return the user's eligible clinic workspace role, or None."""
        role = resolve_business_role(user)
        if role is None:
            return None
        if role is Role.OT and resolve_therapist(user) is None:
            return None
        if role in (Role.OWNER, Role.RECEPTIONIST, Role.OT):
            return role.value
        return None
