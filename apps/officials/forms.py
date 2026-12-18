from django import forms
from apps.officials.models import Official, Position
from apps.residents.models import Resident


class PositionForm(forms.ModelForm):
    class Meta:
        model = Position
        fields = ["name", "category", "max_slots", "rank_order", "description"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = Position.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A position with this name already exists.")
        return name


class OfficialCreateForm(forms.ModelForm):
    class Meta:
        model = Official
        fields = ["resident", "position", "committee", "description", "start_term", "end_term"]
        widgets = {
            "start_term": forms.DateInput(attrs={"type": "date"}),
            "end_term": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only show active, non-archived registered voters not currently serving
        active_official_res_ids = Official.objects.filter(is_active=True).values_list("resident_id", flat=True)
        self.fields["resident"].queryset = (
            Resident.objects.select_related("zone")
            .filter(is_archived=False, status=Resident.Status.ACTIVE, is_voter=True)
            .exclude(pk__in=active_official_res_ids)
        )


class OfficialEditForm(forms.ModelForm):
    class Meta:
        model = Official
        fields = ["position", "committee", "description", "start_term", "end_term"]
        widgets = {
            "start_term": forms.DateInput(attrs={"type": "date"}),
            "end_term": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }
