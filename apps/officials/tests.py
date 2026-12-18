"""Phase 3 tests: Officials business rules (voter-only, dynamic slots, end-term freeing slots, signatories)."""
from datetime import date
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.officials.models import Official, Position
from apps.officials.services import get_active_signatories
from apps.residents.models import Resident, Zone


class Phase3OfficialsTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.secretary_user = User.objects.create_user(
            username="sec",
            password="Password123!",
            first_name="Sec",
            last_name="Admin",
            email="sec@buaya.local",
            role=self.roles["barangay-secretary"],
            is_staff=True,
        )
        self.zone = Zone.objects.create(name="Purok 1")
        self.voter1 = Resident.objects.create(
            first_name="Felix",
            last_name="Casio",
            sex="Male",
            date_of_birth=date(1975, 5, 1),
            place_of_birth="Cebu",
            zone=self.zone,
            is_voter=True,
        )
        self.voter2 = Resident.objects.create(
            first_name="Elena",
            last_name="Cruz",
            sex="Female",
            date_of_birth=date(1980, 6, 1),
            place_of_birth="Cebu",
            zone=self.zone,
            is_voter=True,
        )
        self.non_voter = Resident.objects.create(
            first_name="Young",
            last_name="Kid",
            sex="Male",
            date_of_birth=date(2012, 1, 1),
            place_of_birth="Cebu",
            zone=self.zone,
            is_voter=False,
        )
        self.pos_captain = Position.objects.create(
            name="Punong Barangay", category=Position.Category.BARANGAY, max_slots=1, rank_order=1
        )
        self.pos_sec = Position.objects.create(
            name="Barangay Secretary", category=Position.Category.BARANGAY, max_slots=1, rank_order=2
        )

    def test_non_voter_cannot_be_appointed_official(self):
        off = Official(
            resident=self.non_voter,
            position=self.pos_captain,
            start_term=date(2025, 1, 1),
            end_term=date(2028, 12, 31),
        )
        with self.assertRaises(ValidationError) as ctx:
            off.full_clean()
        self.assertIn("resident", ctx.exception.message_dict)

    def test_slot_limit_enforced_and_freed_after_end_term(self):
        self.client.force_login(self.secretary_user)
        # Appoint voter1 as Punong Barangay
        o1 = Official.objects.create(
            resident=self.voter1,
            position=self.pos_captain,
            start_term=date(2025, 1, 1),
            end_term=date(2028, 12, 31),
        )
        # voter2 cannot take the same single-slot position while o1 is active
        o2 = Official(
            resident=self.voter2,
            position=self.pos_captain,
            start_term=date(2025, 1, 1),
            end_term=date(2028, 12, 31),
        )
        with self.assertRaises(ValidationError) as ctx:
            o2.full_clean()
        self.assertIn("position", ctx.exception.message_dict)

        # End term for o1 via view -> frees the slot!
        resp = self.client.post(reverse("officials:end_term", args=[o1.pk]))
        self.assertRedirects(resp, reverse("officials:list"))
        o1.refresh_from_db()
        self.assertFalse(o1.is_active)

        # Now voter2 CAN be appointed to Punong Barangay (fixes legacy bug!)
        o2.full_clean()
        o2.save()
        sigs = get_active_signatories()
        self.assertEqual(sigs["captain"].pk, o2.pk)

    def test_resident_cannot_hold_two_active_positions(self):
        Official.objects.create(
            resident=self.voter1,
            position=self.pos_captain,
            start_term=date(2025, 1, 1),
            end_term=date(2028, 12, 31),
        )
        dup = Official(
            resident=self.voter1,
            position=self.pos_sec,
            start_term=date(2025, 1, 1),
            end_term=date(2028, 12, 31),
        )
        with self.assertRaises(ValidationError) as ctx:
            dup.full_clean()
        self.assertIn("resident", ctx.exception.message_dict)
