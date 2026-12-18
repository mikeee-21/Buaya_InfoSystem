from django import forms
from apps.core.models import BarangayProfile

DAY_CHOICES = [
    ("Monday", "Monday"),
    ("Tuesday", "Tuesday"),
    ("Wednesday", "Wednesday"),
    ("Thursday", "Thursday"),
    ("Friday", "Friday"),
    ("Saturday", "Saturday"),
    ("Sunday", "Sunday"),
]


class BarangayProfileForm(forms.ModelForm):
    available_start_day = forms.ChoiceField(choices=DAY_CHOICES)
    available_end_day = forms.ChoiceField(choices=DAY_CHOICES)

    class Meta:
        model = BarangayProfile
        fields = [
            "name",
            "barangay",
            "municipality",
            "province",
            "zip_code",
            "email",
            "cellphone",
            "telephone",
            "available_start_day",
            "available_end_day",
            "available_start_time",
            "available_end_time",
            "mission",
            "vision",
            "logo",
            "map_embed_url",
        ]
        widgets = {
            "available_start_time": forms.TimeInput(attrs={"type": "time"}),
            "available_end_time": forms.TimeInput(attrs={"type": "time"}),
            "mission": forms.Textarea(attrs={"rows": 4}),
            "vision": forms.Textarea(attrs={"rows": 4}),
        }

    def clean(self):
        cleaned = super().clean()
        start_t = cleaned.get("available_start_time")
        end_t = cleaned.get("available_end_time")
        if start_t and end_t and end_t <= start_t:
            self.add_error("available_end_time", "Closing time must be later than opening time.")
        return cleaned
