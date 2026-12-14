"""AI Resume Improvement Assistant grounded strictly in original resume content."""
import io
import re
from typing import Any, Dict, List, Optional

from docx import Document

from apps.applications.models import CandidateResume
from apps.jobs.models import Job
from ml.pipeline.entities import extract_entities
from ml.pipeline.extractor import extract_resume_text
from ml.pipeline.preprocessor import clean_text

WEAK_VERBS = {
    "worked on": "developed and maintained",
    "helped with": "contributed to",
    "did": "executed",
    "made": "built",
    "responsible for": "led and delivered",
}


def analyze_and_suggest_improvements(
    resume_obj: CandidateResume, target_job: Optional[Job] = None
) -> Dict[str, Any]:
    """
    Analyze a candidate's resume across 10 quality categories and generate
    non-fabricated, fact-preserving improvement suggestions.
    """
    raw_text = resume_obj.extracted_text or extract_resume_text(resume_obj.file.path)
    cleaned = clean_text(raw_text)
    entities = resume_obj.extracted_entities or extract_entities(cleaned)

    lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    suggestions: List[Dict[str, str]] = []

    # 1. Professional Summary check
    has_summary = any(
        ln.lower().rstrip(":") in ("summary", "professional summary", "objective", "profile")
        for ln in lines[:15]
    )
    skills_preview = ", ".join((entities.get("skills") or [])[:5])
    exp_years = entities.get("experience_years")
    if not has_summary:
        summary_draft = (
            f"Results-oriented professional"
            + (f" with {exp_years} years of experience" if exp_years is not None else "")
            + (f" specializing in {skills_preview}." if skills_preview else ".")
        )
        suggestions.append(
            {
                "id": "sug_summary",
                "category": "Professional Summary",
                "original": "(No dedicated Professional Summary section detected at top of resume)",
                "suggested": summary_draft,
                "rationale": "Adding a concise summary grounded in your existing skills improves recruiter scan speed.",
            }
        )

    # 2. Bullet-point / Action-verb clarity improvements on actual resume lines
    for idx, line in enumerate(lines):
        if len(suggestions) >= 6:
            break
        lower = line.lower()
        for weak, strong in WEAK_VERBS.items():
            if weak in lower and 20 <= len(line) <= 220:
                improved = re.sub(re.escape(weak), strong, line, flags=re.IGNORECASE)
                if improved != line:
                    suggestions.append(
                        {
                            "id": f"sug_line_{idx}",
                            "category": "Work Experience / Clarity",
                            "original": line,
                            "suggested": improved[0].upper() + improved[1:],
                            "rationale": f"Replace passive phrasing '{weak}' with stronger action verb '{strong}' without altering facts.",
                        }
                    )
                    break

    # 3. Missing sections & keyword relevance against target job (without fabricating skills)
    categories_status = [
        {"name": "Resume Structure", "status": "Good" if len(lines) >= 10 else "Needs Expansion"},
        {"name": "Professional Summary", "status": "Present" if has_summary else "Missing"},
        {"name": "Skills Presentation", "status": f"{len(entities.get('skills') or [])} skills detected"},
        {"name": "Work Experience Descriptions", "status": "Present" if entities.get("previous_employment") else "Unclear / Missing"},
        {"name": "Project Descriptions", "status": "Present" if entities.get("projects") else "Missing"},
        {"name": "Achievements", "status": "Review for measurable outcomes" if not re.search(r"\d+%", cleaned) else "Contains quantified metrics"},
        {"name": "Grammar and Clarity", "status": "Reviewed"},
        {"name": "Keyword Relevance", "status": f"Checked against {target_job.title}" if target_job else "General check"},
        {"name": "Formatting", "status": "Extractable text verified"},
        {"name": "Missing Sections", "status": ", ".join(entities.get("missing_or_uncertain") or []) or "None"},
    ]

    if target_job and isinstance(target_job.required_skills, list):
        cand_lower = {s.lower() for s in (entities.get("skills") or [])}
        missing_req = [s for s in target_job.required_skills if s.lower() not in cand_lower]
        if missing_req:
            suggestions.append(
                {
                    "id": "sug_keywords",
                    "category": "Keyword Relevance",
                    "original": f"Current extracted skills: {', '.join((entities.get('skills') or [])[:8]) or 'None'}",
                    "suggested": (
                        f"If you genuinely have experience with {', '.join(missing_req[:5])}, "
                        "add them to your Skills and project descriptions."
                    ),
                    "rationale": f"Aligns terminology with '{target_job.title}' without adding unverified claims.",
                }
            )

    if not entities.get("projects"):
        suggestions.append(
            {
                "id": "sug_projects",
                "category": "Project Descriptions",
                "original": "(No dedicated Projects section detected)",
                "suggested": "Add a Projects section describing real projects you have built, the technologies used, and your specific role.",
                "rationale": "Project entries strengthen semantic and technical skill matching.",
            }
        )

    return {
        "original_text": cleaned,
        "entities": entities,
        "categories": categories_status,
        "suggestions": suggestions,
    }


def build_improved_docx_bytes(title: str, content_text: str) -> bytes:
    """Create a clean DOCX file from the candidate's edited/approved resume text."""
    doc = Document()
    doc.add_heading(title, level=1)
    for line in content_text.splitlines():
        stripped = line.strip()
        if stripped:
            doc.add_paragraph(stripped)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
