"""Regression tests for Django Admin access restrictions.

These tests specify that Django Admin must only be available to active
staff superusers. Business role membership alone must never grant Admin
access. Some tests intentionally fail against the current Admin
configuration until the access restriction is implemented.
"""

from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from .models import Appointment
from .selector_test_base import SelectorTestBase

User = get_user_model()

_TEST_PASSWORD = "selector-admin-test-password"


class AdminAccessRestrictionTests(SelectorTestBase):
    """Verify that only active staff superusers reach Django Admin."""

    def _set_staff(self, user):
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        return user

    def _assert_admin_access_denied(self, url):
        response = self.client.get(url)
        if response.status_code == 302:
            location = urlparse(response["Location"])
            self.assertEqual(location.path, reverse("admin:login"))
            query = parse_qs(location.query)
            self.assertEqual(query.get("next"), [url])
        else:
            self.assertEqual(response.status_code, 403)

    def _protected_admin_urls(self):
        urls = [
            reverse("admin:index"),
            reverse("admin:clinic_client_changelist"),
            reverse("admin:clinic_guardian_changelist"),
            reverse("admin:clinic_clientguardian_changelist"),
            reverse("admin:clinic_appointment_changelist"),
            reverse("admin:clinic_waitlistentry_changelist"),
            reverse("admin:clinic_site_changelist"),
            reverse("admin:clinic_room_changelist"),
            reverse("admin:clinic_therapist_changelist"),
            reverse(
                "admin:clinic_client_change", args=[self.c01.pk]
            ),
            reverse(
                "admin:clinic_guardian_change", args=[self.g01.pk]
            ),
            reverse(
                "admin:clinic_appointment_change", args=[self.a06.pk]
            ),
            reverse("admin:clinic_appointment_add"),
        ]
        return urls

    def _appointment_change_payload(self, appointment, status):
        local_start = timezone.localtime(appointment.start)
        local_end = timezone.localtime(appointment.end)
        return {
            "code": appointment.code,
            "client": appointment.client_id,
            "therapist": appointment.therapist_id,
            "room": appointment.room_id,
            "start_0": local_start.date().isoformat(),
            "start_1": local_start.time().strftime("%H:%M:%S"),
            "end_0": local_end.date().isoformat(),
            "end_1": local_end.time().strftime("%H:%M:%S"),
            "status": status,
            "_save": "Save",
        }

    def test_anonymous_user_cannot_access_admin(self):
        self.client.logout()
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_non_staff_business_users_cannot_access_admin(self):
        for user in (self.owner, self.receptionist, self.ot1_user):
            with self.subTest(user=user.username):
                self.assertTrue(user.is_active)
                self.assertFalse(user.is_staff)
                self.assertFalse(user.is_superuser)
                self.client.force_login(user)
                for url in self._protected_admin_urls():
                    with self.subTest(url=url):
                        self._assert_admin_access_denied(url)
                self.client.logout()

    def test_inactive_superuser_cannot_access_admin(self):
        self.superuser.is_active = False
        self.superuser.save(update_fields=["is_active"])
        self.client.force_login(self.superuser)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_non_staff_superuser_cannot_access_admin(self):
        self.superuser.is_staff = False
        self.superuser.save(update_fields=["is_staff"])
        self.client.force_login(self.superuser)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_staff_owner_cannot_access_admin(self):
        self._set_staff(self.owner)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active)
        self.assertTrue(self.owner.is_staff)
        self.assertFalse(self.owner.is_superuser)
        self.assertIn(self.owner_group, self.owner.groups.all())

        self.client.force_login(self.owner)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_staff_receptionist_cannot_access_admin(self):
        self._set_staff(self.receptionist)
        self.receptionist.refresh_from_db()
        self.assertTrue(self.receptionist.is_staff)
        self.assertFalse(self.receptionist.is_superuser)
        self.assertIn(
            self.receptionist_group, self.receptionist.groups.all()
        )

        self.client.force_login(self.receptionist)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_staff_ot_cannot_access_admin(self):
        self._set_staff(self.ot1_user)
        self.ot1_user.refresh_from_db()
        self.assertTrue(self.ot1_user.is_staff)
        self.assertFalse(self.ot1_user.is_superuser)
        self.assertIn(self.ot_group, self.ot1_user.groups.all())

        self.client.force_login(self.ot1_user)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_staff_user_without_business_role_cannot_access_admin(self):
        self._set_staff(self.no_role)
        self.no_role.refresh_from_db()
        self.assertTrue(self.no_role.is_staff)
        self.assertFalse(self.no_role.is_superuser)
        self.assertEqual(self.no_role.groups.count(), 0)

        self.client.force_login(self.no_role)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                self._assert_admin_access_denied(url)

    def test_active_staff_superuser_can_access_admin(self):
        self.assertTrue(self.superuser.is_active)
        self.assertTrue(self.superuser.is_staff)
        self.assertTrue(self.superuser.is_superuser)

        self.client.force_login(self.superuser)
        for url in self._protected_admin_urls():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

    def test_staff_non_superuser_cannot_login_through_admin_form(self):
        self._set_staff(self.ot1_user)
        self.ot1_user.set_password(_TEST_PASSWORD)
        self.ot1_user.save(update_fields=["password"])

        response = self.client.post(
            reverse("admin:login"),
            {
                "username": self.ot1_user.username,
                "password": _TEST_PASSWORD,
                "next": reverse("admin:index"),
            },
        )

        self.assertIn(response.status_code, (200, 403))
        if response.status_code == 200:
            self.assertIsNotNone(response.context)
            self.assertIn("form", response.context)
            self.assertTrue(response.context["form"].errors)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_superuser_can_login_through_admin_form(self):
        self.superuser.set_password(_TEST_PASSWORD)
        self.superuser.save(update_fields=["password"])

        response = self.client.post(
            reverse("admin:login"),
            {
                "username": self.superuser.username,
                "password": _TEST_PASSWORD,
                "next": reverse("admin:index"),
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"], reverse("admin:index")
        )
        self.assertEqual(
            self.client.session["_auth_user_id"],
            str(self.superuser.pk),
        )
        index_response = self.client.get(reverse("admin:index"))
        self.assertEqual(index_response.status_code, 200)

    def test_staff_ot_cannot_modify_appointment_through_admin(self):
        self._set_staff(self.ot1_user)
        appointment = self.a06
        original = {
            "code": appointment.code,
            "client_id": appointment.client_id,
            "therapist_id": appointment.therapist_id,
            "room_id": appointment.room_id,
            "start": appointment.start,
            "end": appointment.end,
            "status": appointment.status,
        }
        url = reverse(
            "admin:clinic_appointment_change", args=[appointment.pk]
        )
        payload = self._appointment_change_payload(
            appointment, Appointment.Status.CONFIRMED
        )

        self.client.force_login(self.ot1_user)
        with self.subTest(check="access_denied"):
            response = self.client.post(url, payload)
            self._assert_admin_access_denied_response(response, url)

        appointment.refresh_from_db()
        with self.subTest(check="record_unchanged"):
            self.assertEqual(appointment.code, original["code"])
            self.assertEqual(
                appointment.client_id, original["client_id"]
            )
            self.assertEqual(
                appointment.therapist_id, original["therapist_id"]
            )
            self.assertEqual(appointment.room_id, original["room_id"])
            self.assertEqual(appointment.start, original["start"])
            self.assertEqual(appointment.end, original["end"])
            self.assertEqual(appointment.status, original["status"])

    def _assert_admin_access_denied_response(self, response, url):
        if response.status_code == 302:
            location = urlparse(response["Location"])
            self.assertEqual(location.path, reverse("admin:login"))
            query = parse_qs(location.query)
            self.assertEqual(query.get("next"), [url])
        else:
            self.assertEqual(response.status_code, 403)

    def test_superuser_can_modify_appointment_through_admin(self):
        appointment = self.a06
        original = {
            "code": appointment.code,
            "client_id": appointment.client_id,
            "therapist_id": appointment.therapist_id,
            "room_id": appointment.room_id,
            "start": appointment.start,
            "end": appointment.end,
        }
        url = reverse(
            "admin:clinic_appointment_change", args=[appointment.pk]
        )
        payload = self._appointment_change_payload(
            appointment, Appointment.Status.CONFIRMED
        )

        self.client.force_login(self.superuser)
        response = self.client.post(url, payload)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"],
            reverse("admin:clinic_appointment_changelist"),
        )
        appointment.refresh_from_db()
        self.assertEqual(
            appointment.status, Appointment.Status.CONFIRMED
        )
        self.assertEqual(
            appointment.client_id, original["client_id"]
        )
        self.assertEqual(
            appointment.therapist_id, original["therapist_id"]
        )
        self.assertEqual(appointment.room_id, original["room_id"])
        self.assertEqual(appointment.start, original["start"])
        self.assertEqual(appointment.end, original["end"])
        self.assertEqual(appointment.code, original["code"])
