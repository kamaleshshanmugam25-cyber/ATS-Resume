"""Semantic, TF-IDF, skill, experience, and education matching."""
import re
from typing import Any, Dict, List, Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ml.pipeline.entities import normalize_skill_list
from ml.pipeline.model_registry import ModelRegistry

EDUCATION_RANK = {
    "associate / diploma": 1,
    "associate": 1,
    "diploma": 1,
    "bachelor's": 2,
    "bachelor": 2,
    "bs": 2,
    "ba": 2,
    "b.tech": 2,
    "master's": 3,
    "master": 3,
    "ms": 3,
    "m.tech": 3,
    "mba": 3,
    "phd": 4,
    "doctorate": 4,
}


def compute_tfidf_similarity(resume_text: str, job_text: str) -> float:
    """Compute cosine similarity between TF-IDF vectors of resume and job description."""
    if not resume_text.strip() or not job_text.strip():
        return 0.0
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform([resume_text, job_text])
        sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
        return max(0.0, min(1.0, sim))
    except ValueError:
        return 0.0


def compute_semantic_similarity(resume_text: str, job_text: str) -> Tuple[float, str]:
    """
    Compute semantic cosine similarity using all-MiniLM-L6-v2.
    Falls back to TF-IDF similarity if SentenceTransformer is unavailable.
    """
    embedder = ModelRegistry.get_embedder()
    if embedder is not None:
        embeddings = embedder.encode(
            [resume_text[:4000], job_text[:4000]],
            normalize_embeddings=True,
        )
        sim = float(cosine_similarity([embeddings[0]], [embeddings[1]])[0][0])
        return max(0.0, min(1.0, sim)), "sentence-transformers/all-MiniLM-L6-v2"

    return compute_tfidf_similarity(resume_text, job_text), "tfidf_fallback"


def match_skills(
    candidate_skills: List[str], required_skills: List[str]
) -> Tuple[float, List[str], List[str]]:
    """Compare canonicalized candidate skills against job required skills."""
    req_norm = normalize_skill_list(required_skills)
    cand_norm = normalize_skill_list(candidate_skills)
    cand_lower = {s.lower(): s for s in cand_norm}

    if not req_norm:
        return 1.0 if cand_norm else 0.5, cand_norm, []

    matched = []
    missing = []
    for req in req_norm:
        if req.lower() in cand_lower:
            matched.append(req)
        else:
            missing.append(req)

    score = len(matched) / len(req_norm)
    return round(score, 4), matched, missing


def match_experience(
    candidate_years: Optional[float], min_required_years: int
) -> float:
    """Score candidate experience against job minimum years requirement."""
    if min_required_years <= 0:
        return 1.0
    if candidate_years is None:
        return 0.3  # Neutral-low partial score when experience is not explicitly stated
    if candidate_years >= min_required_years:
        return 1.0
    return round(max(0.0, candidate_years / min_required_years), 4)


def _parse_required_education_rank(required_education: str) -> int:
    if not required_education:
        return 0
    lower = required_education.lower()
    best = 0
    for key, rank in EDUCATION_RANK.items():
        if re.search(r"\b" + re.escape(key) + r"\b", lower):
            best = max(best, rank)
    return best


def match_education(
    candidate_levels: List[str], required_education: str
) -> float:
    """Score candidate education against job education requirement."""
    req_rank = _parse_required_education_rank(required_education)
    if req_rank == 0:
        return 1.0 if candidate_levels else 0.6

    cand_rank = 0
    for level in candidate_levels:
        cand_rank = max(cand_rank, EDUCATION_RANK.get(level.lower(), 0))

    if cand_rank == 0:
        return 0.25
    if cand_rank >= req_rank:
        return 1.0
    return round(cand_rank / req_rank, 4)


def match_resume_to_job(
    resume_text: str,
    entities: Dict[str, Any],
    job_description: str,
    required_skills: List[str],
    min_experience: int,
    required_education: str,
) -> Dict[str, Any]:
    """Run all 5 matching dimensions and return normalized scores + details."""
    job_full_text = f"{job_description}\nRequired Skills: {', '.join(required_skills)}"

    tfidf_sim = compute_tfidf_similarity(resume_text, job_full_text)
    semantic_sim, semantic_engine = compute_semantic_similarity(resume_text, job_full_text)
    skill_score, matched_skills, missing_skills = match_skills(
        entities.get("skills", []), required_skills
    )
    experience_score = match_experience(entities.get("experience_years"), min_experience)
    education_score = match_education(
        entities.get("education_levels", []), required_education
    )

    return {
        "tfidf_similarity": round(tfidf_sim, 4),
        "semantic_similarity": round(semantic_sim, 4),
        "semantic_engine": semantic_engine,
        "skill_score": skill_score,
        "experience_score": experience_score,
        "education_score": education_score,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
    }
