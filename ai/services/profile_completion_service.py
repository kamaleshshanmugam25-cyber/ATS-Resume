"""Candidate profile completion calculation (configurable 10-section weighted rubric)."""
from typing import Any, Dict, List

from apps.accounts.models import CandidateProfile, User
from apps.applications.models import CandidateResume

PROFILE_WEIGHTS = {
    "personal_info": 10,
    "contact_info": 10,
    "professional_summary": 10,
    "education": 15,
    "work_experience": 15,
    "skills": 15,
    "certifications": 5,
    "projects": 5,
    "resume": 10,
    "job_preferences": 5,
}


def compute_profile_completion(user: User, profile: CandidateProfile) -> Dict[str, Any]:
    """
    Calculate weighted profile completion (0-100%) without penalizing candidates
    for optional certifications or when marked as having no prior work experience.
    """
    has_resume = bool(user.default_resume) or CandidateResume.objects.filter(candidate=user).exists()

    sections: List[Dict[str, Any]] = [
        {
            "key": "personal_info",
            "label": "Personal Information",
            "weight": PROFILE_WEIGHTS["personal_info"],
            "completed": bool(user.first_name.strip() and user.last_name.strip() and user.headline.strip()),
            "missing_hint": "Add first name, last name, and professional headline.",
        },
        {
            "key": "contact_info",
            "label": "Contact Information",
            "weight": PROFILE_WEIGHTS["contact_info"],
            "completed": bool(user.email.strip() and user.phone.strip() and user.location.strip()),
            "missing_hint": "Add email, phone number, and city/location.",
        },
        {
            "key": "professional_summary",
            "label": "Professional Summary",
            "weight": PROFILE_WEIGHTS["professional_summary"],
            "completed": bool((profile.summary or user.bio or "").strip()),
            "missing_hint": "Write a brief professional summary.",
        },
        {
            "key": "education",
            "label": "Education",
            "weight": PROFILE_WEIGHTS["education"],
            "completed": bool(profile.highest_education.strip() or profile.degree.strip() or profile.education_entries),
            "missing_hint": "Add your highest education level or degree.",
        },
        {
            "key": "work_experience",
            "label": "Work Experience",
            "weight": PROFILE_WEIGHTS["work_experience"],
            "completed": bool(
                profile.no_work_experience
                or profile.experience_years is not None
                or profile.work_experience_entries
            ),
            "missing_hint": "Add years of experience or mark as entry-level/no prior experience.",
        },
        {
            "key": "skills",
            "label": "Technical & Soft Skills",
            "weight": PROFILE_WEIGHTS["skills"],
            "completed": bool(profile.technical_skills or profile.soft_skills),
            "missing_hint": "List your technical or soft skills.",
        },
        {
            "key": "certifications",
            "label": "Certifications (Optional)",
            "weight": PROFILE_WEIGHTS["certifications"],
            "completed": True,  # Optional: never penalize candidates for lacking certifications
            "has_content": bool(profile.certifications),
            "missing_hint": "Optionally add relevant certifications.",
        },
        {
            "key": "projects",
            "label": "Projects",
            "weight": PROFILE_WEIGHTS["projects"],
            "completed": bool(profile.projects),
            "missing_hint": "Add key academic, personal, or professional projects.",
        },
        {
            "key": "resume",
            "label": "Resume Upload",
            "weight": PROFILE_WEIGHTS["resume"],
            "completed": has_resume,
            "missing_hint": "Upload a PDF or DOCX resume to your Resume Library.",
        },
        {
            "key": "job_preferences",
            "label": "Job Preferences",
            "weight": PROFILE_WEIGHTS["job_preferences"],
            "completed": bool(profile.preferred_locations.strip() or profile.preferred_job_titles.strip()),
            "missing_hint": "Set preferred job titles or locations.",
        },
    ]

    percentage = sum(s["weight"] for s in sections if s["completed"])
    completed_sections = [s for s in sections if s["completed"]]
    incomplete_sections = [s for s in sections if not s["completed"]]

    if profile.completion_percentage != percentage:
        profile.completion_percentage = percentage
        profile.save(update_fields=["completion_percentage"])

    return {
        "percentage": percentage,
        "sections": sections,
        "completed_sections": completed_sections,
        "incomplete_sections": incomplete_sections,
        "missing_items": [s["missing_hint"] for s in incomplete_sections],
    }
