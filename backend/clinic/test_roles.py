from enum import StrEnum

from django.contrib.auth.models import Permission
from django.test import SimpleTestCase, TestCase

from .roles import Role, get_role_permissions

OWNER_PERMISSIONS = frozenset(
    {
        "clinic.view_site",
        "clinic.add_site",
        "clinic.change_site",
        "clinic.view_room",
        "clinic.add_room",
        "clinic.change_room",
        "clinic.view_therapist",
        "clinic.add_therapist",
        "clinic.change_therapist",
        "clinic.view_client",
        "clinic.add_client",
        "clinic.change_client",
        "clinic.view_guardian",
        "clinic.add_guardian",
        "clinic.change_guardian",
        "clinic.view_clientguardian",
        "clinic.add_clientguardian",
        "clinic.change_clientguardian",
        "clinic.view_appointment",
        "clinic.add_appointment",
        "clinic.change_appointment",
        "clinic.view_waitlistentry",
        "clinic.add_waitlistentry",
        "clinic.change_waitlistentry",
    }
)

RECEPTIONIST_PERMISSIONS = frozenset(
    {
        "clinic.view_site",
        "clinic.view_room",
        "clinic.view_therapist",
        "clinic.view_client",
        "clinic.add_client",
        "clinic.change_client",
        "clinic.view_guardian",
        "clinic.add_guardian",
        "clinic.change_guardian",
        "clinic.view_clientguardian",
        "clinic.add_clientguardian",
        "clinic.change_clientguardian",
        "clinic.view_appointment",
        "clinic.add_appointment",
        "clinic.change_appointment",
        "clinic.view_waitlistentry",
        "clinic.add_waitlistentry",
        "clinic.change_waitlistentry",
    }
)

OT_PERMISSIONS = frozenset(
    {
        "clinic.view_site",
        "clinic.view_room",
        "clinic.view_therapist",
        "clinic.view_client",
        "clinic.view_guardian",
        "clinic.view_clientguardian",
        "clinic.view_appointment",
        "clinic.add_appointment",
        "clinic.change_appointment",
    }
)

EXPECTED_PERMISSIONS = {
    Role.OWNER: OWNER_PERMISSIONS,
    Role.RECEPTIONIST: RECEPTIONIST_PERMISSIONS,
    Role.OT: OT_PERMISSIONS,
}


class RoleDefinitionTests(SimpleTestCase):
    def test_exactly_three_business_roles_exist(self):
        self.assertEqual(len(Role), 3)

    def test_role_names_match_required_names(self):
        self.assertTrue(issubclass(Role, StrEnum))
        self.assertEqual(
            [role.value for role in Role],
            ["Owner", "Receptionist", "OT"],
        )

    def test_owner_has_exactly_24_permissions(self):
        permissions = get_role_permissions(Role.OWNER)

        self.assertEqual(len(permissions), 24)

    def test_receptionist_has_exactly_18_permissions(self):
        permissions = get_role_permissions(Role.RECEPTIONIST)

        self.assertEqual(len(permissions), 18)

    def test_ot_has_exactly_9_permissions(self):
        permissions = get_role_permissions(Role.OT)

        self.assertEqual(len(permissions), 9)

    def test_role_permission_sets_match_expected_exactly(self):
        for role in Role:
            with self.subTest(role=role.value):
                self.assertEqual(
                    get_role_permissions(role),
                    EXPECTED_PERMISSIONS[role],
                )

        for role_name, expected in (
            ("Owner", OWNER_PERMISSIONS),
            ("Receptionist", RECEPTIONIST_PERMISSIONS),
            ("OT", OT_PERMISSIONS),
        ):
            with self.subTest(role_name=role_name):
                self.assertEqual(get_role_permissions(role_name), expected)

    def test_no_business_role_has_delete_permissions(self):
        for role in Role:
            with self.subTest(role=role.value):
                delete_permissions = [
                    permission
                    for permission in get_role_permissions(role)
                    if permission.split(".", 1)[1].startswith("delete_")
                ]
                self.assertEqual(delete_permissions, [])

    def test_no_business_role_has_auth_or_admin_permissions(self):
        for role in Role:
            with self.subTest(role=role.value):
                permissions = get_role_permissions(role)
                self.assertFalse(
                    any(
                        permission.startswith(("auth.", "admin."))
                        for permission in permissions
                    )
                )

    def test_ot_has_no_waiting_list_permissions(self):
        permissions = get_role_permissions(Role.OT)

        self.assertFalse(
            any("waitlistentry" in permission for permission in permissions)
        )

    def test_receptionist_cannot_modify_therapists_sites_or_rooms(self):
        permissions = get_role_permissions(Role.RECEPTIONIST)

        for model_name in ("therapist", "site", "room"):
            with self.subTest(model=model_name):
                self.assertIn(f"clinic.view_{model_name}", permissions)
                for action in ("add", "change", "delete"):
                    with self.subTest(action=action, model=model_name):
                        self.assertNotIn(
                            f"clinic.{action}_{model_name}",
                            permissions,
                        )

    def test_unknown_roles_are_rejected(self):
        for invalid_role in ("Unknown", "owner", "", None, 123):
            with self.subTest(invalid_role=invalid_role):
                with self.assertRaises(ValueError):
                    get_role_permissions(invalid_role)

    def test_permission_collections_cannot_be_mutated(self):
        permissions = get_role_permissions(Role.OWNER)

        self.assertIsInstance(permissions, frozenset)
        with self.assertRaises(AttributeError):
            permissions.add("clinic.delete_client")
        with self.assertRaises(TypeError):
            permissions["new"] = "clinic.delete_client"
        self.assertEqual(get_role_permissions(Role.OWNER), OWNER_PERMISSIONS)

    def test_definitions_cannot_grant_access_to_an_unlisted_future_model(self):
        future_permissions = frozenset(
            {
                "clinic.view_futuremodel",
                "clinic.add_futuremodel",
                "clinic.change_futuremodel",
                "clinic.delete_futuremodel",
            }
        )

        for role in Role:
            with self.subTest(role=role.value):
                permissions = get_role_permissions(role)
                self.assertTrue(permissions.isdisjoint(future_permissions))
                self.assertFalse(any("*" in permission for permission in permissions))


class RolePermissionRecordTests(TestCase):
    def test_all_defined_permissions_match_django_permission_records(self):
        actual_clinic_permissions = {
            f"clinic.{codename}"
            for codename in Permission.objects.filter(
                content_type__app_label="clinic"
            ).values_list("codename", flat=True)
        }
        self.assertTrue(actual_clinic_permissions)

        for role in Role:
            with self.subTest(role=role.value):
                defined_permissions = get_role_permissions(role)
                missing = defined_permissions - actual_clinic_permissions
                self.assertEqual(missing, set())

    def test_permission_lookup_does_not_execute_sql_queries(self):
        with self.assertNumQueries(0):
            for role in Role:
                with self.subTest(role=role.value):
                    get_role_permissions(role)
            for role_name in ("Owner", "Receptionist", "OT"):
                get_role_permissions(role_name)
