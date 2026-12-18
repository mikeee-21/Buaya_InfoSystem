"""Analytics aggregation services using Django ORM + parameterized raw PostgreSQL SQL where optimal."""
from datetime import date
from decimal import Decimal
from django.db import connection
from django.db.models import Count, Q, Sum
from django.utils import timezone
from apps.documents.models import CertificateType, DocumentRequest
from apps.residents.models import Household, Resident, Zone


def get_zone_population_stats() -> list[dict]:
    zones = Zone.objects.annotate(
        total=Count("residents", filter=Q(residents__is_archived=False))
    ).order_by("name")
    return [{"label": z.name, "count": z.total} for z in zones]


def get_requests_by_certificate_stats() -> list[dict]:
    certs = CertificateType.objects.filter(is_active=True).annotate(
        total=Count("requests")
    ).order_by("-total", "name")
    return [{"label": c.name, "count": c.total} for c in certs]


def get_sex_breakdown_stats() -> list[dict]:
    rows = (
        Resident.objects.filter(is_archived=False)
        .values("sex")
        .annotate(total=Count("id"))
        .order_by("sex")
    )
    return [{"label": r["sex"], "count": r["total"]} for r in rows]


def get_age_group_stats() -> list[dict]:
    """
    Compute demographic age brackets for active, non-archived residents.
    Uses parameterized PostgreSQL AGE() SQL when running on PostgreSQL for single-pass DB efficiency,
    with an equivalent ORM fallback for non-PostgreSQL test backends.
    """
    order = ["Children (<13)", "Teenager (13-19)", "Young Adult (20-35)", "Adult (36-59)", "Senior (60+)"]

    if connection.vendor == "postgresql":
        sql = """
            SELECT age_group, COUNT(*) AS total
            FROM (
                SELECT CASE
                    WHEN EXTRACT(YEAR FROM AGE(CURRENT_DATE, date_of_birth)) < 13 THEN 'Children (<13)'
                    WHEN EXTRACT(YEAR FROM AGE(CURRENT_DATE, date_of_birth)) BETWEEN 13 AND 19 THEN 'Teenager (13-19)'
                    WHEN EXTRACT(YEAR FROM AGE(CURRENT_DATE, date_of_birth)) BETWEEN 20 AND 35 THEN 'Young Adult (20-35)'
                    WHEN EXTRACT(YEAR FROM AGE(CURRENT_DATE, date_of_birth)) BETWEEN 36 AND 59 THEN 'Adult (36-59)'
                    ELSE 'Senior (60+)'
                END AS age_group
                FROM residents_resident
                WHERE is_archived = %s AND status = %s
            ) sub
            GROUP BY age_group
        """
        with connection.cursor() as cursor:
            cursor.execute(sql, [False, Resident.Status.ACTIVE])
            counts = dict(cursor.fetchall())
    else:
        counts = {label: 0 for label in order}
        today = date.today()
        dobs = Resident.objects.filter(is_archived=False, status=Resident.Status.ACTIVE).values_list(
            "date_of_birth", flat=True
        )
        for dob in dobs:
            age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
            if age < 13:
                counts["Children (<13)"] += 1
            elif age <= 19:
                counts["Teenager (13-19)"] += 1
            elif age <= 35:
                counts["Young Adult (20-35)"] += 1
            elif age <= 59:
                counts["Adult (36-59)"] += 1
            else:
                counts["Senior (60+)"] += 1

    return [{"label": label, "count": counts.get(label, 0)} for label in order]


def get_dashboard_kpis() -> dict:
    active_res = Resident.objects.filter(is_archived=False)
    total_collected = (
        DocumentRequest.objects.filter(claim_status=DocumentRequest.ClaimStatus.CLAIMED).aggregate(
            total=Sum("amount_paid")
        )["total"]
        or Decimal("0.00")
    )
    return {
        "total_residents": active_res.count(),
        "total_households": Household.objects.count(),
        "total_voters": active_res.filter(is_voter=True).count(),
        "total_pwd": active_res.filter(is_pwd=True).count(),
        "pending_requests": DocumentRequest.objects.filter(status=DocumentRequest.Status.PENDING).count(),
        "approved_requests": DocumentRequest.objects.filter(status=DocumentRequest.Status.APPROVED).count(),
        "claimed_requests": DocumentRequest.objects.filter(claim_status=DocumentRequest.ClaimStatus.CLAIMED).count(),
        "total_collected": total_collected,
    }


def get_fee_collection_summary() -> dict:
    now = timezone.localtime()
    claimed_qs = DocumentRequest.objects.select_related("certificate_type", "processed_by").filter(
        claim_status=DocumentRequest.ClaimStatus.CLAIMED
    )
    total_all = claimed_qs.aggregate(total=Sum("amount_paid"))["total"] or Decimal("0.00")
    total_month = (
        claimed_qs.filter(claimed_at__year=now.year, claimed_at__month=now.month).aggregate(
            total=Sum("amount_paid")
        )["total"]
        or Decimal("0.00")
    )
    by_cert = (
        claimed_qs.values("certificate_type__name")
        .annotate(issued_count=Count("id"), subtotal=Sum("amount_paid"))
        .order_by("-subtotal")
    )
    return {
        "total_all": total_all,
        "total_month": total_month,
        "claimed_count": claimed_qs.count(),
        "by_certificate": list(by_cert),
        "ledger": claimed_qs.order_by("-claimed_at")[:100],
    }
