"""Filtering and CSV export service helpers for residents & zones."""
import csv
from datetime import date
from django.db.models import QuerySet
from django.http import HttpResponse
from apps.residents.models import Resident


def _years_ago(years: int) -> date:
    today = date.today()
    try:
        return today.replace(year=today.year - years)
    except ValueError:
        # Handle Feb 29 leap year safely
        return today.replace(month=2, day=28, year=today.year - years)


def filter_residents_queryset(params, *, archived: bool = False) -> QuerySet[Resident]:
    """Apply all 10+ demographic & identity filters cleanly (strictly honoring archived flag)."""
    qs = Resident.objects.select_related("zone").filter(is_archived=archived)

    q = (params.get("q") or "").strip()
    if q:
        from django.db.models import Q

        qs = qs.filter(
            Q(first_name__icontains=q)
            | Q(middle_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(email__icontains=q)
            | Q(contact_number__icontains=q)
        )

    first_name = (params.get("first_name") or "").strip()
    if first_name:
        qs = qs.filter(first_name__icontains=first_name)

    last_name = (params.get("last_name") or "").strip()
    if last_name:
        qs = qs.filter(last_name__icontains=last_name)

    resident_id = (params.get("resident_id") or "").strip()
    if resident_id.isdigit():
        qs = qs.filter(pk=int(resident_id))

    zone_id = (params.get("zone") or "").strip()
    if zone_id.isdigit():
        qs = qs.filter(zone_id=int(zone_id))

    sex = (params.get("sex") or "").strip()
    if sex in {Resident.Sex.MALE, Resident.Sex.FEMALE}:
        qs = qs.filter(sex=sex)

    civil_status = (params.get("civil_status") or "").strip()
    if civil_status:
        qs = qs.filter(civil_status=civil_status)

    voters = (params.get("voters") or "").strip().upper()
    if voters == "YES":
        qs = qs.filter(is_voter=True)
    elif voters == "NO":
        qs = qs.filter(is_voter=False)

    pwd = (params.get("pwd") or "").strip().upper()
    if pwd == "YES":
        qs = qs.filter(is_pwd=True)
    elif pwd == "NO":
        qs = qs.filter(is_pwd=False)

    solo_parent = (params.get("solo_parent") or "").strip().upper()
    if solo_parent == "YES":
        qs = qs.filter(is_solo_parent=True)
    elif solo_parent == "NO":
        qs = qs.filter(is_solo_parent=False)

    status = (params.get("status") or "").strip().lower()
    if status in {Resident.Status.ACTIVE, Resident.Status.INACTIVE}:
        qs = qs.filter(status=status)

    senior = (params.get("senior") or "").strip().upper()
    if senior == "YES":
        qs = qs.filter(date_of_birth__lte=_years_ago(60))
    elif senior == "NO":
        qs = qs.filter(date_of_birth__gt=_years_ago(60))

    age_str = (params.get("age") or "").strip()
    if age_str.isdigit():
        age_val = int(age_str)
        # Born on or before today - age years, and after today - (age+1) years
        qs = qs.filter(
            date_of_birth__lte=_years_ago(age_val),
            date_of_birth__gt=_years_ago(age_val + 1),
        )

    return qs


def build_residents_csv_response(queryset: QuerySet[Resident], filename: str = "residents_export.csv") -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(
        [
            "Resident ID",
            "Full Name",
            "Sex",
            "Date of Birth",
            "Age",
            "Senior",
            "Civil Status",
            "Zone / Purok",
            "Address",
            "Voter",
            "Precinct",
            "PWD",
            "PWD Type",
            "Solo Parent",
            "Contact Number",
            "Email",
            "Guardian",
            "Status",
        ]
    )
    for r in queryset:
        writer.writerow(
            [
                r.pk,
                r.full_name,
                r.sex,
                r.date_of_birth.isoformat(),
                r.age,
                "Yes" if r.is_senior else "No",
                r.civil_status,
                r.zone.name if r.zone_id else "",
                r.full_address,
                "Yes" if r.is_voter else "No",
                r.precinct_number,
                "Yes" if r.is_pwd else "No",
                r.pwd_type,
                "Yes" if r.is_solo_parent else "No",
                r.contact_number,
                r.email or "",
                r.guardian_name,
                r.get_status_display(),
            ]
        )
    return response
