"""Phase 5 tests: Announcements XSS protection, per-user likes, timezone-safe calendar & feedback ratings."""
from datetime import date, time
import json
from django.test import TestCase
from django.urls import reverse
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.announcements.models import Announcement, AnnouncementComment, AnnouncementLike, AnnouncementType
from apps.events.models import CalendarEvent
from apps.feedback.models import Review


class Phase5CommunityModulesTests(TestCase):
    def setUp(self):
        self.roles = sync_default_permissions_and_roles()
        self.staff = User.objects.create_user(
            username="staff1",
            password="Password123!",
            first_name="Staff",
            last_name="One",
            email="staff1@buaya.local",
            role=self.roles["barangay-secretary"],
            is_staff=True,
        )
        self.other_staff = User.objects.create_user(
            username="staff2",
            password="Password123!",
            first_name="Staff",
            last_name="Two",
            email="staff2@buaya.local",
            role=self.roles["barangay-clerk"],
            is_staff=True,
        )
        self.ann_type = AnnouncementType.objects.create(name="Public Advisory")
        self.ann = Announcement.objects.create(
            title="Barangay Assembly",
            description="All residents are invited.",
            announcement_type=self.ann_type,
            author=self.staff,
        )

    def test_anonymous_comment_is_xss_escaped_and_visible_to_admin(self):
        xss_payload = "<script>alert('xss')</script>"
        self.client.post(
            reverse("announcements:comment", args=[self.ann.pk]),
            {"guest_alias": "<b>Attacker</b>", "body": xss_payload},
        )
        self.assertEqual(AnnouncementComment.objects.count(), 1)

        # Public page escapes HTML/script tags
        pub_resp = self.client.get(reverse("announcements:public_list"))
        self.assertNotContains(pub_resp, "<script>alert('xss')</script>")
        self.assertContains(pub_resp, "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;")

        # Admin page ALSO sees anonymous resident comments (fixes legacy INNER JOIN bug!)
        self.client.force_login(self.staff)
        admin_resp = self.client.get(reverse("announcements:admin_list"))
        self.assertContains(admin_resp, "&lt;b&gt;Attacker&lt;/b&gt;")

    def test_unlike_only_removes_own_like_not_others(self):
        AnnouncementLike.objects.create(announcement=self.ann, user=self.other_staff)
        self.client.force_login(self.staff)
        self.client.post(reverse("announcements:toggle_like", args=[self.ann.pk]))  # Like
        self.assertEqual(AnnouncementLike.objects.filter(announcement=self.ann).count(), 2)
        self.client.post(reverse("announcements:toggle_like", args=[self.ann.pk]))  # Unlike
        self.assertEqual(AnnouncementLike.objects.filter(announcement=self.ann).count(), 1)

    def test_calendar_reschedule_preserves_local_time_and_requires_auth(self):
        ev = CalendarEvent.objects.create(
            title="Medical Mission",
            event_date=date(2026, 6, 15),
            start_time=time(9, 0),
            end_time=time(12, 0),
            created_by=self.staff,
        )
        # Unauthenticated reschedule must be blocked
        unauth = self.client.post(
            reverse("events:admin_reschedule", args=[ev.pk]),
            data=json.dumps({"event_date": "2026-06-20"}),
            content_type="application/json",
        )
        self.assertEqual(unauth.status_code, 302)

        # Authenticated reschedule preserves exact local time (no +8h drift)
        self.client.force_login(self.staff)
        ok = self.client.post(
            reverse("events:admin_reschedule", args=[ev.pk]),
            data=json.dumps({"event_date": "2026-06-20", "start_time": "09:00", "end_time": "12:00"}),
            content_type="application/json",
        )
        self.assertEqual(ok.status_code, 200)
        ev.refresh_from_db()
        self.assertEqual(ev.event_date, date(2026, 6, 20))
        self.assertEqual(ev.start_time, time(9, 0))

    def test_feedback_validates_rating_range_and_displays_rating_in_admin_inbox(self):
        bad = self.client.post(
            reverse("feedback:public_form"),
            {"guest_name": "Test", "rating": 99, "description": "Invalid rating"},
        )
        self.assertEqual(Review.objects.count(), 0)
        self.assertEqual(bad.status_code, 200)

        good = self.client.post(
            reverse("feedback:public_form"),
            {"guest_name": "Elena", "rating": 5, "description": "Very accommodating barangay staff!"},
        )
        self.assertRedirects(good, reverse("feedback:public_form"))
        rev = Review.objects.get()

        self.client.force_login(self.staff)
        inbox = self.client.get(reverse("feedback:admin_inbox"))
        self.assertContains(inbox, "(5/5)")
        self.client.post(reverse("feedback:mark_read", args=[rev.pk]))
        rev.refresh_from_db()
        self.assertEqual(rev.status, Review.Status.READ)
