"""Phase 1 tests: Authentication, Lockout, RBAC Enforcement, Super Admin Console & Safe Uploads."""
from io import BytesIO
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from apps.accounts.models import LoginSession, Role, User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.audit.models import AuditLog
from apps.core.models import BarangayProfile
from apps.core.uploads import validate_safe_image


def make_test_png(name="test.png"):
    buf = BytesIO()
    Image.new("RGB", (20, 20), color=(27, 138, 107)).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


class Phase1AuthAndRBACTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.superadmin = User.objects.create_user(
            username="superadmin",
            password="SuperPassword123!",
            first_name="Super",
            last_name="Admin",
            email="superadmin@buaya.local",
            role=self.roles["super-admin"],
            is_staff=True,
            is_superuser=True,
        )
        self.clerk = User.objects.create_user(
            username="clerk1",
            password="ClerkPassword123!",
            first_name="Ana",
            last_name="Reyes",
            email="ana@buaya.local",
            role=self.roles["barangay-clerk"],
            is_staff=True,
        )

    def test_unauthenticated_users_redirected_from_protected_portals(self):
        protected_urls = [
            reverse("accounts:admin_dashboard"),
            reverse("accounts:superadmin_dashboard"),
            reverse("accounts:admin_list"),
            reverse("accounts:role_list"),
            reverse("core:superadmin_barangay_profile_edit"),
            reverse("audit:admin_list"),
            reverse("audit:superadmin_list"),
        ]
        for url in protected_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f"{url} must redirect unauthenticated users")
            self.assertIn(reverse("accounts:login"), resp.url)

    def test_staff_cannot_access_superadmin_or_unpermitted_audit(self):
        self.client.force_login(self.clerk)
        # Clerk has no audit.view permission and is not super admin
        self.assertEqual(self.client.get(reverse("accounts:superadmin_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:admin_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("audit:admin_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:admin_dashboard")).status_code, 200)

    def test_login_logout_creates_and_closes_session_and_audit(self):
        resp = self.client.post(
            reverse("accounts:login"),
            {"username": "superadmin", "password": "SuperPassword123!"},
        )
        self.assertRedirects(resp, reverse("accounts:post_login_redirect"), fetch_redirect_response=False)
        session = LoginSession.objects.get(user=self.superadmin)
        self.assertTrue(session.is_active)
        self.assertIsNone(session.logout_time)
        self.assertTrue(AuditLog.objects.filter(action_type="LOGIN", actor=self.superadmin).exists())

        # GET logout must be rejected (CSRF / POST-only protection)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 403)

        # POST logout closes session cleanly
        out = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(out, reverse("core:home"))
        session.refresh_from_db()
        self.assertFalse(session.is_active)
        self.assertIsNotNone(session.logout_time)
        self.assertTrue(AuditLog.objects.filter(action_type="LOGOUT", actor=self.superadmin).exists())

    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_LOCKOUT_MINUTES=10)
    def test_account_locks_after_max_failed_attempts_and_can_be_unlocked(self):
        for _ in range(3):
            resp = self.client.post(
                reverse("accounts:login"),
                {"username": "clerk1", "password": "WrongPassword!"},
            )
            self.assertEqual(resp.status_code, 401)
        self.clerk.refresh_from_db()
        self.assertTrue(self.clerk.is_locked_out)

        # Even valid password fails while locked
        locked_resp = self.client.post(
            reverse("accounts:login"),
            {"username": "clerk1", "password": "ClerkPassword123!"},
        )
        self.assertEqual(locked_resp.status_code, 429)

        # Super admin unlocks account
        self.client.force_login(self.superadmin)
        self.client.post(reverse("accounts:admin_unlock", args=[self.clerk.pk]))
        self.clerk.refresh_from_db()
        self.assertFalse(self.clerk.is_locked_out)

    def test_superadmin_can_create_multiple_admins_sharing_same_role(self):
        self.client.force_login(self.superadmin)
        resp = self.client.post(
            reverse("accounts:admin_create"),
            {
                "username": "clerk2",
                "first_name": "Marco",
                "last_name": "Santos",
                "email": "marco@buaya.local",
                "contact_number": "09171234567",
                "role": self.roles["barangay-clerk"].pk,
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
            },
        )
        self.assertRedirects(resp, reverse("accounts:admin_list"))
        self.assertTrue(User.objects.filter(username="clerk2", role=self.roles["barangay-clerk"]).exists())

    def test_safe_image_validator_blocks_php_and_accepts_png(self):
        from django.core.exceptions import ValidationError

        fake_php = SimpleUploadedFile("shell.php", b"<?php echo 'hack'; ?>", content_type="application/x-php")
        with self.assertRaises(ValidationError):
            validate_safe_image(fake_php)

        valid_png = make_test_png("avatar.png")
        validate_safe_image(valid_png)  # Should not raise

    def test_superadmin_can_update_barangay_profile(self):
        self.client.force_login(self.superadmin)
        profile = BarangayProfile.get_solo()
        resp = self.client.post(
            reverse("core:superadmin_barangay_profile_edit"),
            {
                "name": "Barangay Buaya Updated",
                "barangay": "Buaya",
                "municipality": "Lapu-Lapu City",
                "province": "Cebu",
                "zip_code": "6015",
                "email": "info@buaya.gov.ph",
                "cellphone": "09170001111",
                "telephone": "(032) 340-1234",
                "available_start_day": "Monday",
                "available_end_day": "Friday",
                "available_start_time": "08:00",
                "available_end_time": "17:00",
                "mission": "Updated mission statement.",
                "vision": "Updated vision statement.",
                "logo": make_test_png("logo.png"),
            },
        )
        self.assertRedirects(resp, reverse("core:superadmin_barangay_profile_edit"))
        profile.refresh_from_db()
        self.assertEqual(profile.name, "Barangay Buaya Updated")
        self.assertTrue(AuditLog.objects.filter(target_table="barangay_profile", action_type="UPDATE").exists())

    def test_optional_resident_registration_portal_and_strict_staff_isolation(self):
        from datetime import date
        from apps.documents.models import CertificateType, DocumentRequest
        from apps.residents.models import Resident, Zone

        zone = Zone.objects.create(name="Purok 5 - Santol")
        res = Resident.objects.create(
            first_name="Janine",
            last_name="Soriano",
            sex="Female",
            date_of_birth=date(1996, 12, 3),
            place_of_birth="Lapu-Lapu City",
            zone=zone,
            is_voter=True,
        )
        cert = CertificateType.objects.create(name="Certificate of Residency", fee=30)

        # 1. Resident self-registers and auto-links to Resident record
        resp = self.client.post(
            reverse("accounts:resident_register"),
            {
                "first_name": "Janine",
                "middle_name": "",
                "last_name": "Soriano",
                "suffix": "",
                "date_of_birth": "1996-12-03",
                "contact_number": "09175559999",
                "email": "janine@example.com",
                "username": "janine_res",
                "password": "ResidentPassword123!",
                "confirm_password": "ResidentPassword123!",
            },
        )
        self.assertRedirects(resp, reverse("accounts:resident_portal"))
        res_user = User.objects.get(username="janine_res")
        self.assertFalse(res_user.is_staff)
        self.assertTrue(res_user.is_resident_account)
        self.assertEqual(res_user.resident_profile_id, res.pk)

        # 2. SECURITY: Resident MUST receive 403 on ALL staff/admin/superadmin portals!
        forbidden_urls = [
            reverse("accounts:admin_dashboard"),
            reverse("accounts:superadmin_dashboard"),
            reverse("accounts:admin_list"),
            reverse("residents:list"),
            reverse("documents:admin_hub"),
            reverse("blotter:list"),
            reverse("reports:overview"),
            reverse("audit:admin_list"),
        ]
        for url in forbidden_urls:
            self.assertEqual(self.client.get(url).status_code, 403, f"Resident should be blocked from {url}")

        # 3. Document request form auto-fills resident's details and links submitted_by
        req_get = self.client.get(reverse("documents:public_request"))
        self.assertContains(req_get, "Janine")
        self.client.post(
            reverse("documents:public_request"),
            {
                "certificate_type": cert.pk,
                "first_name": "Janine",
                "last_name": "Soriano",
                "date_of_birth": "1996-12-03",
                "contact_number": "09175559999",
                "email": "janine@example.com",
                "purpose": "Bank requirement",
            },
        )
        doc_req = DocumentRequest.objects.get(submitted_by=res_user)
        portal_resp = self.client.get(reverse("accounts:resident_portal"))
        self.assertContains(portal_resp, doc_req.tracking_code)
        self.assertContains(portal_resp, "Verified Barangay Buaya Resident")
