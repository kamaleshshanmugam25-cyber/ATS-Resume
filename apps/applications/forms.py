from django import forms
from apps.applications.models import (
    Application,
    ApplicationNote,
    CandidateResume,
    Interview,
)
from apps.applications.validators import validate_resume_file


class ApplicationForm(forms.ModelForm):
    """Form for candidates to apply to a published job."""

    class Meta:
        model = Application
        fields = ("resume",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["resume"].widget.attrs.update(
            {"class": "form-control", "accept": ".pdf,.docx"}
        )

    def clean_resume(self):
        resume = self.cleaned_data.get("resume")
        validate_resume_file(resume)
        return resume


class ApplicationNoteForm(forms.ModelForm):
    """Form for recruiters to add evaluation notes with visibility control."""

    class Meta:
        model = ApplicationNote
        fields = ("note", "is_visible_to_candidate")
        widgets = {
            "note": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Add a recruiter note or candidate feedback...",
                }
            ),
            "is_visible_to_candidate": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
        }
        labels = {
            "is_visible_to_candidate": "Share this feedback with the candidate",
        }


class InterviewScheduleForm(forms.ModelForm):
    """Form for recruiters to schedule or reschedule an interview."""

    class Meta:
        model = Interview
        fields = (
            "interview_type",
            "custom_type_label",
            "interview_mode",
            "scheduled_date",
            "start_time",
            "end_time",
            "location_or_link",
            "interviewer_name",
            "instructions",
            "internal_notes",
        )
        widgets = {
            "scheduled_date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "instructions": forms.Textarea(attrs={"rows": 3}),
            "internal_notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name in ("interview_type", "interview_mode"):
                field.widget.attrs["class"] = "form-select form-select-sm"
            else:
                field.widget.attrs.setdefault("class", "form-control form-control-sm")

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_time")
        end = cleaned.get("end_time")
        if start and end and end <= start:
            self.add_error("end_time", "End time must be after start time.")
        return cleaned


class CandidateResumeUploadForm(forms.ModelForm):
    """Form for candidates to upload a resume to their personal library."""

    class Meta:
        model = CandidateResume
        fields = ("name", "file", "is_default")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Python Backend Resume 2026"}),
            "file": forms.FileInput(attrs={"class": "form-control", "accept": ".pdf,.docx"}),
            "is_default": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_file(self):
        file = self.cleaned_data.get("file")
        validate_resume_file(file)
        return file
