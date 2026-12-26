"""Regression tests for clinic.access.resolve_therapist eligibility."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .access import resolve_therapist
from .models import Therapist
from .roles import Role


class TherapistEligibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()

        cls.owner_group = Group.objects.create(name=Role.OWNER.value)
        cls.receptionist_group = Group.objects.create(
            name=Role.RECEPTIONIST.value
        )
        cls.ot_group = Group.objects.create(name=Role.OT.value)
        cls.auditors_group = Group.objects.create(name="Auditors")

        def make_user(username, groups=(), **kwargs):
            user = user_model.objects.create_user(
                username=username, password=None, **kwargs
            )
            if groups:
                user.groups.add(*groups)
            return user

        def make_therapist(code, user):
            return Therapist.objects.create(code=code, user=user)

        cls.ot1_user = make_user("therapist-ot1", groups=[cls.ot_group])
        cls.ot1 = make_therapist("T-OT1", cls.ot1_user)

        cls.ot2_user = make_user("therapist-ot2", groups=[cls.ot_group])
        cls.ot2 = make_therapist("T-OT2", cls.ot2_user)

        cls.ot_auditors_user = make_user(
            "therapist-ot-auditors",
            groups=[cls.ot_group, cls.auditors_group],
        )
        cls.ot_auditors = make_therapist("T-OTA", cls.ot_auditors_user)

        cls.ot_staff_user = make_user(
            "therapist-ot-staff",
            groups=[cls.ot_group],
            is_staff=True,
        )
        cls.ot_staff = make_therapist("T-OTS", cls.ot_staff_user)

        cls.owner_user = make_user(
            "therapist-owner", groups=[cls.owner_group]
        )
        cls.owner_therapist = make_therapist("T-OWN", cls.owner_user)

        cls.receptionist_user = make_user(
            "therapist-receptionist", groups=[cls.receptionist_group]
        )
        cls.receptionist_therapist = make_therapist(
            "T-REC", cls.receptionist_user
        )

        cls.ot_unlinked = make_user("therapist-ot-unlinked", groups=[cls.ot_group])

        cls.no_role_user = make_user("therapist-no-role")
        cls.no_role_therapist = make_therapist("T-NOR", cls.no_role_user)

        cls.auditors_user = make_user(
            "therapist-auditors-only", groups=[cls.auditors_group]
        )
        cls.auditors_therapist = make_therapist("T-AUD", cls.auditors_user)

        cls.dual_owner_ot_user = make_user(
            "therapist-dual-owner-ot",
            groups=[cls.owner_group, cls.ot_group],
        )
        cls.dual_owner_ot_therapist = make_therapist(
            "T-DUO", cls.dual_owner_ot_user
        )

        cls.dual_receptionist_ot_user = make_user(
            "therapist-dual-receptionist-ot",
            groups=[cls.receptionist_group, cls.ot_group],
        )
        cls.dual_receptionist_ot_therapist = make_therapist(
            "T-DRT", cls.dual_receptionist_ot_user
        )

        cls.inactive_ot_user = make_user(
            "therapist-inactive-ot",
            groups=[cls.ot_group],
            is_active=False,
        )
        cls.inactive_ot_therapist = make_therapist(
            "T-INA", cls.inactive_ot_user
        )

        cls.superuser_ot = user_model.objects.create_superuser(
            username="therapist-superuser-ot", password=None
        )
        cls.superuser_ot.groups.add(cls.ot_group)
        cls.superuser_ot_therapist = make_therapist(
            "T-SUP", cls.superuser_ot
        )

    def test_eligible_ot_users_resolve_to_linked_therapists(self):
        cases = {
            "therapist-ot1": self.ot1,
            "therapist-ot2": self.ot2,
            "therapist-ot-auditors": self.ot_auditors,
            "therapist-ot-staff": self.ot_staff,
        }
        user_model = get_user_model()
        for username, expected in cases.items():
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                result = resolve_therapist(user)
                self.assertIsInstance(result, Therapist)
                self.assertEqual(result.pk, expected.pk)
                self.assertEqual(result.user_id, user.pk)
                self.assertEqual(result.code, expected.code)

    def test_ineligible_users_resolve_to_none(self):
        cases = {
            "therapist-owner": self.owner_therapist,
            "therapist-receptionist": self.receptionist_therapist,
            "therapist-ot-unlinked": None,
            "therapist-no-role": self.no_role_therapist,
            "therapist-auditors-only": self.auditors_therapist,
            "therapist-dual-owner-ot": self.dual_owner_ot_therapist,
            "therapist-dual-receptionist-ot": (
                self.dual_receptionist_ot_therapist
            ),
            "therapist-inactive-ot": self.inactive_ot_therapist,
            "therapist-superuser-ot": self.superuser_ot_therapist,
        }
        user_model = get_user_model()
        for username, expected_therapist in cases.items():
            with self.subTest(username=username):
                user = user_model.objects.get(username=username)
                if expected_therapist is not None:
                    linked = Therapist.objects.get(
                        user_id=user.pk
                    )
                    self.assertEqual(linked.pk, expected_therapist.pk)
                self.assertIsNone(resolve_therapist(user))

        self.assertIsNone(resolve_therapist(AnonymousUser()))
        self.assertIsNone(resolve_therapist(None))

    def test_each_ot_resolves_to_own_therapist_only(self):
        user_model = get_user_model()
        ot1 = user_model.objects.get(username="therapist-ot1")
        ot2 = user_model.objects.get(username="therapist-ot2")

        result1 = resolve_therapist(ot1)
        result2 = resolve_therapist(ot2)

        self.assertIsInstance(result1, Therapist)
        self.assertIsInstance(result2, Therapist)
        self.assertEqual(result1.pk, self.ot1.pk)
        self.assertEqual(result2.pk, self.ot2.pk)
        self.assertNotEqual(result1.pk, result2.pk)

    def test_identity_matching_ignores_usernames_and_codes(self):
        user_model = get_user_model()
        unrelated_user = user_model.objects.create_user(
            username="unrelated-login-name", password=None
        )
        unrelated_user.groups.add(self.ot_group)
        odd_therapist = Therapist.objects.create(
            code="T-ZZ-99", user=unrelated_user
        )

        result = resolve_therapist(unrelated_user)

        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, odd_therapist.pk)
        self.assertEqual(result.code, "T-ZZ-99")
        self.assertNotEqual(result.code, unrelated_user.username)

    def test_unlinked_therapist_with_matching_code_is_ignored(self):
        user_model = get_user_model()
        ot_user = user_model.objects.create_user(
            username="therapist-no-link", password=None
        )
        ot_user.groups.add(self.ot_group)

        orphan = Therapist.objects.create(
            code="therapist-no-link", user=None
        )
        orphan_pk = orphan.pk
        count_before = Therapist.objects.count()

        result = resolve_therapist(ot_user)

        self.assertIsNone(result)
        orphan.refresh_from_db()
        self.assertIsNone(orphan.user_id)
        self.assertEqual(orphan.pk, orphan_pk)
        self.assertEqual(Therapist.objects.count(), count_before)


class TherapistRelationshipFreshnessTests(TestCase):
    """resolve_therapist must reflect the latest database state."""

    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.ot_group = Group.objects.create(name=Role.OT.value)
        cls.user_model = user_model

    def make_ot_user(self, username):
        user = self.user_model.objects.create_user(
            username=username, password=None
        )
        user.groups.add(self.ot_group)
        return user

    def test_newly_linked_therapist_is_resolved(self):
        user = self.make_ot_user("fresh-link")
        self.assertIsNone(resolve_therapist(user))

        therapist = Therapist.objects.create(
            code="FRESH-01", user_id=user.pk
        )
        result = resolve_therapist(user)

        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, therapist.pk)
        self.assertEqual(result.user_id, user.pk)

    def test_removed_relationship_returns_none(self):
        user = self.make_ot_user("fresh-remove")
        therapist = Therapist.objects.create(
            code="FRESH-02", user_id=user.pk
        )
        self.assertEqual(resolve_therapist(user).pk, therapist.pk)

        updated = Therapist.objects.filter(pk=therapist.pk).update(
            user_id=None
        )
        self.assertEqual(updated, 1)

        self.assertIsNone(resolve_therapist(user))
        therapist.refresh_from_db()
        self.assertIsNone(therapist.user_id)

    def test_reassigned_relationship_resolves_new_therapist(self):
        user = self.make_ot_user("fresh-reassign")
        therapist_a = Therapist.objects.create(
            code="FRESH-03A", user_id=user.pk
        )
        therapist_b = Therapist.objects.create(
            code="FRESH-03B", user=None
        )
        self.assertEqual(resolve_therapist(user).pk, therapist_a.pk)

        Therapist.objects.filter(pk=therapist_a.pk).update(user_id=None)
        Therapist.objects.filter(pk=therapist_b.pk).update(
            user_id=user.pk
        )

        result = resolve_therapist(user)
        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, therapist_b.pk)
        self.assertNotEqual(result.pk, therapist_a.pk)

        therapist_a.refresh_from_db()
        self.assertIsNone(therapist_a.user_id)

    def test_therapist_transferred_between_users(self):
        user_a = self.make_ot_user("fresh-transfer-a")
        user_b = self.make_ot_user("fresh-transfer-b")
        therapist = Therapist.objects.create(
            code="FRESH-04", user_id=user_a.pk
        )

        self.assertEqual(resolve_therapist(user_a).pk, therapist.pk)
        self.assertIsNone(resolve_therapist(user_b))

        Therapist.objects.filter(pk=therapist.pk).update(
            user_id=user_b.pk
        )

        self.assertIsNone(resolve_therapist(user_a))
        result = resolve_therapist(user_b)
        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, therapist.pk)
        self.assertEqual(result.user_id, user_b.pk)

    def test_stale_positive_reverse_cache_still_resolves_none(self):
        user = self.make_ot_user("fresh-stale-positive")
        therapist = Therapist.objects.create(
            code="FRESH-05", user_id=user.pk
        )

        fresh_user = self.user_model.objects.get(pk=user.pk)
        cached = fresh_user.therapist_profile
        self.assertEqual(cached.pk, therapist.pk)
        self.assertEqual(resolve_therapist(fresh_user).pk, therapist.pk)

        Therapist.objects.filter(pk=therapist.pk).update(user_id=None)

        self.assertEqual(fresh_user.therapist_profile.pk, therapist.pk)
        self.assertIsNone(resolve_therapist(fresh_user))

    def test_stale_negative_reverse_cache_still_resolves_therapist(self):
        user = self.make_ot_user("fresh-stale-negative")

        with self.assertRaises(Therapist.DoesNotExist):
            user.therapist_profile
        self.assertIsNone(resolve_therapist(user))

        therapist = Therapist.objects.create(
            code="FRESH-06", user_id=user.pk
        )
        self.assertTrue(
            Therapist.objects.filter(
                pk=therapist.pk, user_id=user.pk
            ).exists()
        )

        with self.assertRaises(Therapist.DoesNotExist):
            user.therapist_profile

        result = resolve_therapist(user)
        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, therapist.pk)
        self.assertEqual(result.user_id, user.pk)

    def test_revoked_ot_membership_returns_none_despite_link(self):
        user = self.make_ot_user("fresh-revoke")
        therapist = Therapist.objects.create(
            code="FRESH-07", user_id=user.pk
        )
        self.assertEqual(resolve_therapist(user).pk, therapist.pk)

        user.groups.remove(self.ot_group)

        self.assertTrue(
            Therapist.objects.filter(
                pk=therapist.pk, user_id=user.pk
            ).exists()
        )
        self.assertIsNone(resolve_therapist(user))

    def test_restored_ot_membership_resolves_original_therapist(self):
        user = self.make_ot_user("fresh-restore")
        therapist = Therapist.objects.create(
            code="FRESH-08", user_id=user.pk
        )
        self.assertEqual(resolve_therapist(user).pk, therapist.pk)

        user.groups.remove(self.ot_group)
        self.assertIsNone(resolve_therapist(user))

        user.groups.add(self.ot_group)
        result = resolve_therapist(user)
        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, therapist.pk)
        self.assertEqual(result.user_id, user.pk)


class TherapistPerformanceAndEdgeCaseTests(TestCase):
    """Query limits and unsaved-user handling for resolve_therapist."""

    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()

        cls.owner_group = Group.objects.create(name=Role.OWNER.value)
        cls.receptionist_group = Group.objects.create(
            name=Role.RECEPTIONIST.value
        )
        cls.ot_group = Group.objects.create(name=Role.OT.value)
        cls.unknown_group = Group.objects.create(name="Auditors")
        cls.user_model = user_model

        def make_user(username, groups=(), **kwargs):
            user = user_model.objects.create_user(
                username=username, password=None, **kwargs
            )
            if groups:
                user.groups.add(*groups)
            return user

        cls.inactive_ot = make_user(
            "perf-inactive-ot",
            groups=[cls.ot_group],
            is_active=False,
        )
        cls.inactive_ot_therapist = Therapist.objects.create(
            code="PERF-INA", user=cls.inactive_ot
        )

        cls.superuser_ot = user_model.objects.create_superuser(
            username="perf-superuser-ot", password=None
        )
        cls.superuser_ot.groups.add(cls.ot_group)
        cls.superuser_ot_therapist = Therapist.objects.create(
            code="PERF-SUP", user=cls.superuser_ot
        )

        cls.owner = make_user(
            "perf-owner", groups=[cls.owner_group]
        )
        cls.owner_therapist = Therapist.objects.create(
            code="PERF-OWN", user=cls.owner
        )

        cls.receptionist = make_user(
            "perf-receptionist", groups=[cls.receptionist_group]
        )
        cls.receptionist_therapist = Therapist.objects.create(
            code="PERF-REC", user=cls.receptionist
        )

        cls.no_role = make_user("perf-no-role")
        cls.unknown_only = make_user(
            "perf-unknown-only", groups=[cls.unknown_group]
        )
        cls.dual_owner_ot = make_user(
            "perf-dual-owner-ot",
            groups=[cls.owner_group, cls.ot_group],
        )

        cls.ot_plain = make_user("perf-ot-plain", groups=[cls.ot_group])
        cls.ot_plain_therapist = Therapist.objects.create(
            code="PERF-OTP", user=cls.ot_plain
        )

        cls.ot_extra_group = make_user(
            "perf-ot-extra",
            groups=[cls.ot_group, cls.unknown_group],
        )
        cls.ot_extra_group_therapist = Therapist.objects.create(
            code="PERF-OTE", user=cls.ot_extra_group
        )

        cls.ot_staff = make_user(
            "perf-ot-staff", groups=[cls.ot_group], is_staff=True
        )
        cls.ot_staff_therapist = Therapist.objects.create(
            code="PERF-OTS", user=cls.ot_staff
        )

        cls.ot_unlinked = make_user("perf-ot-unlinked", groups=[cls.ot_group])

        cls.saved_ot = make_user("perf-saved-ot", groups=[cls.ot_group])
        cls.saved_ot_therapist = Therapist.objects.create(
            code="PERF-SAVED", user=cls.saved_ot
        )

    def test_missing_and_anonymous_users_require_zero_queries(self):
        with self.assertNumQueries(0):
            self.assertIsNone(resolve_therapist(None))
        with self.assertNumQueries(0):
            self.assertIsNone(resolve_therapist(AnonymousUser()))

    def test_ineligible_accounts_require_zero_queries(self):
        for user in (self.inactive_ot, self.superuser_ot):
            with self.subTest(username=user.username):
                self.assertTrue(
                    Therapist.objects.filter(
                        user_id=user.pk
                    ).exists()
                )
                with self.assertNumQueries(0):
                    self.assertIsNone(resolve_therapist(user))

    def test_non_ot_and_ambiguous_roles_require_at_most_one_query(self):
        cases = {
            "perf-owner": None,
            "perf-receptionist": None,
            "perf-no-role": None,
            "perf-unknown-only": None,
            "perf-dual-owner-ot": None,
        }
        for username, expected in cases.items():
            with self.subTest(username=username):
                user = self.user_model.objects.get(username=username)
                with CaptureQueriesContext(connection) as queries:
                    result = resolve_therapist(user)
                self.assertLessEqual(len(queries), 1)
                self.assertIsNone(result)

    def test_eligible_ot_with_therapist_requires_at_most_two_queries(self):
        cases = {
            "perf-ot-plain": self.ot_plain_therapist,
            "perf-ot-extra": self.ot_extra_group_therapist,
            "perf-ot-staff": self.ot_staff_therapist,
        }
        for username, expected in cases.items():
            with self.subTest(username=username):
                user = self.user_model.objects.get(username=username)
                with CaptureQueriesContext(connection) as queries:
                    result = resolve_therapist(user)
                self.assertLessEqual(len(queries), 2)
                self.assertIsInstance(result, Therapist)
                self.assertEqual(result.pk, expected.pk)
                self.assertEqual(result.user_id, user.pk)

    def test_eligible_ot_without_therapist_requires_at_most_two_queries(self):
        user = self.user_model.objects.get(username="perf-ot-unlinked")
        self.assertIn(self.ot_group, user.groups.all())
        self.assertFalse(
            Therapist.objects.filter(user_id=user.pk).exists()
        )
        count_before = Therapist.objects.count()

        with CaptureQueriesContext(connection) as queries:
            result = resolve_therapist(user)

        self.assertLessEqual(len(queries), 2)
        self.assertIsNone(result)
        self.assertEqual(Therapist.objects.count(), count_before)

    def test_unsaved_user_without_primary_key_returns_none(self):
        user = self.user_model(username="unsaved-no-pk")

        self.assertIsNone(user.pk)
        self.assertTrue(user._state.adding)
        with self.assertNumQueries(0):
            self.assertIsNone(resolve_therapist(user))

    def test_unsaved_user_with_nonexisting_pk_returns_none(self):
        max_pk = (
            self.user_model.objects.order_by("-pk")
            .values_list("pk", flat=True)
            .first()
            or 0
        )
        missing_pk = max_pk + 1000
        self.assertFalse(
            self.user_model.objects.filter(pk=missing_pk).exists()
        )

        user = self.user_model(
            pk=missing_pk, username="unsaved-missing-pk"
        )

        self.assertIsNotNone(user.pk)
        self.assertTrue(user._state.adding)
        with self.assertNumQueries(0):
            self.assertIsNone(resolve_therapist(user))
        self.assertFalse(
            self.user_model.objects.filter(pk=missing_pk).exists()
        )

    def test_unsaved_user_with_existing_ot_pk_returns_none(self):
        saved = self.user_model.objects.get(username="perf-saved-ot")
        expected = resolve_therapist(saved)
        self.assertIsInstance(expected, Therapist)
        self.assertEqual(expected.pk, self.saved_ot_therapist.pk)

        unsaved = self.user_model(
            pk=saved.pk, username="unsaved-copy-of-saved"
        )

        self.assertIsNot(unsaved, saved)
        self.assertEqual(unsaved.pk, saved.pk)
        self.assertTrue(saved._state.adding is False)
        self.assertTrue(unsaved._state.adding)

        with self.assertNumQueries(0):
            self.assertIsNone(resolve_therapist(unsaved))

        result = resolve_therapist(saved)
        self.assertIsInstance(result, Therapist)
        self.assertEqual(result.pk, self.saved_ot_therapist.pk)
        self.assertEqual(
            Therapist.objects.get(pk=self.saved_ot_therapist.pk).user_id,
            saved.pk,
        )
