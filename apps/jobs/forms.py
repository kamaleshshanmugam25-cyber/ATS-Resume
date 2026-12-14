from django import forms
from apps.jobs.models import Job
from ml.pipeline.entities import normalize_skill_list


class JobForm(forms.ModelForm):
    """Form for recruiters to create and edit job postings."""

    required_skills_input = forms.CharField(
        label="Required Skills (comma-separated)",
        required=False,
        help_text="e.g. Python, Django, PostgreSQL, Docker, Machine Learning",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Python, Django, PostgreSQL, AWS"}),
    )
    preferred_skills_input = forms.CharField(
        label="Preferred Skills (comma-separated, optional)",
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Redis, Kubernetes, GraphQL"}),
    )

    class Meta:
        model = Job
        fields = (
            "title",
            "department",
            "location",
            "employment_type",
            "min_experience",
            "required_education",
            "salary_range",
            "application_deadline",
            "status",
            "description",
            "responsibilities",
            "benefits",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "responsibilities": forms.Textarea(attrs={"rows": 4}),
            "benefits": forms.Textarea(attrs={"rows": 3}),
            "application_deadline": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name in ("employment_type", "status"):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs.setdefault("class", "form-control")

        if self.instance and self.instance.pk:
            if self.instance.required_skills:
                self.fields["required_skills_input"].initial = ", ".join(self.instance.required_skills)
            if self.instance.preferred_skills:
                self.fields["preferred_skills_input"].initial = ", ".join(self.instance.preferred_skills)

    def save(self, commit=True):
        job = super().save(commit=False)
        raw_req = self.cleaned_data.get("required_skills_input", "")
        raw_pref = self.cleaned_data.get("preferred_skills_input", "")
        job.required_skills = normalize_skill_list([s.strip() for s in raw_req.split(",") if s.strip()])
        job.preferred_skills = normalize_skill_list([s.strip() for s in raw_pref.split(",") if s.strip()])
        if commit:
            job.save()
        return job
