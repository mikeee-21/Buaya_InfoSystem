"""Phase 7 end-to-end QA tests: idempotent demo seeder and full route smoke verification."""
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.documents.models import DocumentRequest
from apps.residents.models import Resident


class Phase7SeedAndSmokeTests(TestCase):
    def test_seed_demo_is_idempotent_and_all_key_pages_render(self):
        call_command("seed_demo")
        first_res_count = Resident.objects.count()
        first_req_count = DocumentRequest.objects.count()

        # Running seed_demo a second time must not duplicate records
        call_command("seed_demo")
        self.assertEqual(Resident.objects.count(), first_res_count)
        self.assertEqual(DocumentRequest.objects.count(), first_req_count)

        # Public pages smoke test
        public_urls = [
            reverse("core:home"),
            reverse("core:barangay_profile_public"),
            reverse("officials:public_directory"),
            reverse("documents:public_request"),
            reverse("documents:public_track"),
            reverse("announcements:public_list"),
            reverse("events:public_calendar"),
            reverse("events:feed"),
            reverse("feedback:public_form"),
            reverse("accounts:login"),
        ]
        for url in public_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Public route {url} failed")

        # Super Admin full portal smoke test
        superadmin = User.objects.get(username="superadmin")
        self.client.force_login(superadmin)
        admin_urls = [
            reverse("accounts:admin_dashboard"),
            reverse("accounts:superadmin_dashboard"),
            reverse("accounts:admin_list"),
            reverse("accounts:role_list"),
            reverse("accounts:profile"),
            reverse("core:admin_barangay_profile"),
            reverse("core:superadmin_barangay_profile_edit"),
            reverse("residents:list"),
            reverse("residents:household_list"),
            reverse("residents:archived_list"),
            reverse("residents:zone_management"),
            reverse("residents:zone_print"),
            reverse("officials:list"),
            reverse("officials:endterm_list"),
            reverse("officials:position_list"),
            reverse("blotter:list"),
            reverse("blotter:create"),
            reverse("documents:admin_hub"),
            reverse("documents:pending_list"),
            reverse("documents:approved_list"),
            reverse("documents:claimed_tracker"),
            reverse("announcements:admin_list"),
            reverse("events:admin_calendar"),
            reverse("feedback:admin_inbox"),
            reverse("reports:overview"),
            reverse("reports:collections"),
            reverse("reports:print_report"),
            reverse("reports:analytics_json"),
            reverse("audit:admin_list"),
            reverse("audit:superadmin_list"),
        ]
        for url in admin_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Admin route {url} failed")
