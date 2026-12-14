from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.accounts.models import CandidateProfile, User
from apps.applications.validators import validate_resume_file
from ml.pipeline.entities import normalize_skill_list


class UserRegistrationForm(UserCreationForm):
    """Registration form supporting Recruiter and Candidate roles."""

    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    phone = forms.CharField(max_length=30, required=False)
    company = forms.CharField(max_length=150, required=False)
    role = forms.ChoiceField(choices=User.Role.choices, widget=forms.Select(attrs={"class": "form-select"}))

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "phone",
            "company",
            "role",
            "password1",
            "password2",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = "form-select" if name == "role" else "form-control"
            field.widget.attrs.setdefault("class", css)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class CustomAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class UserProfileForm(forms.ModelForm):
    """Profile management form for both Recruiters and Candidates."""

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "email",
            "phone",
            "company",
            "headline",
            "location",
            "bio",
            "profile_image",
            "default_resume",
        )
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-control"
        if self.instance and self.instance.is_recruiter:
            self.fields.pop("default_resume", None)
        elif self.instance and self.instance.is_candidate:
            self.fields["company"].label = "Current / Target Company"

    def clean_default_resume(self):
        resume = self.cleaned_data.get("default_resume")
        if resume:
            validate_resume_file(resume)
        return resume


class CandidateProfileForm(forms.ModelForm):
    """Structured candidate profile form driving completion %, filtering, and recommendations."""

    technical_skills_input = forms.CharField(
        label="Technical Skills (comma-separated)",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Python, Django, SQL, Docker"}),
    )
    soft_skills_input = forms.CharField(
        label="Soft Skills (comma-separated)",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Communication, Leadership, Teamwork"}),
    )
    certifications_input = forms.CharField(
        label="Certifications (one per line, optional)",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
    projects_input = forms.CharField(
        label="Key Projects (one per line)",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    class Meta:
        model = CandidateProfile
        fields = (
            "summary",
            "highest_education",
            "degree",
            "experience_years",
            "no_work_experience",
            "preferred_locations",
            "preferred_job_titles",
            "availability",
        )
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == "no_work_experience":
                field.widget.attrs["class"] = "form-check-input"
            elif name == "availability":
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs.setdefault("class", "form-control")

        if self.instance and self.instance.pk:
            self.fields["technical_skills_input"].initial = ", ".join(self.instance.technical_skills or [])
            self.fields["soft_skills_input"].initial = ", ".join(self.instance.soft_skills or [])
            self.fields["certifications_input"].initial = "\n".join(self.instance.certifications or [])
            self.fields["projects_input"].initial = "\n".join(self.instance.projects or [])

    def save(self, commit=True):
        profile = super().save(commit=False)
        raw_tech = [s.strip() for s in self.cleaned_data.get("technical_skills_input", "").split(",") if s.strip()]
        profile.technical_skills = normalize_skill_list(raw_tech)
        profile.soft_skills = [
            s.strip() for s in self.cleaned_data.get("soft_skills_input", "").split(",") if s.strip()
        ]
        profile.certifications = [
            s.strip() for s in self.cleaned_data.get("certifications_input", "").splitlines() if s.strip()
        ]
        profile.projects = [
            s.strip() for s in self.cleaned_data.get("projects_input", "").splitlines() if s.strip()
        ]
        if commit:
            profile.save()
        return profile
