"""Phase 2 tests: Zones, Resident CRUD, Guardian persistence, Filters, Archiving & CSV Export."""
from datetime import date
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.residents.models import Resident, Zone


class Phase2ResidentsAndZonesTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.secretary = User.objects.create_user(
            username="sec",
            password="Password123!",
            first_name="Maria",
            last_name="Clara",
            email="sec@buaya.local",
            role=self.roles["barangay-secretary"],
            is_staff=True,
        )
        self.sk = User.objects.create_user(
            username="sk1",
            password="Password123!",
            first_name="Jose",
            last_name="Rizal",
            email="sk@buaya.local",
            role=self.roles["sk-chairperson"],  # only has residents.view, NOT residents.manage or zones.manage
            is_staff=True,
        )
        self.zone1 = Zone.objects.create(name="Purok 1 - Mangga", created_by=self.secretary)
        self.zone2 = Zone.objects.create(name="Purok 2 - Niyog", created_by=self.secretary)

    def test_rbac_blocks_sk_from_creating_resident_or_managing_zones(self):
        self.client.force_login(self.sk)
        self.assertEqual(self.client.get(reverse("residents:list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("residents:create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("residents:zone_management")).status_code, 403)

    def test_register_resident_preserves_guardian_and_allows_namesakes_different_dob(self):
        self.client.force_login(self.secretary)
        payload = {
            "first_name": "Juan",
            "middle_name": "P.",
            "last_name": "Dela Cruz",
            "sex": "Male",
            "date_of_birth": "1960-05-10",
            "place_of_birth": "Lapu-Lapu City",
            "civil_status": "Married",
            "religion": "Roman Catholic",
            "nationality": "Filipino",
            "is_voter": True,
            "precinct_number": "0123A",
            "is_pwd": False,
            "is_solo_parent": False,
            "zone": self.zone1.pk,
            "street": "M.L. Quezon",
            "house_number": "12B",
            "contact_number": "09171234567",
            "email": "",
            "father_name": "Pedro Dela Cruz",
            "mother_name": "Elena Dela Cruz",
            "guardian_name": "Rosa Dela Cruz",
            "guardian_contact": "09179998888",
            "status": "active",
        }
        resp = self.client.post(reverse("residents:create"), payload)
        self.assertRedirects(resp, reverse("residents:list"))
        r1 = Resident.objects.get(first_name="Juan", last_name="Dela Cruz")
        self.assertEqual(r1.guardian_name, "Rosa Dela Cruz")
        self.assertTrue(r1.is_senior)
        self.assertIsNone(r1.email)

        # Register son with same name & empty email but different DOB (previously broken in PHP!)
        payload["date_of_birth"] = "1995-03-15"
        resp2 = self.client.post(reverse("residents:create"), payload)
        self.assertRedirects(resp2, reverse("residents:list"))
        self.assertEqual(Resident.objects.filter(first_name="Juan", last_name="Dela Cruz").count(), 2)

    def test_archive_excludes_from_active_filters_and_zone_delete_is_protected(self):
        self.client.force_login(self.secretary)
        r = Resident.objects.create(
            first_name="Liza",
            last_name="Santos",
            sex="Female",
            date_of_birth=date(1955, 1, 1),
            place_of_birth="Cebu",
            zone=self.zone1,
            is_voter=True,
        )
        # Zone cannot be deleted while residents are assigned (PROTECT prevents cascade wipe!)
        self.client.post(reverse("residents:zone_delete", args=[self.zone1.pk]))
        self.assertTrue(Zone.objects.filter(pk=self.zone1.pk).exists())

        # Empty zone CAN be deleted
        self.client.post(reverse("residents:zone_delete", args=[self.zone2.pk]))
        self.assertFalse(Zone.objects.filter(pk=self.zone2.pk).exists())

        # Archive resident -> must NOT appear in filtered active list
        self.client.post(reverse("residents:archive", args=[r.pk]))
        r.refresh_from_db()
        self.assertTrue(r.is_archived)
        resp = self.client.get(reverse("residents:list"), {"q": "Liza"})
        self.assertEqual(len(resp.context["residents"]), 0)
        self.assertContains(resp, "No residents found matching your criteria.")

        # Appears in archived list and can be restored
        arch_resp = self.client.get(reverse("residents:archived_list"), {"q": "Liza"})
        self.assertContains(arch_resp, "Liza Santos")
        self.client.post(reverse("residents:restore", args=[r.pk]))
        r.refresh_from_db()
        self.assertFalse(r.is_archived)

    def test_csv_export_returns_filtered_residents(self):
        self.client.force_login(self.secretary)
        Resident.objects.create(
            first_name="Senior",
            last_name="Citizen",
            sex="Male",
            date_of_birth=date(1950, 2, 2),
            place_of_birth="Cebu",
            zone=self.zone1,
        )
        Resident.objects.create(
            first_name="Young",
            last_name="Resident",
            sex="Female",
            date_of_birth=date(2002, 2, 2),
            place_of_birth="Cebu",
            zone=self.zone1,
        )
        resp = self.client.get(reverse("residents:export_csv"), {"senior": "YES"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp["Content-Type"])
        body = resp.content.decode("utf-8")
        self.assertIn("Senior Citizen", body)
        self.assertNotIn("Young Resident", body)
