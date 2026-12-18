"""Canonical permission registry and default role bootstrapper."""
from apps.accounts.models import PermissionCode, Role

DEFAULT_PERMISSIONS = [
    # (code, name, group, description)
    ("residents.view", "View Residents", "Resident Management", "Browse, search, and view resident profiles."),
    ("residents.manage", "Manage Residents", "Resident Management", "Add, edit, toggle status, archive, and restore residents."),
    ("zones.manage", "Manage Zones / Puroks", "Resident Management", "Add/edit barangay zones and print zone rosters."),
    ("officials.manage", "Manage Officials & Positions", "Governance", "Manage positions, appoint/edit officials, and end-term history."),
    ("documents.manage", "Manage Document Requests & Certificates", "Document Services", "Manage certificate types, approve/reject requests, print, and mark claimed."),
    ("blotter.manage", "Manage Blotter & Incident Cases", "Peace & Order", "Record, mediate, update, and resolve Katarungang Pambarangay blotter cases."),
    ("announcements.manage", "Manage Announcements", "Community Engagement", "Create, edit, delete announcements and moderate comments."),
    ("events.manage", "Manage Calendar Events", "Community Engagement", "Create, reschedule, edit, and delete barangay calendar events."),
    ("feedback.manage", "Manage Resident Feedback", "Community Engagement", "Review and mark resident feedback/ratings as read."),
    ("reports.view", "View & Export Reports", "Analytics & Audit", "View demographic analytics, printable reports, and CSV exports."),
    ("audit.view", "View Activity Logs", "Analytics & Audit", "Inspect system-wide audit logs."),
]

DEFAULT_ROLES = [
    {
        "slug": "super-admin",
        "name": "Super Admin",
        "description": "Full system governance including admin accounts, roles, permissions, and barangay profile.",
        "is_superadmin": True,
        "permissions": [p[0] for p in DEFAULT_PERMISSIONS],
    },
    {
        "slug": "barangay-secretary",
        "name": "Barangay Secretary",
        "description": "Manages residents, zones, officials, certificates, announcements, calendar, feedback, and reports.",
        "is_superadmin": False,
        "permissions": [p[0] for p in DEFAULT_PERMISSIONS],
    },
    {
        "slug": "barangay-captain",
        "name": "Barangay Captain",
        "description": "Oversees officials, document approvals, feedback, analytics reports, and audit logs.",
        "is_superadmin": False,
        "permissions": [
            "residents.view",
            "officials.manage",
            "documents.manage",
            "blotter.manage",
            "feedback.manage",
            "reports.view",
            "audit.view",
        ],
    },
    {
        "slug": "barangay-clerk",
        "name": "Barangay Clerk",
        "description": "Frontline staff handling resident records, document requests, announcements, and events.",
        "is_superadmin": False,
        "permissions": [
            "residents.view",
            "residents.manage",
            "documents.manage",
            "announcements.manage",
            "events.manage",
        ],
    },
    {
        "slug": "sk-chairperson",
        "name": "SK Chairperson",
        "description": "Manages youth announcements, community calendar events, and demographic viewing.",
        "is_superadmin": False,
        "permissions": [
            "residents.view",
            "announcements.manage",
            "events.manage",
            "reports.view",
        ],
    },
]


def sync_default_permissions_and_roles() -> dict[str, Role]:
    """Idempotently create default permissions and roles."""
    perm_map: dict[str, PermissionCode] = {}
    for code, name, group, desc in DEFAULT_PERMISSIONS:
        perm, _ = PermissionCode.objects.update_or_create(
            code=code,
            defaults={"name": name, "group": group, "description": desc},
        )
        perm_map[code] = perm

    role_map: dict[str, Role] = {}
    for spec in DEFAULT_ROLES:
        role, created = Role.objects.get_or_create(
            slug=spec["slug"],
            defaults={
                "name": spec["name"],
                "description": spec["description"],
                "is_superadmin": spec["is_superadmin"],
            },
        )
        if created:
            role.permissions.set([perm_map[c] for c in spec["permissions"] if c in perm_map])
        else:
            # Ensure newly introduced default permissions (e.g. blotter.manage) are added idempotently
            for c in spec["permissions"]:
                if c in perm_map:
                    role.permissions.add(perm_map[c])
        role_map[spec["slug"]] = role
    return role_map
