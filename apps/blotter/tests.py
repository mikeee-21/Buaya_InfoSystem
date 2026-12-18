"""Tests for Group B & C upgrades: Blotter clearance screening, Households, ID Card, OR collections & sidebar badges."""
from datetime import date
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.blotter.models import BlotterCase
from apps.documents.models import CertificateType, DocumentRequest
from apps.residents.models import Household, Resident, Zone


class GroupBAndCUpgradesTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.secretary = User.objects.create_user(
            username="sec_upgrade",
            password="Password123!",
            first_name="Ivan",
            last_name="Sec",
            email="sec_up@buaya.local",
            role=self.roles["barangay-secretary"],
            is_staff=True,
        )
        self.zone = Zone.objects.create(name="Purok 1")
        self.resident = Resident.objects.create(
            first_name="Carlo",
            last_name="Fernandez",
            sex="Male",
            date_of_birth=date(1994, 5, 11),
            place_of_birth="Cebu",
            zone=self.zone,
            is_voter=True,
        )
        self.hh = Household.objects.create(
            household_number="HH-TEST-01",
            zone=self.zone,
            address="123 Main St",
            household_head=self.resident,
            income_bracket=Household.IncomeBracket.INDIGENT,
        )
        self.resident.household = self.hh
        self.resident.save()

    def test_open_blotter_triggers_clearance_screening_warning_and_household_shown(self):
        BlotterCase.objects.create(
            complainant_name="Elena",
            respondent_name="Carlo Fernandez",
            respondent_resident=self.resident,
            incident_date=date.today(),
            incident_location="Purok 1",
            narrative="Noise complaint",
            status=BlotterCase.Status.MEDIATION,
        )
        cert = CertificateType.objects.create(name="Barangay Clearance", fee=50)
        doc_req = DocumentRequest.objects.create(
            certificate_type=cert,
            resident=self.resident,
            first_name="Carlo",
            last_name="Fernandez",
            contact_number="09171234567",
            purpose="Employment",
        )
        self.client.force_login(self.secretary)
        resp = self.client.get(reverse("documents:review", args=[doc_req.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Clearance Screening Alert")
        self.assertContains(resp, "HH-TEST-01")

    def test_or_number_recorded_on_claim_and_appears_in_collections_report(self):
        cert = CertificateType.objects.create(name="Business Permit", fee=Decimal("250.00"))
        doc_req = DocumentRequest.objects.create(
            certificate_type=cert,
            first_name="Carlo",
            last_name="Fernandez",
            contact_number="09171234567",
            purpose="Store renewal",
            status=DocumentRequest.Status.APPROVED,
        )
        self.client.force_login(self.secretary)
        self.client.post(
            reverse("documents:mark_claimed", args=[doc_req.pk]),
            {"or_number": "OR-2026-999", "amount_paid": "250.00"},
        )
        doc_req.refresh_from_db()
        self.assertEqual(doc_req.or_number, "OR-2026-999")
        self.assertEqual(doc_req.amount_paid, Decimal("250.00"))

        col_resp = self.client.get(reverse("reports:collections"))
        self.assertEqual(col_resp.status_code, 200)
        self.assertContains(col_resp, "OR-2026-999")
        self.assertContains(col_resp, "250.00")

        csv_resp = self.client.get(reverse("reports:collections_csv"))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("OR-2026-999", csv_resp.content.decode("utf-8"))

    def test_printable_barangay_id_card_and_print_verify_button(self):
        self.client.force_login(self.secretary)
        id_resp = self.client.get(reverse("residents:id_card", args=[self.resident.pk]))
        self.assertEqual(id_resp.status_code, 200)
        self.assertContains(id_resp, "Official Barangay Resident ID")
        self.assertContains(id_resp, "data:image/png;base64,")

        cert = CertificateType.objects.create(name="Certificate of Residency", fee=30)
        doc_req = DocumentRequest.objects.create(
            certificate_type=cert,
            first_name="Carlo",
            last_name="Fernandez",
            contact_number="09171234567",
            purpose="ID",
            status=DocumentRequest.Status.APPROVED,
        )
        print_resp = self.client.get(reverse("documents:print_certificate", args=[doc_req.pk]))
        self.assertContains(print_resp, "Preview Verification Page")

    def test_household_member_management_and_indigency_eligibility_banner(self):
        self.client.force_login(self.secretary)
        new_member = Resident.objects.create(
            first_name="Ana",
            last_name="Fernandez",
            sex="Female",
            date_of_birth=date(1998, 4, 1),
            place_of_birth="Cebu",
            zone=self.zone,
        )
        # Add member & set as head directly from Household Detail actions
        self.client.post(
            reverse("residents:household_add_member", args=[self.hh.pk]),
            {"resident_id": new_member.pk},
        )
        new_member.refresh_from_db()
        self.assertEqual(new_member.household_id, self.hh.pk)

        self.client.post(reverse("residents:household_set_head", args=[self.hh.pk, new_member.pk]))
        self.hh.refresh_from_db()
        self.assertEqual(self.hh.household_head_id, new_member.pk)

        # Indigency request review displays green Indigency Eligibility Verified banner
        indigency_cert = CertificateType.objects.create(
            name="Certificate of Indigency",
            template_kind=CertificateType.TemplateKind.INDIGENCY,
            fee=0,
        )
        req = DocumentRequest.objects.create(
            certificate_type=indigency_cert,
            resident=new_member,
            first_name="Ana",
            last_name="Fernandez",
            contact_number="09171234567",
            purpose="Medical assistance",
        )
        rev_resp = self.client.get(reverse("documents:review", args=[req.pk]))
        self.assertContains(rev_resp, "Indigency Eligibility Verified via Household Registry")
        self.assertContains(rev_resp, "HH-TEST-01")

        # Remove member
        self.client.post(reverse("residents:household_remove_member", args=[self.hh.pk, new_member.pk]))
        new_member.refresh_from_db()
        self.assertIsNone(new_member.household_id)
