"""Check workspace access on successive requests in a real Django session."""

from django.contrib.auth.models import Group
from django.test import override_settings
from django.urls import include, path
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .api.permissions import HasClinicWorkspaceAccess
from .models import Therapist
from .roles import Role
from .test_auth_api import AuthApiTestBase


class WorkspaceProbe(APIView):
    """Test-only view exercising the permission stack without clinic records."""

    permission_classes = [IsAuthenticated, HasClinicWorkspaceAccess]

    def get(self, request):
        return Response(status=204)


urlpatterns = [
    path("workspace-probe/", WorkspaceProbe.as_view()),
    path("", include("config.urls")),
]


@override_settings(ROOT_URLCONF=__name__)
class WorkspaceSessionTests(AuthApiTestBase):
    def assert_workspace(self, expected_role):
        response = self.client.get("/workspace-probe/")
        self.assertEqual(response.status_code, 204 if expected_role else 403)
        profile = self.client.get(self.me_url)
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["effective_role"], expected_role)

    def test_owner_removal_and_restoration_without_relogin(self):
        self.login_ok(self.client, self.owner.username)
        self.assert_workspace("Owner")
        group = Group.objects.get(name=Role.OWNER.value)
        self.owner.groups.remove(group)
        self.assert_workspace(None)
        self.owner.groups.add(group)
        self.assert_workspace("Owner")

    def test_conflicting_roles_then_switch_to_receptionist(self):
        self.login_ok(self.client, self.owner.username)
        self.assert_workspace("Owner")
        self.owner.groups.add(Group.objects.get(name=Role.RECEPTIONIST.value))
        self.assert_workspace(None)
        self.owner.groups.remove(Group.objects.get(name=Role.OWNER.value))
        self.assert_workspace("Receptionist")

    def test_ot_unlink_and_relink_without_relogin(self):
        self.login_ok(self.client, self.ot1.username)
        self.assert_workspace("OT")
        profile = Therapist.objects.filter(pk=self.therapist_ot1.pk)
        profile.update(user=None)
        self.assert_workspace(None)
        profile.update(user=self.ot1)
        self.assert_workspace("OT")

    def test_anonymous_and_deactivated_account_are_denied(self):
        self.assertEqual(self.client.get("/workspace-probe/").status_code, 403)
        self.login_ok(self.client, self.receptionist.username)
        self.assert_workspace("Receptionist")
        self.receptionist.is_active = False
        self.receptionist.save(update_fields=["is_active"])
        self.assertEqual(self.client.get("/workspace-probe/").status_code, 403)
        self.assertEqual(self.client.get(self.me_url).status_code, 403)
