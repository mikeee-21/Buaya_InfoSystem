import re
from django import forms
from django.contrib.auth import password_validation
from django.utils.text import slugify
from apps.accounts.models import PermissionCode, Role, User


class LoginForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "username", "placeholder": "Enter your username"}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "Enter your password"}),
    )


class AdminCreateForm(forms.ModelForm):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Minimum 8 characters. Avoid common passwords.",
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="Confirm Password",
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "email",
            "contact_number",
            "role",
            "avatar",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(is_superadmin=False)
        self.fields["role"].required = True
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["email"].required = True
        self.fields["contact_number"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_contact_number(self):
        contact = self.cleaned_data["contact_number"].strip()
        if contact and not re.match(r"^09\d{9}$", contact):
            raise forms.ValidationError("Contact number must be 11 digits starting with 09 (e.g., 09171234567).")
        return contact

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", "Passwords do not match.")
        if password:
            try:
                password_validation.validate_password(password)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        user.is_staff = True
        if commit:
            user.save()
        return user


class AdminEditForm(forms.ModelForm):
    new_password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="New Password (Optional)",
        help_text="Leave blank to keep the current password.",
    )
    superadmin_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        label="Your Super Admin Password",
        help_text="Required to confirm account changes.",
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "email",
            "contact_number",
            "role",
            "avatar",
        ]

    def __init__(self, *args, actor: User, **kwargs):
        self.actor = actor
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(is_superadmin=False)
        self.fields["role"].required = True
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["email"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email

    def clean_contact_number(self):
        contact = self.cleaned_data["contact_number"].strip()
        if contact and not re.match(r"^09\d{9}$", contact):
            raise forms.ValidationError("Contact number must be 11 digits starting with 09.")
        return contact

    def clean_superadmin_password(self):
        pwd = self.cleaned_data["superadmin_password"]
        if not self.actor.check_password(pwd):
            raise forms.ValidationError("Incorrect Super Admin password.")
        return pwd

    def clean_new_password(self):
        new_pwd = self.cleaned_data.get("new_password", "").strip()
        if new_pwd:
            password_validation.validate_password(new_pwd, self.instance)
        return new_pwd

    def save(self, commit=True):
        user = super().save(commit=False)
        new_pwd = self.cleaned_data.get("new_password")
        if new_pwd:
            user.set_password(new_pwd)
        if commit:
            user.save()
        return user


class RoleForm(forms.ModelForm):
    permissions = forms.ModelMultipleChoiceField(
        queryset=PermissionCode.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = Role
        fields = ["name", "description", "permissions"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def save(self, commit=True):
        role = super().save(commit=False)
        if not role.slug:
            role.slug = slugify(role.name)
        if commit:
            role.save()
            self.save_m2m()
        return role


class SelfProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "middle_name", "last_name", "suffix", "email", "contact_number", "avatar"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return email


class ResidentRegistrationForm(forms.ModelForm):
    """Optional self-registration for Barangay Buaya residents (never grants staff privileges)."""

    date_of_birth = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="Used to automatically link your account with your Barangay Buaya resident record (if registered).",
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Minimum 8 characters.",
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        label="Confirm Password",
    )

    class Meta:
        model = User
        fields = [
            "first_name",
            "middle_name",
            "last_name",
            "suffix",
            "contact_number",
            "email",
            "username",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        self.fields["email"].required = True
        self.fields["contact_number"].required = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_contact_number(self):
        contact = self.cleaned_data["contact_number"].strip()
        if not re.match(r"^09\d{9}$", contact):
            raise forms.ValidationError("Contact number must be 11 digits starting with 09 (e.g., 09171234567).")
        return contact

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm = cleaned.get("confirm_password")
        if password and confirm and password != confirm:
            self.add_error("confirm_password", "Passwords do not match.")
        if password:
            try:
                password_validation.validate_password(password)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        user.is_staff = False
        user.is_superuser = False
        user.role = None
        if commit:
            user.save()
        return user
