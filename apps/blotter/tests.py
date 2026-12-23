"""Tests for Group B & C upgrades: Blotter clearance screening, Households, ID Card, OR collections & sidebar badges."""
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.blotter.models import BlotterCase, IncidentReport, IncidentType, SeverityLevel
from apps.blotter.services import get_open_blotter_cases_for_applicant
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


def _make_test_png() -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=(20, 110, 85)).save(buf, format="PNG")
    return SimpleUploadedFile("evidence.png", buf.getvalue(), content_type="image/png")


class IncidentReportingWorkflowTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.secretary = User.objects.create_user(
            username="sec_inc",
            password="Password123!",
            first_name="Ivan",
            last_name="Sec",
            email="sec_inc@buaya.local",
            role=self.roles["barangay-secretary"],
            is_staff=True,
        )
        self.sk = User.objects.create_user(
            username="sk_inc",
            password="Password123!",
            first_name="Miguel",
            last_name="SK",
            email="sk_inc@buaya.local",
            role=self.roles["sk-chairperson"],
            is_staff=True,
        )
        self.zone = Zone.objects.create(name="Purok 2 - Niyog")
        self.resident = Resident.objects.create(
            first_name="Janine",
            last_name="Soriano",
            sex="Female",
            date_of_birth=date(1996, 12, 3),
            place_of_birth="Cebu",
            zone=self.zone,
            contact_number="09171112222",
            is_voter=True,
        )
        self.res_user = User.objects.create_user(
            username="res_inc",
            password="Password123!",
            first_name="Janine",
            last_name="Soriano",
            email="janine@buaya.local",
            contact_number="09171112222",
            resident_profile=self.resident,
            is_staff=False,
        )
        self.inc_type = IncidentType.objects.create(name="Noise / Public Nuisance", sort_order=1)
        self.sev_major = SeverityLevel.objects.create(
            name="Major", color=SeverityLevel.Color.ORANGE, sort_order=4, is_critical=True
        )

    def test_guest_submit_with_image_and_public_track_hides_private_contact(self):
        mail.outbox.clear()
        resp = self.client.post(
            reverse("blotter:public_report"),
            {
                "reporter_name": "Guest Reporter",
                "reporter_contact": "09179998888",
                "reporter_email": "guest@buaya.local",
                "relation_to_incident": "Witness",
                "incident_type": self.inc_type.pk,
                "severity": self.sev_major.pk,
                "zone": self.zone.pk,
                "incident_date": date.today().isoformat(),
                "incident_time": "10:00",
                "incident_location": "Main Road",
                "narrative": "Loud music past quiet hours.",
                "evidence_image": _make_test_png(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        report = IncidentReport.objects.get()
        self.assertTrue(report.tracking_code.startswith("INC-"))
        self.assertTrue(report.evidence_image.name.startswith("incidents/"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(report.tracking_code, mail.outbox[0].subject)

        # Public tracker exposes status & incident info, NOT reporter phone/email
        track_resp = self.client.get(reverse("blotter:public_track"), {"code": report.tracking_code})
        self.assertEqual(track_resp.status_code, 200)
        self.assertContains(track_resp, report.tracking_code)
        self.assertContains(track_resp, "Pending Review")
        self.assertNotContains(track_resp, "09179998888")
        self.assertNotContains(track_resp, "guest@buaya.local")

    def test_future_incident_date_is_blocked(self):
        tomorrow = date.today() + timedelta(days=1)
        resp = self.client.post(
            reverse("blotter:public_report"),
            {
                "reporter_name": "Future Reporter",
                "reporter_contact": "09170001111",
                "incident_type": self.inc_type.pk,
                "severity": self.sev_major.pk,
                "incident_date": tomorrow.isoformat(),
                "incident_location": "Corner St",
                "narrative": "Should fail validation.",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(IncidentReport.objects.exists())
        self.assertContains(resp, "cannot be in the future")

    def test_resident_portal_lists_submitted_incident_and_rbac_enforced(self):
        self.client.force_login(self.res_user)
        self.client.post(
            reverse("blotter:public_report"),
            {
                "reporter_name": "Janine Soriano",
                "reporter_contact": "09171112222",
                "incident_type": self.inc_type.pk,
                "severity": self.sev_major.pk,
                "incident_date": date.today().isoformat(),
                "incident_location": "Santol St",
                "narrative": "Broken streetlight near court.",
            },
        )
        report = IncidentReport.objects.get()
        self.assertEqual(report.reporter_resident_id, self.resident.pk)

        portal_resp = self.client.get(reverse("accounts:resident_portal"))
        self.assertContains(portal_resp, "My Incident Reports")
        self.assertContains(portal_resp, report.tracking_code)

        # SK Chair lacks blotter.manage -> blocked
        self.client.force_login(self.sk)
        denied = self.client.get(reverse("blotter:incident_list"))
        self.assertEqual(denied.status_code, 403)

    def test_unverified_incident_does_not_flag_clearance_until_converted_to_blotter(self):
        report = IncidentReport.objects.create(
            reporter_name="Elena Bautista",
            reporter_contact="09171110000",
            reporter_email="elena@buaya.local",
            respondent_name="Carlo Fernandez",
            incident_type=self.inc_type,
            severity=self.sev_major,
            zone=self.zone,
            incident_date=date.today(),
            incident_location="Purok 2",
            narrative="Dispute over parking.",
        )
        # Before conversion: clearance screening returns EMPTY
        self.assertEqual(
            get_open_blotter_cases_for_applicant(first_name="Carlo", last_name="Fernandez").count(), 0
        )

        # Secretary converts incident -> creates BlotterCase & flags clearance screening
        self.client.force_login(self.secretary)
        mail.outbox.clear()
        conv_resp = self.client.post(
            reverse("blotter:incident_review", args=[report.pk]),
            {
                "form_action": "convert",
                "blotter_incident_type": BlotterCase.IncidentType.NOISE,
                "complainant_name": "Elena Bautista",
                "respondent_name": "Carlo Fernandez",
                "respondent_alias": "Carling",
                "witnesses": "Neighbor A",
                "actions_taken": "Summons prepared",
            },
        )
        report.refresh_from_db()
        self.assertEqual(report.status, IncidentReport.Status.CONVERTED)
        self.assertIsNotNone(report.blotter_case_id)
        self.assertRedirects(conv_resp, reverse("blotter:detail", args=[report.blotter_case_id]))
        self.assertEqual(report.blotter_case.respondent_alias, "Carling")
        self.assertEqual(report.blotter_case.witnesses, "Neighbor A")
        self.assertEqual(len(mail.outbox), 1)

        # After conversion: clearance screening NOW flags Carlo Fernandez
        self.assertEqual(
            get_open_blotter_cases_for_applicant(first_name="Carlo", last_name="Fernandez").count(), 1
        )

    def test_admin_walkin_filing_and_lookup_archive_toggle(self):
        self.client.force_login(self.secretary)
        resp = self.client.post(
            reverse("blotter:incident_create_admin"),
            {
                "complainant_mode": "walkin",
                "reporter_name": "Walkin Neighbor",
                "reporter_contact": "09172223333",
                "incident_type": self.inc_type.pk,
                "severity": self.sev_major.pk,
                "incident_date": date.today().isoformat(),
                "incident_location": "Market Rd",
                "narrative": "Sidewalk obstruction complaint.",
            },
        )
        report = IncidentReport.objects.get()
        self.assertEqual(report.status, IncidentReport.Status.VERIFIED)
        self.assertTrue(report.is_admin_filed)
        self.assertRedirects(resp, reverse("blotter:incident_review", args=[report.pk]))

        # Archive & restore lookup via POST
        self.client.post(reverse("blotter:incident_type_toggle", args=[self.inc_type.pk]))
        self.inc_type.refresh_from_db()
        self.assertFalse(self.inc_type.is_active)
        self.client.post(reverse("blotter:incident_type_toggle", args=[self.inc_type.pk]))
        self.inc_type.refresh_from_db()
        self.assertTrue(self.inc_type.is_active)

        # Settings page renders cleanly
        settings_resp = self.client.get(reverse("blotter:incident_settings"))
        self.assertEqual(settings_resp.status_code, 200)
        self.assertContains(settings_resp, self.inc_type.name)
