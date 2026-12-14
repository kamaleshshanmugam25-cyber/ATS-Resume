"""NLP entity and skill extraction from resume text."""
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from spacy.matcher import PhraseMatcher

from ml.pipeline.model_registry import ModelRegistry

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_REGEX = re.compile(
    r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{3,4}"
)
EXPERIENCE_REGEX = re.compile(
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp|working)",
    re.IGNORECASE,
)
YEAR_RANGE_REGEX = re.compile(
    r"\b(19\d{2}|20\d{2})\s*[-–—to]+\s*(present|current|now|19\d{2}|20\d{2})\b",
    re.IGNORECASE,
)

EDUCATION_PATTERNS = [
    ("PhD", re.compile(r"\b(?:ph\.?d|doctorate|doctor of philosophy)\b", re.I)),
    ("Master's", re.compile(r"\b(?:m\.?sc?|m\.?tech|m\.?e\.?|mba|master(?:'s)?|ms in|ma in)\b", re.I)),
    ("Bachelor's", re.compile(r"\b(?:b\.?sc?|b\.?tech|b\.?e\.?|bca|bba|bachelor(?:'s)?|bs in|ba in)\b", re.I)),
    ("Associate / Diploma", re.compile(r"\b(?:associate|diploma|polytechnic)\b", re.I)),
]

_phrase_matcher_cache = None


def _build_skill_lookup() -> Tuple[Dict[str, str], Dict[str, str]]:
    """Return (lower_term -> canonical_skill, canonical_skill -> category)."""
    db = ModelRegistry.get_skills_db()
    term_to_canonical: Dict[str, str] = {}
    skill_to_category: Dict[str, str] = {}

    for category, skills in db.get("categories", {}).items():
        for skill in skills:
            term_to_canonical[skill.lower()] = skill
            skill_to_category[skill] = category

    for alias, canonical in db.get("aliases", {}).items():
        term_to_canonical[alias.lower()] = canonical

    return term_to_canonical, skill_to_category


def _get_phrase_matcher() -> Tuple[PhraseMatcher, Dict[str, str], Dict[str, str]]:
    global _phrase_matcher_cache
    if _phrase_matcher_cache is None:
        nlp = ModelRegistry.get_spacy()
        term_to_canonical, skill_to_category = _build_skill_lookup()
        matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
        patterns = [nlp.make_doc(term) for term in term_to_canonical.keys()]
        matcher.add("SKILLS", patterns)
        _phrase_matcher_cache = (matcher, term_to_canonical, skill_to_category)
    return _phrase_matcher_cache


def extract_skills(text: str) -> Tuple[List[str], Dict[str, List[str]]]:
    """Extract canonicalized technical skills and group them by category."""
    if not text:
        return [], {}

    matcher, term_to_canonical, skill_to_category = _get_phrase_matcher()
    nlp = ModelRegistry.get_spacy()
    doc = nlp(text[:150000])

    found_canonical = set()
    for _, start, end in matcher(doc):
        span_text = doc[start:end].text.lower().strip()
        if span_text in term_to_canonical:
            found_canonical.add(term_to_canonical[span_text])

    # Regex fallback for short/symbol skills like C++, C#, .NET, SQL, R
    for term, canonical in term_to_canonical.items():
        if len(term) <= 3 or any(ch in term for ch in ["+", "#", "."]):
            pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
            if pattern.search(text):
                found_canonical.add(canonical)

    sorted_skills = sorted(found_canonical)
    by_category: Dict[str, List[str]] = {}
    for skill in sorted_skills:
        cat = skill_to_category.get(skill, "Other")
        by_category.setdefault(cat, []).append(skill)

    return sorted_skills, by_category


def normalize_skill_list(skills: List[str]) -> List[str]:
    """Normalize a list of skill strings using the skills_db alias table."""
    term_to_canonical, _ = _build_skill_lookup()
    normalized = []
    seen = set()
    for s in skills:
        cleaned = s.strip()
        if not cleaned:
            continue
        canonical = term_to_canonical.get(cleaned.lower(), cleaned)
        key = canonical.lower()
        if key not in seen:
            seen.add(key)
            normalized.append(canonical)
    return normalized


def _extract_name(text: str) -> Optional[str]:
    nlp = ModelRegistry.get_spacy()
    top_lines = [line.strip() for line in text.splitlines()[:12] if line.strip()]
    top_block = "\n".join(top_lines)

    if nlp.has_pipe("ner"):
        doc = nlp(top_block)
        for ent in doc.ents:
            if ent.label_ == "PERSON" and 2 <= len(ent.text.split()) <= 4:
                return ent.text.strip()

    # Heuristic fallback: first line that looks like a person's name (2-4 capitalized words, no digits/@)
    for line in top_lines[:5]:
        if any(ch.isdigit() for ch in line) or "@" in line or "resume" in line.lower():
            continue
        words = line.split()
        if 2 <= len(words) <= 4 and all(w[0].isupper() for w in words if w.isalpha()):
            return line
    return None


def _extract_section_lines(text: str, headers: List[str], max_items: int = 6) -> List[str]:
    lines = [line.strip() for line in text.splitlines()]
    captured = []
    in_section = False
    stop_headers = {
        "experience", "work experience", "employment", "education", "skills",
        "technical skills", "projects", "certifications", "certificates",
        "summary", "objective", "awards", "publications", "languages",
    }

    for line in lines:
        lower = line.lower().rstrip(":")
        if not line:
            continue
        if any(lower == h or lower.startswith(h + " ") for h in headers) and len(line) < 50:
            in_section = True
            continue
        if in_section:
            if lower in stop_headers and len(line) < 40:
                break
            captured.append(line.lstrip("•-* "))
            if len(captured) >= max_items:
                break
    return captured


def _estimate_experience_years(text: str) -> Optional[float]:
    explicit_matches = [float(m.group(1)) for m in EXPERIENCE_REGEX.finditer(text)]
    if explicit_matches:
        return round(min(max(explicit_matches), 45.0), 1)

    current_year = datetime.now().year
    ranges = YEAR_RANGE_REGEX.findall(text)
    if not ranges:
        return None

    total_years = 0
    for start_str, end_str in ranges:
        start_y = int(start_str)
        end_y = current_year if end_str.lower() in ("present", "current", "now") else int(end_str)
        if 1970 <= start_y <= end_y <= current_year + 1:
            total_years += max(0, end_y - start_y)

    return float(min(total_years, 45)) if total_years > 0 else None


def extract_entities(text: str) -> Dict[str, Any]:
    """Extract structured candidate information and flag uncertain/missing fields."""
    email_match = EMAIL_REGEX.search(text)
    phone_match = PHONE_REGEX.search(text)
    name = _extract_name(text)
    skills, skills_by_category = extract_skills(text)
    experience_years = _estimate_experience_years(text)

    education_levels = []
    for level_name, pattern in EDUCATION_PATTERNS:
        if pattern.search(text):
            education_levels.append(level_name)

    education_lines = _extract_section_lines(text, ["education", "academic background"])
    certifications = _extract_section_lines(text, ["certifications", "certificates", "licenses"])
    projects = _extract_section_lines(text, ["projects", "key projects", "personal projects"])
    previous_employment = _extract_section_lines(
        text, ["experience", "work experience", "employment history", "professional experience"]
    )

    missing_or_uncertain = []
    if not name:
        missing_or_uncertain.append("Candidate name")
    if not email_match:
        missing_or_uncertain.append("Email address")
    if not phone_match:
        missing_or_uncertain.append("Phone number")
    if experience_years is None:
        missing_or_uncertain.append("Years of experience")
    if not education_levels and not education_lines:
        missing_or_uncertain.append("Education history")
    if not skills:
        missing_or_uncertain.append("Technical skills")

    return {
        "name": name,
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0).strip() if phone_match else None,
        "skills": skills,
        "skills_by_category": skills_by_category,
        "education_levels": education_levels,
        "education": education_lines,
        "experience_years": experience_years,
        "certifications": certifications,
        "projects": projects,
        "previous_employment": previous_employment,
        "missing_or_uncertain": missing_or_uncertain,
    }
