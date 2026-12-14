"""AI Candidate Insights service grounded strictly in extracted resume facts and job requirements."""
import re
from typing import Any, Dict, List

from apps.applications.models import Application

SOFT_SKILL_KEYWORDS = [
    "communication", "leadership", "teamwork", "collaboration", "problem solving",
    "problem-solving", "mentoring", "agile", "scrum", "stakeholder management",
    "critical thinking", "time management", "adaptability", "presentation",
]


def _extract_evidence_soft_skills(entities: Dict[str, Any], resume_text: str) -> List[str]:
    text_lower = (resume_text or "").lower()
    joined_sections = " ".join(
        (entities.get("previous_employment") or []) + (entities.get("projects") or [])
    ).lower()
    combined = f"{text_lower} {joined_sections}"
    found = []
    for kw in SOFT_SKILL_KEYWORDS:
        if re.search(r"\b" + re.escape(kw) + r"\b", combined):
            found.append(kw.title())
    return sorted(set(found))


def build_candidate_insights(application: Application, resume_text: str = "") -> Dict[str, Any]:
    """
    Generate structured, non-fabricated candidate insights for recruiters.
    Explicitly separates:
      - extracted_facts (directly observed in the resume)
      - ai_interpretations (strengths, gaps, compatibility, interview focus)
      - unverified_information (missing or uncertain fields)
    """
    entities = application.extracted_entities or {}
    sb = application.score_breakdown or {}
    matched = application.matched_skills or []
    missing = application.missing_skills or []
    job = application.job

    exp_years = entities.get("experience_years")
    edu_levels = entities.get("education_levels") or []
    edu_lines = entities.get("education") or []
    certs = entities.get("certifications") or []
    projects = entities.get("projects") or []
    employment = entities.get("previous_employment") or []
    soft_skills = _extract_evidence_soft_skills(entities, resume_text)

    skills_pct = sb.get("skills", {}).get("score", 0)
    semantic_pct = sb.get("semantic", {}).get("score", 0)
    exp_pct = sb.get("experience", {}).get("score", 0)
    edu_pct = sb.get("education", {}).get("score", 0)

    # Strengths (only from actual matches & extracted evidence)
    strengths: List[str] = []
    if matched:
        strengths.append(f"Demonstrates {len(matched)} required skill(s): {', '.join(matched[:6])}.")
    if exp_years is not None and exp_years >= job.min_experience:
        strengths.append(f"Meets experience requirement ({exp_years} yrs vs {job.min_experience}+ yrs required).")
    if semantic_pct >= 65:
        strengths.append(f"Strong contextual alignment with the job description ({semantic_pct}% semantic similarity).")
    if certs:
        strengths.append(f"Lists relevant certification(s): {', '.join(certs[:3])}.")
    if projects:
        strengths.append(f"Includes {len(projects)} documented project entry/entries.")
    if not strengths:
        strengths.append("Resume was successfully parsed; review extracted sections below for qualitative fit.")

    # Skill & Requirement Gaps
    skill_gaps: List[str] = []
    if missing:
        skill_gaps.append(f"Missing or unverified required skills: {', '.join(missing[:6])}.")
    if exp_years is not None and exp_years < job.min_experience:
        skill_gaps.append(f"Extracted experience ({exp_years} yrs) is below the {job.min_experience}-year target.")
    if edu_pct < 80 and job.required_education:
        skill_gaps.append(f"Education alignment ({edu_pct}%) relative to '{job.required_education}' needs verification.")

    # Suggested Interview Focus & Technical Topics
    interview_focus: List[str] = []
    technical_topics: List[str] = []

    for skill in matched[:3]:
        technical_topics.append(f"Hands-on depth and architecture decisions with {skill}")
    for skill in missing[:3]:
        interview_focus.append(f"Verify foundational knowledge or transferable experience in {skill}")
    if exp_years is None:
        interview_focus.append("Clarify total years of relevant production experience and role timelines")
    if projects:
        interview_focus.append("Walk through technical ownership, trade-offs, and measurable outcomes of listed projects")
    if not interview_focus:
        interview_focus.append("Assess system design, problem-solving approach, and team collaboration")

    unverified = list(entities.get("missing_or_uncertain") or [])
    if not soft_skills:
        unverified.append("Soft skills (not explicitly evidenced in extracted text)")

    return {
        "extracted_facts": {
            "candidate_summary": (
                f"{application.candidate_display_name} · Predicted profile: "
                f"{application.predicted_category or 'Unclassified'}."
            ),
            "experience_summary": (
                f"{exp_years} years estimated" if exp_years is not None else "Not explicitly quantified in resume"
            ),
            "previous_employment": employment[:5],
            "technical_skills": entities.get("skills") or [],
            "soft_skills_evidenced": soft_skills,
            "education_summary": edu_lines[:4] or edu_levels,
            "certifications": certs[:5],
            "relevant_achievements": projects[:4],
        },
        "ai_interpretations": {
            "overall_ats_score": application.ats_score,
            "skills_match_pct": skills_pct,
            "semantic_similarity_pct": semantic_pct,
            "experience_compatibility_pct": exp_pct,
            "education_compatibility_pct": edu_pct,
            "matched_requirements": matched,
            "missing_requirements": missing,
            "strengths": strengths,
            "skill_gaps": skill_gaps,
            "suggested_interview_focus": interview_focus,
            "technical_interview_topics": technical_topics,
            "resume_observations": application.suggestions or [],
        },
        "unverified_information": unverified,
    }
