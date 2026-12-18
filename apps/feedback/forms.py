from django import forms
from apps.feedback.models import Review


class PublicFeedbackForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["guest_name", "rating", "description"]
        widgets = {
            "guest_name": forms.TextInput(attrs={"placeholder": "Your name (or 'Concerned Resident')"}),
            "description": forms.Textarea(attrs={"rows": 4, "placeholder": "Share your feedback, suggestion, or appreciation for Barangay Buaya services..."}),
        }
