"""Phase 4 tests: Document Request lifecycle, server-side resident match, email, QR verification & print guards."""
from datetime import date, timedelta
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.documents.models import CertificateType, DocumentRequest
from apps.officials.models import Official, Position
from apps.residents.models import Resident, Zone


class Phase4DocumentsWorkflowTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.clerk = User.objects.create_user(
            username="clerk",
            password="Password123!",
            first_name="Ana",
            last_name="Clerk",
            email="clerk@buaya.local",
            role=self.roles["barangay-clerk"],
            is_staff=True,
        )
        self.zone = Zone.objects.create(name="Purok 3 - Kawayan")
        self.resident = Resident.objects.create(
            first_name="Pedro",
            last_name="Penduko",
            sex="Male",
            date_of_birth=date(1992, 8, 20),
            place_of_birth="Lapu-Lapu City",
            zone=self.zone,
            is_voter=True,
        )
        pos_cap = Position.objects.create(name="Punong Barangay", max_slots=1, rank_order=1)
        Official.objects.create(
            resident=self.resident,
            position=pos_cap,
            start_term=date(2025, 1, 1),
            end_term=date(2028, 12, 31),
        )
        self.cert_clearance = CertificateType.objects.create(
            name="Barangay Clearance",
            template_kind=CertificateType.TemplateKind.CLEARANCE,
            fee=50,
            default_validity_days=180,
        )

    def test_end_to_end_request_approval_email_qr_print_and_claim(self):
        # 1. Public submission (server-side resident match + email sent)
        resp = self.client.post(
            reverse("documents:public_request"),
            {
                "certificate_type": self.cert_clearance.pk,
                "first_name": "pedro",  # case-insensitive match!
                "last_name": "PENDUKO",
                "date_of_birth": "1992-08-20",
                "place_of_birth": "Lapu-Lapu City",
                "civil_status": "Single",
                "years_resident": 15,
                "contact_number": "09189997766",
                "email": "pedro@example.com",
                "purpose": "Local employment requirement",
            },
        )
        doc_req = DocumentRequest.objects.get()
        self.assertRedirects(resp, reverse("documents:public_request_receipt", args=[doc_req.tracking_code]))
        self.assertEqual(doc_req.resident_id, self.resident.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(doc_req.tracking_code, mail.outbox[0].subject)

        # 2. Cannot print pending certificate!
        self.client.force_login(self.clerk)
        self.assertEqual(self.client.get(reverse("documents:print_certificate", args=[doc_req.pk])).status_code, 403)

        # 3. Approve request -> sets processed_by, approved_at, sends email
        today = date.today()
        resp_approve = self.client.post(
            reverse("documents:review", args=[doc_req.pk]),
            {
                "decision": DocumentRequest.Status.APPROVED,
                "date_issued": today.isoformat(),
                "date_expiration": (today + timedelta(days=180)).isoformat(),
                "admin_message": "Ready for pickup at Window 2.",
            },
        )
        self.assertRedirects(resp_approve, reverse("documents:approved_list"))
        doc_req.refresh_from_db()
        self.assertEqual(doc_req.status, DocumentRequest.Status.APPROVED)
        self.assertEqual(doc_req.processed_by_id, self.clerk.pk)
        self.assertIsNotNone(doc_req.approved_at)
        self.assertEqual(len(mail.outbox), 2)

        # 4. Print certificate succeeds and contains dynamic Punong Barangay + QR code
        print_resp = self.client.get(reverse("documents:print_certificate", args=[doc_req.pk]))
        self.assertEqual(print_resp.status_code, 200)
        self.assertContains(print_resp, "HON. PEDRO PENDUKO")
        self.assertContains(print_resp, "data:image/png;base64,")

        # 5. Public QR Verification confirms valid certificate
        self.client.logout()
        verify_resp = self.client.get(reverse("documents:public_verify", args=[doc_req.verification_token]))
        self.assertEqual(verify_resp.status_code, 200)
        self.assertContains(verify_resp, "Authentic")

        # 6. Public Tracking Code lookup works without exposing contact/address
        track_resp = self.client.get(reverse("documents:public_track"), {"code": doc_req.tracking_code})
        self.assertContains(track_resp, "Ready for pickup at Window 2.")
        self.assertNotContains(track_resp, "09189997766")

        # 7. Mark as claimed
        self.client.force_login(self.clerk)
        claim_resp = self.client.post(reverse("documents:mark_claimed", args=[doc_req.pk]))
        self.assertRedirects(claim_resp, reverse("documents:approved_list"))
        doc_req.refresh_from_db()
        self.assertEqual(doc_req.claim_status, DocumentRequest.ClaimStatus.CLAIMED)
        self.assertIsNotNone(doc_req.claimed_at)

    def test_certificate_soft_delete_and_reactivation_preserves_history(self):
        self.client.force_login(self.clerk)
        self.client.post(reverse("documents:cert_delete", args=[self.cert_clearance.pk]))
        self.cert_clearance.refresh_from_db()
        self.assertFalse(self.cert_clearance.is_active)

        # Re-adding same name reactivates it
        self.client.post(reverse("documents:admin_hub"), {"name": "Barangay Clearance"})
        self.cert_clearance.refresh_from_db()
        self.assertTrue(self.cert_clearance.is_active)
