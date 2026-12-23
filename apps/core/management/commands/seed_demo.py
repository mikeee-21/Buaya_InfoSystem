"""Idempotent demo seeder for Barangay Buaya Information System (portfolio-ready sample data)."""
from datetime import date, time, timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.accounts.models import User
from apps.accounts.permissions import sync_default_permissions_and_roles
from apps.announcements.models import Announcement, AnnouncementComment, AnnouncementType
from apps.audit.models import AuditLog
from apps.audit.services import log_activity
from apps.blotter.models import BlotterCase, IncidentReport, IncidentType, SeverityLevel
from apps.core.models import BarangayProfile
from apps.documents.models import CertificateType, DocumentRequest
from apps.events.models import CalendarEvent
from apps.feedback.models import Review
from apps.officials.models import Official, Position
from apps.residents.models import Household, Resident, Zone


class Command(BaseCommand):
    help = "Populate a fresh Barangay Buaya database with realistic, idempotent demo data."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Seeding Barangay Buaya Information System..."))

        # 1. Barangay Profile
        BarangayProfile.get_solo()

        # 2. Roles & Permissions
        roles = sync_default_permissions_and_roles()

        # 3. Demo Admin Accounts
        demo_users = [
            ("superadmin", "SuperAdmin123!", "System", "Administrator", "superadmin@barangaybuaya.local", "09170000001", roles["super-admin"], True),
            ("secretary", "Secretary123!", "Ivan", "Timcang", "secretary@barangaybuaya.local", "09170000002", roles["barangay-secretary"], False),
            ("clerk", "Clerk123!", "Clarise", "Mendoza", "clerk@barangaybuaya.local", "09170000003", roles["barangay-clerk"], False),
            ("skchair", "SkChair123!", "Miguel", "Villanueva", "skchair@barangaybuaya.local", "09170000004", roles["sk-chairperson"], False),
        ]
        user_map = {}
        for uname, pwd, fname, lname, email, contact, role, is_super in demo_users:
            user, created = User.objects.get_or_create(
                username=uname,
                defaults={
                    "first_name": fname,
                    "last_name": lname,
                    "email": email,
                    "contact_number": contact,
                    "role": role,
                    "is_staff": True,
                    "is_superuser": is_super,
                },
            )
            if created:
                user.set_password(pwd)
                user.save()
            user_map[uname] = user

        sec_user = user_map["secretary"]

        # 4. Zones / Puroks
        zone_names = [
            ("Purok 1 - Mangga", "Near Barangay Hall & Main Highway"),
            ("Purok 2 - Niyog", "Coastal & Mactan Channel Area"),
            ("Purok 3 - Kawayan", "Inner Residential Block"),
            ("Purok 4 - Mahogany", "North Commercial Corridor"),
            ("Purok 5 - Santol", "East Subdivision Zone"),
        ]
        zones = []
        for zname, zdesc in zone_names:
            z, _ = Zone.objects.get_or_create(name=zname, defaults={"description": zdesc, "created_by": sec_user})
            zones.append(z)

        # 5. Residents across age groups, zones & classifications
        resident_specs = [
            ("Felix", "Daitol", "Casio", "Male", date(1972, 4, 14), "Married", True, False, "", False, 0, False),
            ("Ivan", "B.", "Timcang", "Male", date(1988, 9, 22), "Single", True, False, "", False, 0, False),
            ("Elena", "R.", "Bautista", "Female", date(1978, 11, 5), "Married", True, False, "", False, 1, False),
            ("Ramon", "S.", "Ocampo", "Male", date(1974, 2, 18), "Married", True, False, "", False, 2, False),
            ("Lourdes", "M.", "Salazar", "Female", date(1981, 6, 30), "Married", True, False, "", True, 3, False),
            ("Miguel", "T.", "Villanueva", "Male", date(2002, 7, 12), "Single", True, False, "", False, 4, False),
            ("Trisha", "L.", "Navarro", "Female", date(2003, 3, 25), "Single", True, False, "", False, 1, False),
            ("Roberto", "A.", "Dela Cruz", "Male", date(1956, 1, 9), "Widowed", True, True, "Orthopedic", False, 2, False),
            ("Natividad", "G.", "Reyes", "Female", date(1952, 8, 19), "Widowed", True, False, "", False, 0, False),
            ("Carlo", "P.", "Fernandez", "Male", date(1994, 5, 11), "Single", True, False, "", False, 3, False),
            ("Janine", "C.", "Soriano", "Female", date(1996, 12, 3), "Married", True, False, "", False, 4, False),
            ("Mark", "D.", "Aquino", "Male", date(2009, 4, 17), "Single", False, False, "", False, 2, False),
            ("Sofia", "V.", "Alvarez", "Female", date(2016, 10, 2), "Single", False, False, "", False, 1, False),
            ("Liam", "J.", "Castillo", "Male", date(2019, 3, 14), "Single", False, False, "", False, 3, False),
            ("Marites", "E.", "Flores", "Female", date(1985, 7, 28), "Separated", True, False, "", True, 4, False),
            ("Danilo", "K.", "Pascual", "Male", date(1962, 12, 20), "Married", True, True, "Visual", False, 0, False),
            ("Archived", "Old", "Resident", "Male", date(1979, 5, 5), "Single", False, False, "", False, 0, True),
        ]
        residents = []
        for idx, (fn, mn, ln, sex, dob, civil, voter, pwd, pwd_t, solo, z_idx, archived) in enumerate(resident_specs):
            res, _ = Resident.objects.get_or_create(
                first_name=fn,
                last_name=ln,
                date_of_birth=dob,
                defaults={
                    "middle_name": mn,
                    "sex": sex,
                    "place_of_birth": "Lapu-Lapu City, Cebu",
                    "civil_status": civil,
                    "is_voter": voter,
                    "precinct_number": f"01{idx:02d}A" if voter else "",
                    "is_pwd": pwd,
                    "pwd_type": pwd_t,
                    "is_solo_parent": solo,
                    "zone": zones[z_idx],
                    "street": "M.L. Quezon National Hwy",
                    "house_number": f"{100 + idx}",
                    "contact_number": f"091712345{idx:02d}",
                    "father_name": f"Sr. {ln}",
                    "mother_name": f"Mrs. {ln}",
                    "guardian_name": f"Guardian of {fn}",
                    "status": Resident.Status.INACTIVE if archived else Resident.Status.ACTIVE,
                    "is_archived": archived,
                    "created_by": sec_user,
                },
            )
            residents.append(res)

        # 5b. Households (link sample families & income brackets)
        hh_specs = [
            ("HH-2026-001", zones[0], "100 M.L. Quezon Hwy, Purok 1", residents[0], Household.IncomeBracket.MIDDLE, [residents[0], residents[1], residents[8]]),
            ("HH-2026-002", zones[1], "102 Coastal Rd, Purok 2", residents[2], Household.IncomeBracket.LOWER_MIDDLE, [residents[2], residents[6], residents[12]]),
            ("HH-2026-003", zones[2], "103 Inner Block, Purok 3", residents[3], Household.IncomeBracket.LOWER_MIDDLE, [residents[3], residents[7], residents[11]]),
            ("HH-2026-004", zones[4], "114 East Subd, Purok 5", residents[14], Household.IncomeBracket.INDIGENT, [residents[14], residents[10]]),
        ]
        for hh_num, hh_zone, hh_addr, hh_head, hh_inc, members in hh_specs:
            hh, _ = Household.objects.get_or_create(
                household_number=hh_num,
                defaults={
                    "zone": hh_zone,
                    "address": hh_addr,
                    "household_head": hh_head,
                    "income_bracket": hh_inc,
                    "created_by": sec_user,
                },
            )
            Resident.objects.filter(pk__in=[m.pk for m in members], household__isnull=True).update(household=hh)

        # 5c. Sample Resident Portal Account (linked to Janine Soriano)
        janine = residents[10]
        res_user, res_created = User.objects.get_or_create(
            username="resident",
            defaults={
                "first_name": janine.first_name,
                "middle_name": janine.middle_name,
                "last_name": janine.last_name,
                "email": "janine.soriano@barangaybuaya.local",
                "contact_number": "09175551003",
                "is_staff": False,
                "is_superuser": False,
                "resident_profile": janine,
            },
        )
        if res_created:
            res_user.set_password("Resident123!")
            res_user.save()
        elif res_user.resident_profile_id is None:
            res_user.resident_profile = janine
            res_user.save(update_fields=["resident_profile"])

        # 6. Positions & Active Officials
        pos_specs = [
            ("Punong Barangay", Position.Category.BARANGAY, 1, 1, "Chief Executive of the Barangay"),
            ("Barangay Kagawad", Position.Category.BARANGAY, 7, 2, "Member of the Sangguniang Barangay"),
            ("Barangay Secretary", Position.Category.BARANGAY, 1, 3, "Custodian of Barangay Records"),
            ("Barangay Treasurer", Position.Category.BARANGAY, 1, 4, "Custodian of Barangay Funds"),
            ("SK Chairperson", Position.Category.SK, 1, 5, "Head of Sangguniang Kabataan"),
            ("SK Kagawad", Position.Category.SK, 7, 6, "Member of Sangguniang Kabataan"),
        ]
        pos_map = {}
        for pname, pcat, pslots, prank, pdesc in pos_specs:
            p, _ = Position.objects.get_or_create(
                name=pname,
                defaults={
                    "category": pcat,
                    "max_slots": pslots,
                    "rank_order": prank,
                    "description": pdesc,
                    "created_by": sec_user,
                },
            )
            pos_map[pname] = p

        official_specs = [
            (residents[0], pos_map["Punong Barangay"], "Executive & Peace and Order"),
            (residents[1], pos_map["Barangay Secretary"], "Records & Secretariat"),
            (residents[2], pos_map["Barangay Kagawad"], "Committee on Health & Sanitation"),
            (residents[3], pos_map["Barangay Kagawad"], "Committee on Infrastructure"),
            (residents[4], pos_map["Barangay Treasurer"], "Finance & Appropriations"),
            (residents[5], pos_map["SK Chairperson"], "Youth & Sports Development"),
            (residents[6], pos_map["SK Kagawad"], "Education & Digital Literacy"),
        ]
        for res, pos, committee in official_specs:
            if not Official.objects.filter(resident=res, is_active=True).exists():
                Official.objects.create(
                    resident=res,
                    position=pos,
                    committee=committee,
                    start_term=date(2025, 1, 1),
                    end_term=date(2028, 12, 31),
                    created_by=sec_user,
                )

        # 7. Certificate Types & Sample Document Requests
        cert_specs = [
            ("Certificate of Residency", CertificateType.TemplateKind.RESIDENCY, 30, "Valid Government ID\nTracking Code"),
            ("Barangay Clearance", CertificateType.TemplateKind.CLEARANCE, 50, "Valid Government ID\nCedula / Community Tax Certificate\nTracking Code"),
            ("Certificate of Indigency", CertificateType.TemplateKind.INDIGENCY, 0, "Valid ID or Purok Endorsement\nTracking Code"),
            ("Business Permit", CertificateType.TemplateKind.BUSINESS, 250, "DTI / SEC Registration\nValid Government ID\nTracking Code"),
        ]
        cert_map = {}
        for cname, ckind, cfee, creq in cert_specs:
            ct, _ = CertificateType.objects.get_or_create(
                name=cname,
                defaults={
                    "template_kind": ckind,
                    "fee": cfee,
                    "requirements": creq,
                    "default_validity_days": 180,
                    "created_by": sec_user,
                },
            )
            cert_map[cname] = ct

        if not DocumentRequest.objects.exists():
            today = date.today()
            DocumentRequest.objects.create(
                certificate_type=cert_map["Barangay Clearance"],
                resident=residents[9],
                first_name=residents[9].first_name,
                last_name=residents[9].last_name,
                date_of_birth=residents[9].date_of_birth,
                civil_status="Single",
                years_resident=12,
                contact_number="09175551001",
                email="carlo.fernandez@example.com",
                purpose="Local employment application at MEPZ",
                status=DocumentRequest.Status.PENDING,
            )
            DocumentRequest.objects.create(
                certificate_type=cert_map["Certificate of Indigency"],
                resident=residents[14],
                first_name=residents[14].first_name,
                last_name=residents[14].last_name,
                date_of_birth=residents[14].date_of_birth,
                civil_status="Separated",
                years_resident=8,
                contact_number="09175551002",
                purpose="Educational scholarship requirement for child",
                status=DocumentRequest.Status.PENDING,
            )
            DocumentRequest.objects.create(
                certificate_type=cert_map["Certificate of Residency"],
                resident=residents[10],
                first_name=residents[10].first_name,
                last_name=residents[10].last_name,
                date_of_birth=residents[10].date_of_birth,
                civil_status="Married",
                years_resident=10,
                contact_number="09175551003",
                purpose="Bank account opening & postal ID",
                status=DocumentRequest.Status.APPROVED,
                claim_status=DocumentRequest.ClaimStatus.NOT_CLAIMED,
                processed_by=sec_user,
                approved_at=timezone.now(),
                date_issued=today,
                date_expiration=today + timedelta(days=180),
                admin_message="Approved! Ready for pickup at Window 1 (Mon-Fri, 8AM-5PM).",
            )
            DocumentRequest.objects.create(
                certificate_type=cert_map["Business Permit"],
                resident=residents[7],
                first_name=residents[7].first_name,
                last_name=residents[7].last_name,
                date_of_birth=residents[7].date_of_birth,
                contact_number="09175551004",
                business_name="Dela Cruz Sari-Sari Store",
                purpose="Annual Barangay Business Clearance renewal",
                status=DocumentRequest.Status.APPROVED,
                claim_status=DocumentRequest.ClaimStatus.CLAIMED,
                processed_by=sec_user,
                approved_at=timezone.now() - timedelta(days=2),
                date_issued=today - timedelta(days=2),
                date_expiration=today + timedelta(days=363),
                claimed_at=timezone.now() - timedelta(days=1),
                or_number="OR-2026-00101",
                amount_paid=250,
                admin_message="Claimed with official receipt.",
            )
            DocumentRequest.objects.create(
                certificate_type=cert_map["Barangay Clearance"],
                first_name="Walkin",
                last_name="Applicant",
                contact_number="09175551005",
                purpose="Incomplete details test",
                status=DocumentRequest.Status.REJECTED,
                processed_by=sec_user,
                admin_message="Please visit the Barangay Hall with proof of residency in Barangay Buaya.",
            )

        # Backfill OR # on already-seeded claimed demo requests if empty
        DocumentRequest.objects.filter(
            claim_status=DocumentRequest.ClaimStatus.CLAIMED, or_number=""
        ).update(or_number="OR-2026-00101", amount_paid=250)

        # Link Janine's demo document request to her resident portal account
        DocumentRequest.objects.filter(resident=janine, submitted_by__isnull=True).update(submitted_by=res_user)

        # 7b. Sample Katarungang Pambarangay Blotter Cases
        if not BlotterCase.objects.exists():
            today = date.today()
            # Open case linked to Carlo Fernandez (who has a pending Barangay Clearance request!)
            BlotterCase.objects.create(
                incident_type=BlotterCase.IncidentType.NOISE,
                complainant_name=residents[2].full_name,
                complainant_resident=residents[2],
                respondent_name=residents[9].full_name,
                respondent_resident=residents[9],
                incident_date=today - timedelta(days=4),
                incident_location="Purok 4 - Mahogany, Barangay Buaya",
                narrative="Late-night karaoke disturbance reported past 11:00 PM curfew ordinance.",
                status=BlotterCase.Status.MEDIATION,
                hearing_date=today + timedelta(days=3),
                recorded_by=sec_user,
            )
            BlotterCase.objects.create(
                incident_type=BlotterCase.IncidentType.PROPERTY,
                complainant_name=residents[3].full_name,
                complainant_resident=residents[3],
                respondent_name="Neighboring Lot Owner",
                incident_date=today - timedelta(days=20),
                incident_location="Purok 3 - Kawayan, Barangay Buaya",
                narrative="Fence boundary alignment dispute amicably resolved through Lupon mediation.",
                status=BlotterCase.Status.SETTLED,
                resolution_notes="Both parties signed Amicable Settlement Agreement before Punong Barangay.",
                recorded_by=sec_user,
            )

        # 7c. Incident Reporting Categories, Severities & Sample Reports
        incident_type_specs = [
            ("Noise / Public Nuisance", "Late-night karaoke, loud gatherings, or public disturbances.", 1),
            ("Neighborhood Dispute", "Altercations, verbal conflicts, or boundary disagreements.", 2),
            ("Road / Streetlight Hazard", "Damaged roads, open manholes, fallen branches, or dark alleys.", 3),
            ("Waste / Drainage Issue", "Improper garbage dumping or clogged drainage canals.", 4),
            ("Theft / Lost Property", "Reported stolen items, suspicious activity, or lost valuables.", 5),
            ("Stray Animals / Safety", "Aggressive stray dogs or animal safety hazards.", 6),
        ]
        inc_type_map = {}
        for name, desc, order in incident_type_specs:
            obj, _ = IncidentType.objects.get_or_create(
                name=name, defaults={"description": desc, "sort_order": order}
            )
            inc_type_map[name] = obj

        severity_specs = [
            ("Informational", "FYI or general observation requiring no urgent dispatch.", SeverityLevel.Color.SLATE, 1, False),
            ("Minor", "Low-urgency issue handled during regular barangay rounds.", SeverityLevel.Color.EMERALD, 2, False),
            ("Moderate", "Requires timely inspection or mediation.", SeverityLevel.Color.AMBER, 3, False),
            ("Major", "Significant safety or disturbance concern.", SeverityLevel.Color.ORANGE, 4, True),
            ("Critical", "Urgent threat or hazard needing immediate attention.", SeverityLevel.Color.ROSE, 5, True),
        ]
        sev_map = {}
        for name, desc, color, order, is_crit in severity_specs:
            obj, _ = SeverityLevel.objects.get_or_create(
                name=name,
                defaults={
                    "description": desc,
                    "color": color,
                    "sort_order": order,
                    "is_critical": is_crit,
                },
            )
            sev_map[name] = obj

        if not IncidentReport.objects.exists():
            today = date.today()
            IncidentReport.objects.create(
                submitted_by=res_user,
                reporter_resident=janine,
                reporter_name=janine.full_name,
                reporter_contact="09175551003",
                reporter_email="janine@barangaybuaya.local",
                relation_to_incident="Concerned Resident",
                incident_type=inc_type_map["Road / Streetlight Hazard"],
                severity=sev_map["Major"],
                zone=zones[4],
                incident_date=today - timedelta(days=1),
                incident_time=time(19, 30),
                incident_location="Corner Santol St., near Basketball Court",
                narrative="Two consecutive streetlights have been out for three nights, making the pedestrian corner very dark for commuters and students.",
                status=IncidentReport.Status.PENDING,
            )
            IncidentReport.objects.create(
                reporter_name="Pedro Villanueva",
                reporter_contact="09175552001",
                relation_to_incident="Witness",
                incident_type=inc_type_map["Waste / Drainage Issue"],
                severity=sev_map["Moderate"],
                zone=zones[1],
                incident_date=today - timedelta(days=3),
                incident_time=time(8, 15),
                incident_location="Main Drainage Canal, Purok 2 - Niyog",
                narrative="Plastic debris clogged the main drainage grating after last night's rain causing ankle-deep water buildup.",
                status=IncidentReport.Status.VERIFIED,
                admin_remarks="Verified by Barangay Tanod team. Scheduled for clearing with the maintenance crew tomorrow at 8:00 AM.",
                reviewed_by=sec_user,
            )
            IncidentReport.objects.create(
                reporter_name="Liza Mercado",
                reporter_contact="09175552002",
                relation_to_incident="Concerned Resident",
                incident_type=inc_type_map["Noise / Public Nuisance"],
                severity=sev_map["Minor"],
                zone=zones[0],
                incident_date=today - timedelta(days=6),
                incident_time=time(22, 45),
                incident_location="Purok 1 - Mangga Interior",
                narrative="Loud outdoor audio system still operating past the quiet hours ordinance.",
                status=IncidentReport.Status.RESOLVED,
                admin_remarks="Patrol tanods visited the location and reminded the household of the curfew ordinance. Noise ceased promptly at 11:00 PM.",
                reviewed_by=sec_user,
                resolved_at=timezone.now() - timedelta(days=5),
            )

        # 8. Announcement Types & Sample Announcements
        ann_types = ["Public Advisory", "Health & Medical", "SK & Youth Program", "Community Assembly"]
        atype_map = {}
        for at in ann_types:
            obj, _ = AnnouncementType.objects.get_or_create(name=at)
            atype_map[at] = obj

        if not Announcement.objects.exists():
            a1 = Announcement.objects.create(
                title="Free Anti-Dengue Fogging & Clean-Up Drive",
                description=(
                    "Join our barangay-wide clean-up drive this Saturday starting at 6:30 AM across Puroks 1 to 5. "
                    "Please clear stagnant water containers around your homes to keep Barangay Buaya dengue-free."
                ),
                announcement_type=atype_map["Health & Medical"],
                author=sec_user,
            )
            AnnouncementComment.objects.create(
                announcement=a1, guest_alias="Emerald Dolphin", body="Thank you Barangay Buaya! Our purok will participate."
            )
            AnnouncementComment.objects.create(
                announcement=a1, author=sec_user, body="Garbage collection trucks will follow at 9:00 AM."
            )
            Announcement.objects.create(
                title="Online Document Request Portal Now Live",
                description=(
                    "Residents can now submit requests for Barangay Clearance, Residency, Indigency, and Business Permits online "
                    "and track approval status using their unique tracking code."
                ),
                announcement_type=atype_map["Public Advisory"],
                author=user_map["superadmin"],
            )
            Announcement.objects.create(
                title="SK Basketball & Volleyball League Registration",
                description="Registration for Barangay Buaya youth ages 15-24 is open until next Friday at the SK Office.",
                announcement_type=atype_map["SK & Youth Program"],
                author=user_map["skchair"],
            )

        # 9. Upcoming Calendar Events
        if not CalendarEvent.objects.exists():
            today = date.today()
            CalendarEvent.objects.create(
                title="Barangay General Assembly",
                description="Semi-annual community report and open forum at Barangay Buaya Covered Court.",
                event_date=today + timedelta(days=5),
                start_time=time(9, 0),
                end_time=time(12, 0),
                color="#146e55",
                created_by=sec_user,
            )
            CalendarEvent.objects.create(
                title="Senior Citizens Medical Check-Up",
                description="Free blood pressure monitoring and vitamins distribution at the Health Center.",
                event_date=today + timedelta(days=10),
                start_time=time(8, 0),
                end_time=time(11, 30),
                color="#d97706",
                created_by=sec_user,
            )
            CalendarEvent.objects.create(
                title="SK Digital Literacy Workshop",
                description="Hands-on productivity and online safety seminar for Buaya youth.",
                event_date=today + timedelta(days=14),
                start_time=time(13, 30),
                end_time=time(16, 30),
                color="#7c3aed",
                created_by=user_map["skchair"],
            )

        # 10. Sample Resident Feedback
        if not Review.objects.exists():
            Review.objects.create(
                guest_name="Maria Santos",
                rating=5,
                description="Getting my Barangay Clearance was so much faster with the tracking code system!",
                status=Review.Status.PENDING,
            )
            Review.objects.create(
                guest_name="Rico Villanueva",
                rating=4,
                description="Accommodating staff at the Barangay Hall. Hope we can add more shaded benches outside.",
                status=Review.Status.READ,
                reviewed_by=sec_user,
                reviewed_at=timezone.now(),
            )

        log_activity(
            actor=user_map["superadmin"],
            action_type=AuditLog.ActionType.CREATE,
            target_table="system",
            description="Executed seed_demo command to initialize Barangay Buaya sample dataset.",
        )

        self.stdout.write(self.style.SUCCESS("Barangay Buaya demo dataset seeded successfully!"))
        self.stdout.write("Demo Accounts:")
        self.stdout.write("  Super Admin : superadmin / SuperAdmin123!")
        self.stdout.write("  Secretary   : secretary  / Secretary123!")
        self.stdout.write("  Clerk       : clerk      / Clerk123!")
        self.stdout.write("  SK Chair    : skchair    / SkChair123!")
        self.stdout.write("  Resident    : resident   / Resident123! (Janine Soriano)")
