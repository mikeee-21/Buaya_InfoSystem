"""Phase 6 tests: Real DB-backed Analytics Charts, Archived exclusion & Report RBAC."""
from datetime import date
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.documents.models import CertificateType, DocumentRequest
from apps.reports.services import (
    get_age_group_stats,
    get_requests_by_certificate_stats,
    get_sex_breakdown_stats,
    get_zone_population_stats,
)
from apps.residents.models import Resident, Zone


class Phase6ReportsAndAnalyticsTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.captain = User.objects.create_user(
            username="cap",
            password="Password123!",
            first_name="Cap",
            last_name="Admin",
            email="cap@buaya.local",
            role=self.roles["barangay-captain"],
            is_staff=True,
        )
        self.clerk = User.objects.create_user(
            username="clerk_noreport",
            password="Password123!",
            first_name="Clerk",
            last_name="NoRep",
            email="clerk@buaya.local",
            role=self.roles["barangay-clerk"],  # does NOT have reports.view
            is_staff=True,
        )
        self.zone = Zone.objects.create(name="Purok 1")
        Resident.objects.create(
            first_name="Kid",
            last_name="One",
            sex="Male",
            date_of_birth=date(2018, 1, 1),
            place_of_birth="Cebu",
            zone=self.zone,
        )
        Resident.objects.create(
            first_name="Senior",
            last_name="Two",
            sex="Female",
            date_of_birth=date(1955, 1, 1),
            place_of_birth="Cebu",
            zone=self.zone,
        )
        # Archived resident must NOT be counted in analytics charts
        Resident.objects.create(
            first_name="Archived",
            last_name="Ghost",
            sex="Male",
            date_of_birth=date(1980, 1, 1),
            place_of_birth="Cebu",
            zone=self.zone,
            is_archived=True,
        )
        ct = CertificateType.objects.create(name="Certificate of Residency")
        DocumentRequest.objects.create(
            certificate_type=ct,
            first_name="Senior",
            last_name="Two",
            contact_number="09171234567",
            purpose="ID Application",
        )

    def test_analytics_exclude_archived_residents_and_query_real_requests(self):
        zones = get_zone_population_stats()
        self.assertEqual(zones[0]["count"], 2)

        sex = {row["label"]: row["count"] for row in get_sex_breakdown_stats()}
        self.assertEqual(sex, {"Female": 1, "Male": 1})

        ages = {row["label"]: row["count"] for row in get_age_group_stats()}
        self.assertEqual(ages["Children (<13)"], 1)
        self.assertEqual(ages["Senior (60+)"], 1)

        reqs = get_requests_by_certificate_stats()
        self.assertEqual(reqs[0]["label"], "Certificate of Residency")
        self.assertEqual(reqs[0]["count"], 1)

    def test_reports_rbac_enforced(self):
        self.client.force_login(self.clerk)
        self.assertEqual(self.client.get(reverse("reports:overview")).status_code, 403)
        self.assertEqual(self.client.get(reverse("reports:analytics_json")).status_code, 403)

        self.client.force_login(self.captain)
        self.assertEqual(self.client.get(reverse("reports:overview")).status_code, 200)
        api = self.client.get(reverse("reports:analytics_json"))
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.json()["zones"][0]["count"], 2)
