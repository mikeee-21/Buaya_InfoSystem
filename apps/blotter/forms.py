from datetime import date
from django import forms
from apps.blotter.models import BlotterCase
from apps.residents.models import Resident


class BlotterCaseForm(forms.ModelForm):
    class Meta:
        model = BlotterCase
        fields = [
            "incident_type",
            "complainant_resident",
            "complainant_name",
            "respondent_resident",
            "respondent_name",
            "incident_date",
            "incident_location",
            "narrative",
            "status",
            "hearing_date",
            "resolution_notes",
        ]
        widgets = {
            "incident_date": forms.DateInput(attrs={"type": "date", "max": date.today().isoformat()}),
            "hearing_date": forms.DateInput(attrs={"type": "date"}),
            "narrative": forms.Textarea(attrs={"rows": 4}),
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
