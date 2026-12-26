from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from .models import Client, ClientGuardian, Guardian, Therapist


class TherapistModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="therapist_user_one",
            password="test-only-password",
        )

    def test_therapist_can_exist_without_linked_auth_user(self):
        therapist = Therapist.objects.create(code="OT1")

        stored = Therapist.objects.get(pk=therapist.pk)

        self.assertIsNone(stored.user)
        self.assertIsNone(stored.user_id)

    def test_therapist_can_be_linked_to_auth_user(self):
        therapist = Therapist.objects.create(code="OT1", user=self.user)

        stored = Therapist.objects.select_related("user").get(pk=therapist.pk)

        self.assertEqual(stored.user, self.user)
        self.assertEqual(stored.user_id, self.user.pk)
        self.assertEqual(self.user.therapist_profile.pk, stored.pk)

    def test_two_therapists_cannot_share_same_auth_user(self):
        Therapist.objects.create(code="OT1", user=self.user)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Therapist.objects.create(code="OT2", user=self.user)

        self.assertEqual(Therapist.objects.filter(user=self.user).count(), 1)
        self.assertFalse(Therapist.objects.filter(code="OT2").exists())

    def test_deleting_auth_user_keeps_therapist_unlinked(self):
        therapist = Therapist.objects.create(code="OT1", user=self.user)

        self.user.delete()

        stored = Therapist.objects.get(pk=therapist.pk)
        self.assertIsNone(stored.user)
        self.assertIsNone(stored.user_id)


class ClientModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.therapist = Therapist.objects.create(code="OT1")

    def test_client_can_be_created_without_assigned_therapist(self):
        client = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
        )

        stored = Client.objects.get(pk=client.pk)

        self.assertIsNone(stored.assigned_therapist)
        self.assertIsNone(stored.assigned_therapist_id)
        self.assertEqual(stored.dob, date(2018, 5, 14))
        self.assertEqual(stored.status, Client.Status.ACTIVE)

    def test_client_can_be_assigned_to_therapist(self):
        client = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
            assigned_therapist=self.therapist,
        )

        stored = Client.objects.select_related("assigned_therapist").get(pk=client.pk)

        self.assertEqual(stored.assigned_therapist, self.therapist)
        self.assertEqual(stored.assigned_therapist_id, self.therapist.pk)
        self.assertEqual(
            list(self.therapist.clients.values_list("code", flat=True)),
            ["C01"],
        )

    def test_therapist_referenced_by_client_cannot_be_deleted(self):
        client = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
            assigned_therapist=self.therapist,
        )

        with self.assertRaises(ProtectedError):
            self.therapist.delete()

        self.assertTrue(Therapist.objects.filter(pk=self.therapist.pk).exists())
        self.assertEqual(
            Client.objects.get(pk=client.pk).assigned_therapist_id,
            self.therapist.pk,
        )

    def test_invalid_client_status_is_rejected_by_full_clean(self):
        client = Client(
            code="C01",
            name="Client One",
            dob=date(2018, 5, 14),
            status="archived",
        )

        with self.assertRaises(ValidationError) as raised:
            client.full_clean()

        self.assertIn("status", raised.exception.message_dict)
        self.assertFalse(Client.objects.filter(code="C01").exists())


class ClientGuardianModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_one = Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2017, 2, 2),
        )
        cls.client_two = Client.objects.create(
            code="C02",
            name="Client Two",
            dob=date(2018, 3, 3),
        )
        cls.guardian_one = Guardian.objects.create(
            code="G01",
            name="Guardian One",
            email="guardian.one@example.invalid",
        )
        cls.guardian_two = Guardian.objects.create(
            code="G02",
            name="Guardian Two",
            email="guardian.two@example.invalid",
        )
        cls.guardian_three = Guardian.objects.create(
            code="G03",
            name="Guardian Three",
            email="guardian.three@example.invalid",
        )

    def test_one_guardian_can_be_associated_with_multiple_clients(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=self.client_two,
            guardian=self.guardian_one,
            is_primary=True,
        )

        self.assertEqual(self.guardian_one.clients.count(), 2)
        self.assertCountEqual(
            self.guardian_one.clients.values_list("code", flat=True),
            ["C01", "C02"],
        )
        self.assertEqual(self.guardian_one.client_links.count(), 2)

    def test_one_client_can_have_multiple_guardians(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_two,
            is_primary=False,
        )

        self.assertEqual(self.client_one.guardians.count(), 2)
        self.assertCountEqual(
            self.client_one.guardians.values_list("code", flat=True),
            ["G01", "G02"],
        )
        self.assertEqual(self.client_one.guardian_links.count(), 2)

    def test_duplicate_client_guardian_pair_is_rejected_by_database(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=False,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ClientGuardian.objects.create(
                    client=self.client_one,
                    guardian=self.guardian_one,
                    is_primary=False,
                )

        self.assertEqual(
            ClientGuardian.objects.filter(
                client=self.client_one,
                guardian=self.guardian_one,
            ).count(),
            1,
        )

    def test_client_cannot_have_two_primary_guardians(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ClientGuardian.objects.create(
                    client=self.client_one,
                    guardian=self.guardian_two,
                    is_primary=True,
                )

        self.assertEqual(
            ClientGuardian.objects.filter(
                client=self.client_one,
                is_primary=True,
            ).count(),
            1,
        )
        self.assertFalse(
            ClientGuardian.objects.filter(
                client=self.client_one,
                guardian=self.guardian_two,
            ).exists()
        )

    def test_client_can_have_one_primary_and_multiple_secondary_guardians(self):
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_two,
            is_primary=False,
        )
        ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_three,
            is_primary=False,
        )

        links = ClientGuardian.objects.filter(client=self.client_one)

        self.assertEqual(links.count(), 3)
        self.assertEqual(links.filter(is_primary=True).count(), 1)
        self.assertEqual(links.filter(is_primary=False).count(), 2)
        self.assertEqual(
            list(
                links.filter(is_primary=True).values_list(
                    "guardian__code", flat=True
                )
            ),
            ["G01"],
        )
        self.assertCountEqual(
            links.filter(is_primary=False).values_list(
                "guardian__code", flat=True
            ),
            ["G02", "G03"],
        )

    def test_same_guardian_can_be_primary_for_different_clients(self):
        first_link = ClientGuardian.objects.create(
            client=self.client_one,
            guardian=self.guardian_one,
            is_primary=True,
        )
        second_link = ClientGuardian.objects.create(
            client=self.client_two,
            guardian=self.guardian_one,
            is_primary=True,
        )

        primary_links = ClientGuardian.objects.filter(
            guardian=self.guardian_one,
            is_primary=True,
        )

        self.assertEqual(primary_links.count(), 2)
        self.assertCountEqual(
            primary_links.values_list("client__code", flat=True),
            ["C01", "C02"],
        )
        self.assertTrue(
            ClientGuardian.objects.filter(pk=first_link.pk, is_primary=True).exists()
        )
        self.assertTrue(
            ClientGuardian.objects.filter(pk=second_link.pk, is_primary=True).exists()
        )


class ExternalCodeUniquenessTests(TestCase):
    def test_duplicate_client_code_is_rejected(self):
        Client.objects.create(
            code="C01",
            name="Client One",
            dob=date(2018, 1, 1),
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Client.objects.create(
                    code="C01",
                    name="Client Two",
                    dob=date(2018, 2, 2),
                )

        self.assertEqual(Client.objects.filter(code="C01").count(), 1)
        self.assertEqual(Client.objects.get(code="C01").name, "Client One")

    def test_duplicate_guardian_code_is_rejected(self):
        Guardian.objects.create(
            code="G01",
            name="Guardian One",
            email="guardian.one@example.invalid",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Guardian.objects.create(
                    code="G01",
                    name="Guardian Two",
                    email="guardian.two@example.invalid",
                )

        self.assertEqual(Guardian.objects.filter(code="G01").count(), 1)
        self.assertEqual(Guardian.objects.get(code="G01").name, "Guardian One")

    def test_duplicate_therapist_code_is_rejected(self):
        Therapist.objects.create(code="OT1")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Therapist.objects.create(code="OT1")

        self.assertEqual(Therapist.objects.filter(code="OT1").count(), 1)
