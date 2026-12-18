from django import forms
from apps.announcements.models import Announcement, AnnouncementType


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "announcement_type", "description"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
        }


class AnnouncementTypeForm(forms.ModelForm):
    class Meta:
        model = AnnouncementType
        fields = ["name", "description"]
