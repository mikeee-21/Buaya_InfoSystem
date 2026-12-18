from datetime import date
import re
from django import forms
from apps.residents.models import Household, Resident, Zone


class HouseholdForm(forms.ModelForm):
    class Meta:
        model = Household
        fields = ["household_number", "zone", "address", "household_head", "income_bracket", "notes"]
        widgets = {
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["household_head"].queryset = Resident.objects.filter(is_archived=False).order_by(
            "last_name", "first_name"
        )
        self.fields["household_head"].required = False


class ZoneForm(forms.ModelForm):
    class Meta:
        model = Zone
        fields = ["name", "description"]

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = Zone.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A zone/purok with this name already exists.")
        return name


class ResidentForm(forms.ModelForm):
    class Meta:
        model = Resident
        fields = [
            "photo",
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "sex",
            "date_of_birth",
            "place_of_birth",
            "civil_status",
            "religion",
            "nationality",
            "is_voter",
            "precinct_number",
            "is_pwd",
            "pwd_type",
            "is_solo_parent",
            "zone",
            "household",
            "street",
            "house_number",
            "contact_number",
            "email",
            "father_name",
            "mother_name",
            "guardian_name",
            "guardian_contact",
            "status",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date", "max": date.today().isoformat()}),
        }

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        if dob > date.today():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            return None
        qs = Resident.objects.filter(email__iexact=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A resident with this email address already exists.")
        return email

    def clean_contact_number(self):
        contact = (self.cleaned_data.get("contact_number") or "").strip()
        if contact and not re.match(r"^09\d{9}$", contact):
            raise forms.ValidationError("Contact number must be 11 digits starting with 09 (e.g., 09171234567).")
        return contact

    def clean(self):
        cleaned = super().clean()
        first = (cleaned.get("first_name") or "").strip()
        last = (cleaned.get("last_name") or "").strip()
        dob = cleaned.get("date_of_birth")

        # Prevent true duplicate active residents (first + last + DOB) without blocking namesakes
        if first and last and dob:
            dup_qs = Resident.objects.filter(
                first_name__iexact=first,
                last_name__iexact=last,
                date_of_birth=dob,
                is_archived=False,
            )
            if self.instance.pk:
                dup_qs = dup_qs.exclude(pk=self.instance.pk)
            if dup_qs.exists():
                raise forms.ValidationError(
                    "An active resident with the same name and date of birth is already registered."
                )

        if cleaned.get("is_pwd") and not (cleaned.get("pwd_type") or "").strip():
            self.add_error("pwd_type", "Please specify the type of disability when PWD is checked.")
        if not cleaned.get("is_pwd"):
            cleaned["pwd_type"] = ""
        if not cleaned.get("is_voter"):
            cleaned["precinct_number"] = ""
        return cleaned
