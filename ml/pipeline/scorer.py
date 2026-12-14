"""Explainable ATS scoring and actionable candidate improvement suggestions."""
from typing import Any, Dict, List

from ml.config import SCORING_WEIGHTS


def compute_completeness_score(entities: Dict[str, Any]) -> float:
    """Compute resume completeness (0.0 - 1.0) based on non-protected professional sections."""
    checks = [
        bool(entities.get("name")),
        bool(entities.get("email")),
        bool(entities.get("phone")),
        bool(entities.get("skills")),
        entities.get("experience_years") is not None or bool(entities.get("previous_employment")),
        bool(entities.get("education_levels") or entities.get("education")),
    ]
    return round(sum(1 for c in checks if c) / len(checks), 4)


def generate_suggestions(
    matched_skills: List[str],
    missing_skills: List[str],
    match_data: Dict[str, Any],
    entities: Dict[str, Any],
) -> List[str]:
    """Generate three actionable, explainable suggestions for the candidate/recruiter."""
    suggestions: List[str] = []

    if missing_skills:
        top_missing = ", ".join(missing_skills[:5])
        suggestions.append(
            f"Add or highlight experience with missing required skills: {top_missing}."
        )

    if match_data["semantic_similarity"] < 0.55:
        suggestions.append(
            "Align resume summary and project descriptions more closely with the role's core responsibilities and domain terminology."
        )

    if match_data["experience_score"] < 0.8:
        suggestions.append(
            "Clarify total years of relevant experience with explicit start and end dates for each role."
        )

    missing_fields = entities.get("missing_or_uncertain", [])
    if missing_fields and len(suggestions) < 3:
        suggestions.append(
            f"Ensure key resume sections are clearly formatted and extractable ({', '.join(missing_fields[:3])})."
        )

    if not entities.get("projects") and len(suggestions) < 3:
        suggestions.append(
            "Include measurable project outcomes and technical stack details to strengthen contextual matching."
        )

    if not entities.get("certifications") and len(suggestions) < 3:
        suggestions.append(
            "List relevant industry certifications or specialized coursework if applicable."
        )

    while len(suggestions) < 3:
        suggestions.append(
            "Quantify achievements in previous roles (e.g., latency reductions, delivery metrics, or scale)."
        )

    return suggestions[:3]


def calculate_ats_score(
    entities: Dict[str, Any],
    classification: Dict[str, Any],
    match_data: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Calculate explainable ATS Score (0-100):
    100 * (0.40*Skill + 0.30*Semantic + 0.15*Experience + 0.10*Education + 0.05*Completeness)
    """
    completeness_score = compute_completeness_score(entities)
    skill_score = match_data["skill_score"]
    semantic_score = match_data["semantic_similarity"]
    experience_score = match_data["experience_score"]
    education_score = match_data["education_score"]

    weighted_sum = (
        SCORING_WEIGHTS["skills"] * skill_score
        + SCORING_WEIGHTS["semantic"] * semantic_score
        + SCORING_WEIGHTS["experience"] * experience_score
        + SCORING_WEIGHTS["education"] * education_score
        + SCORING_WEIGHTS["completeness"] * completeness_score
    )
    ats_score = round(max(0.0, min(100.0, 100.0 * weighted_sum)), 1)

    suggestions = generate_suggestions(
        match_data["matched_skills"],
        match_data["missing_skills"],
        match_data,
        entities,
    )

    score_breakdown = {
        "skills": {
            "score": round(skill_score * 100, 1),
            "weight": int(SCORING_WEIGHTS["skills"] * 100),
            "weighted_contribution": round(100 * SCORING_WEIGHTS["skills"] * skill_score, 1),
        },
        "semantic": {
            "score": round(semantic_score * 100, 1),
            "weight": int(SCORING_WEIGHTS["semantic"] * 100),
            "weighted_contribution": round(100 * SCORING_WEIGHTS["semantic"] * semantic_score, 1),
            "tfidf_similarity": round(match_data["tfidf_similarity"] * 100, 1),
            "engine": match_data["semantic_engine"],
        },
        "experience": {
            "score": round(experience_score * 100, 1),
            "weight": int(SCORING_WEIGHTS["experience"] * 100),
            "weighted_contribution": round(100 * SCORING_WEIGHTS["experience"] * experience_score, 1),
        },
        "education": {
            "score": round(education_score * 100, 1),
            "weight": int(SCORING_WEIGHTS["education"] * 100),
            "weighted_contribution": round(100 * SCORING_WEIGHTS["education"] * education_score, 1),
        },
        "completeness": {
            "score": round(completeness_score * 100, 1),
            "weight": int(SCORING_WEIGHTS["completeness"] * 100),
            "weighted_contribution": round(100 * SCORING_WEIGHTS["completeness"] * completeness_score, 1),
        },
        "model_status": classification.get("model_status", "fallback_untrained"),
        "classification_source": classification.get("classification_source", ""),
    }

    return {
        "ats_score": ats_score,
        "predicted_category": classification["predicted_category"],
        "category_confidence": classification["category_confidence"],
        "matched_skills": match_data["matched_skills"],
        "missing_skills": match_data["missing_skills"],
        "score_breakdown": score_breakdown,
        "suggestions": suggestions,
    }
