from datetime import date, timedelta
import re
from django import forms
from apps.documents.models import CertificateType, DocumentRequest
from apps.residents.models import Resident


class CertificateTypeForm(forms.ModelForm):
    class Meta:
        model = CertificateType
        fields = ["name", "template_kind", "fee", "default_validity_days", "requirements", "description"]
        widgets = {
            "requirements": forms.Textarea(attrs={"rows": 3}),
            "description": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = CertificateType.objects.filter(name__iexact=name, is_active=True)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("An active certificate type with this name already exists.")
        return name


class PublicDocumentRequestForm(forms.ModelForm):
    civil_status = forms.ChoiceField(
        choices=[("", "Select civil status")] + list(Resident.CivilStatus.choices),
        required=False,
    )

    class Meta:
        model = DocumentRequest
        fields = [
            "certificate_type",
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "date_of_birth",
            "place_of_birth",
            "civil_status",
            "years_resident",
            "contact_number",
            "email",
            "business_name",
            "purpose",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date", "max": date.today().isoformat()}),
            "purpose": forms.Textarea(attrs={"rows": 3, "placeholder": "e.g., Employment requirement, Scholarship application, Bank opening..."}),
            "contact_number": forms.TextInput(attrs={"placeholder": "09171234567", "maxlength": "11"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["certificate_type"].queryset = CertificateType.objects.filter(is_active=True)
        self.fields["date_of_birth"].required = True

    def clean_contact_number(self):
        contact = self.cleaned_data["contact_number"].strip()
        if not re.match(r"^09\d{9}$", contact):
            raise forms.ValidationError("Contact number must be 11 digits starting with 09 (e.g., 09171234567).")
        return contact

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get("date_of_birth")
        if dob and dob > date.today():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob


class RequestReviewForm(forms.ModelForm):
    decision = forms.ChoiceField(
        choices=[
            (DocumentRequest.Status.APPROVED, "Approve Request"),
            (DocumentRequest.Status.REJECTED, "Reject Request"),
        ],
        widget=forms.RadioSelect,
    )

    class Meta:
        model = DocumentRequest
        fields = ["date_issued", "date_expiration", "admin_message"]
        widgets = {
            "date_issued": forms.DateInput(attrs={"type": "date"}),
            "date_expiration": forms.DateInput(attrs={"type": "date"}),
            "admin_message": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Pickup instructions, fee reminder, or reason for rejection..."}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            today = date.today()
            validity = self.instance.certificate_type.default_validity_days or 180
            self.fields["date_issued"].initial = self.instance.date_issued or today
            self.fields["date_expiration"].initial = self.instance.date_expiration or (today + timedelta(days=validity))
            if self.instance.status in {DocumentRequest.Status.APPROVED, DocumentRequest.Status.REJECTED}:
                self.fields["decision"].initial = self.instance.status

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get("decision")
        issued = cleaned.get("date_issued")
        expiry = cleaned.get("date_expiration")
        msg = (cleaned.get("admin_message") or "").strip()

        if decision == DocumentRequest.Status.APPROVED:
            if not issued:
                self.add_error("date_issued", "Date issued is required when approving a request.")
            if issued and expiry and expiry < issued:
                self.add_error("date_expiration", "Expiration date must be on or after the issue date.")
        elif decision == DocumentRequest.Status.REJECTED:
            if not msg:
                self.add_error("admin_message", "Please provide a clear reason when rejecting a request.")
            cleaned["date_issued"] = None
            cleaned["date_expiration"] = None
        return cleaned
