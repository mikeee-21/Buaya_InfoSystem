from datetime import date, datetime
from django import forms
from django.utils import timezone
from apps.blotter.models import BlotterCase, IncidentReport, IncidentType, SeverityLevel
from apps.residents.models import Resident, Zone


class BlotterCaseForm(forms.ModelForm):
    class Meta:
        model = BlotterCase
        fields = [
            "incident_type",
            "complainant_resident",
            "complainant_name",
            "respondent_resident",
            "respondent_name",
            "respondent_alias",
            "incident_date",
            "incident_location",
            "narrative",
            "witnesses",
            "actions_taken",
            "status",
            "hearing_date",
            "resolution_notes",
        ]
        widgets = {
            "incident_date": forms.DateInput(attrs={"type": "date", "max": date.today().isoformat()}),
            "hearing_date": forms.DateInput(attrs={"type": "date"}),
            "narrative": forms.Textarea(attrs={"rows": 4}),
            "witnesses": forms.Textarea(attrs={"rows": 2}),
            "actions_taken": forms.Textarea(attrs={"rows": 2}),
            "resolution_notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_res = Resident.objects.filter(is_archived=False).order_by("last_name", "first_name")
        self.fields["complainant_resident"].queryset = active_res
        self.fields["respondent_resident"].queryset = active_res
        self.fields["complainant_resident"].required = False
        self.fields["respondent_resident"].required = False

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("complainant_resident") and not (cleaned.get("complainant_name") or "").strip():
            cleaned["complainant_name"] = cleaned["complainant_resident"].full_name
        if cleaned.get("respondent_resident") and not (cleaned.get("respondent_name") or "").strip():
            cleaned["respondent_name"] = cleaned["respondent_resident"].full_name
        return cleaned


def _validate_not_future_incident(cleaned_data: dict) -> None:
    inc_date = cleaned_data.get("incident_date")
    inc_time = cleaned_data.get("incident_time")
    if not inc_date:
        return
    now_local = timezone.localtime()
    if inc_date > now_local.date():
        raise forms.ValidationError({"incident_date": "Incident date cannot be in the future."})
    if inc_date == now_local.date() and inc_time:
        combined = timezone.make_aware(datetime.combine(inc_date, inc_time), timezone.get_current_timezone())
        if combined > now_local:
            raise forms.ValidationError({"incident_time": "Incident time cannot be in the future."})


class PublicIncidentReportForm(forms.ModelForm):
    """Public & logged-in resident incident submission form with optional validated image evidence."""

    class Meta:
        model = IncidentReport
        fields = [
            "reporter_name",
            "reporter_contact",
            "reporter_email",
            "relation_to_incident",
            "respondent_name",
            "respondent_alias",
            "respondent_age",
            "respondent_gender",
            "respondent_address",
            "incident_type",
            "severity",
            "zone",
            "incident_date",
            "incident_time",
            "incident_location",
            "narrative",
            "evidence_image",
        ]
        widgets = {
            "incident_date": forms.DateInput(attrs={"type": "date", "max": date.today().isoformat()}),
            "incident_time": forms.TimeInput(attrs={"type": "time"}),
            "narrative": forms.Textarea(
                attrs={"rows": 5, "placeholder": "Describe what happened (Who, What, When, Where, and any immediate danger)..."}
            ),
            "incident_location": forms.TextInput(attrs={"placeholder": "Street name, corner, landmark, or house #"}),
            "relation_to_incident": forms.TextInput(attrs={"placeholder": "e.g., Victim, Witness, Concerned Resident"}),
            "reporter_contact": forms.TextInput(attrs={"placeholder": "09XX XXX XXXX"}),
            "reporter_email": forms.EmailInput(attrs={"placeholder": "Optional — for status update emails"}),
            "respondent_name": forms.TextInput(attrs={"placeholder": "Full name, if known"}),
            "respondent_alias": forms.TextInput(attrs={"placeholder": "Alias / nickname, if known"}),
            "respondent_address": forms.TextInput(attrs={"placeholder": "Address or area, if known"}),
            "evidence_image": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }
        labels = {
            "reporter_name": "Your Full Name",
            "reporter_contact": "Contact Number",
            "reporter_email": "Email Address (Optional)",
            "relation_to_incident": "Relation to Incident",
            "respondent_name": "Person Involved / Respondent Name",
            "respondent_alias": "Alias / Nickname",
            "respondent_age": "Approx. Age",
            "respondent_gender": "Gender",
            "respondent_address": "Respondent Address",
            "incident_type": "Type of Incident",
            "severity": "Severity Level",
            "zone": "Zone / Purok",
            "incident_date": "Date of Incident",
            "incident_time": "Time of Incident",
            "incident_location": "Exact Location",
            "narrative": "Incident Narrative",
            "evidence_image": "Photo Evidence (Optional, JPG/PNG/WEBP up to 5 MB)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["incident_type"].queryset = IncidentType.objects.filter(is_active=True).order_by("sort_order", "name")
        self.fields["severity"].queryset = SeverityLevel.objects.filter(is_active=True).order_by("sort_order", "name")
        self.fields["zone"].queryset = Zone.objects.all().order_by("name")
        self.fields["zone"].required = False
        self.fields["zone"].empty_label = "Select Zone / Purok (if known)"
        self.fields["respondent_gender"].required = False

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("respondent_gender"):
            cleaned["respondent_gender"] = IncidentReport.Gender.UNKNOWN
        _validate_not_future_incident(cleaned)
        return cleaned


class AdminIncidentReportForm(forms.ModelForm):
    """Staff walk-in / phone-in incident report form (supports registered resident or walk-in)."""

    complainant_mode = forms.ChoiceField(
        choices=[("resident", "Registered Resident"), ("walkin", "Walk-in / Non-Registered")],
        initial="resident",
        widget=forms.RadioSelect,
    )

    class Meta:
        model = IncidentReport
        fields = [
            "reporter_resident",
            "reporter_name",
            "reporter_contact",
            "reporter_email",
            "relation_to_incident",
            "respondent_resident",
            "respondent_name",
            "respondent_alias",
            "respondent_age",
            "respondent_gender",
            "respondent_address",
            "incident_type",
            "severity",
            "zone",
            "incident_date",
            "incident_time",
            "incident_location",
            "narrative",
            "evidence_image",
            "admin_remarks",
        ]
        widgets = {
            "incident_date": forms.DateInput(attrs={"type": "date", "max": date.today().isoformat()}),
            "incident_time": forms.TimeInput(attrs={"type": "time"}),
            "narrative": forms.Textarea(attrs={"rows": 4}),
            "admin_remarks": forms.Textarea(attrs={"rows": 2, "placeholder": "Initial intake notes or verification remarks..."}),
            "evidence_image": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_res = Resident.objects.filter(is_archived=False).order_by("last_name", "first_name")
        self.fields["reporter_resident"].queryset = active_res
        self.fields["reporter_resident"].required = False
        self.fields["respondent_resident"].queryset = active_res
        self.fields["respondent_resident"].required = False
        self.fields["reporter_name"].required = False
        self.fields["reporter_contact"].required = False
        self.fields["incident_type"].queryset = IncidentType.objects.filter(is_active=True).order_by("sort_order", "name")
        self.fields["severity"].queryset = SeverityLevel.objects.filter(is_active=True).order_by("sort_order", "name")
        self.fields["zone"].queryset = Zone.objects.all().order_by("name")
        self.fields["zone"].required = False
        self.fields["respondent_gender"].required = False

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("respondent_gender"):
            cleaned["respondent_gender"] = IncidentReport.Gender.UNKNOWN
        mode = cleaned.get("complainant_mode")
        reporter_res = cleaned.get("reporter_resident")
        reporter_name = (cleaned.get("reporter_name") or "").strip()
        reporter_contact = (cleaned.get("reporter_contact") or "").strip()

        if mode == "resident":
            if not reporter_res:
                raise forms.ValidationError({"reporter_resident": "Please select a registered resident."})
            cleaned["reporter_name"] = reporter_res.full_name
            if not reporter_contact:
                cleaned["reporter_contact"] = reporter_res.contact_number or "On file"
            if not cleaned.get("zone") and reporter_res.zone_id:
                cleaned["zone"] = reporter_res.zone
        else:
            cleaned["reporter_resident"] = None
            if not reporter_name:
                raise forms.ValidationError({"reporter_name": "Please enter the walk-in complainant's full name."})
            if not reporter_contact:
                cleaned["reporter_contact"] = "Walk-in"

        if cleaned.get("respondent_resident") and not (cleaned.get("respondent_name") or "").strip():
            cleaned["respondent_name"] = cleaned["respondent_resident"].full_name

        _validate_not_future_incident(cleaned)
        return cleaned


class IncidentReviewForm(forms.ModelForm):
    """Staff action form to verify, resolve, dismiss, or adjust severity of an IncidentReport."""

    class Meta:
        model = IncidentReport
        fields = ["status", "severity", "admin_remarks"]
        widgets = {
            "admin_remarks": forms.Textarea(
                attrs={"rows": 4, "placeholder": "Describe barangay action taken, inspection notes, or resolution details shown to the resident..."}
            ),
        }
        labels = {
            "status": "Report Status",
            "severity": "Severity Level",
            "admin_remarks": "Official Barangay Action / Remarks (Visible to Reporter)",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["severity"].queryset = SeverityLevel.objects.filter(is_active=True).order_by("sort_order", "name")
        # Exclude "converted" from manual dropdown; use the dedicated Convert to Blotter workflow
        self.fields["status"].choices = [
            choice for choice in IncidentReport.Status.choices if choice[0] != IncidentReport.Status.CONVERTED
        ]


class ConvertToBlotterForm(forms.Form):
    """Form used on the Incident Review page to escalate a report into an official BlotterCase."""

    blotter_incident_type = forms.ChoiceField(
        label="Blotter Case Category",
        choices=BlotterCase.IncidentType.choices,
    )
    complainant_name = forms.CharField(label="Complainant Full Name", max_length=120)
    respondent_name = forms.CharField(label="Respondent / Offender Full Name", max_length=120)
    respondent_alias = forms.CharField(label="Respondent Alias (Optional)", max_length=80, required=False)
    witnesses = forms.CharField(
        label="Witnesses (Optional)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Names and details of any witnesses..."}),
    )
    actions_taken = forms.CharField(
        label="Initial Actions Taken",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Immediate barangay response, dispatch, or summons notes..."}),
    )
    hearing_date = forms.DateField(
        label="Scheduled Mediation / Hearing Date (Optional)",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class IncidentTypeForm(forms.ModelForm):
    class Meta:
        model = IncidentType
        fields = ["name", "description", "sort_order"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": "Short guidance shown to admins"}),
        }


class SeverityLevelForm(forms.ModelForm):
    class Meta:
        model = SeverityLevel
        fields = ["name", "color", "sort_order", "is_critical", "description"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": "When to use this severity tier"}),
        }
