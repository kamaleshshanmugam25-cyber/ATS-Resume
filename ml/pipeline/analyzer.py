"""End-to-end single-resume analysis orchestrator."""
from pathlib import Path
from typing import Any, Dict, List, Union

from ml.pipeline.classifier import classify_resume
from ml.pipeline.entities import extract_entities
from ml.pipeline.extractor import extract_resume_text
from ml.pipeline.matcher import match_resume_to_job
from ml.pipeline.preprocessor import clean_text
from ml.pipeline.scorer import calculate_ats_score


def analyze_resume(
    file_path: Union[str, Path],
    job_description: str,
    required_skills: List[str],
    min_experience: int = 0,
    required_education: str = "",
) -> Dict[str, Any]:
    """
    Run full NLP extraction, ML classification, semantic matching,
    and explainable ATS scoring for a resume against a job.
    """
    raw_text = extract_resume_text(file_path)
    cleaned_text = clean_text(raw_text)
    entities = extract_entities(cleaned_text)
    classification = classify_resume(cleaned_text, entities.get("skills", []))
    match_data = match_resume_to_job(
        resume_text=cleaned_text,
        entities=entities,
        job_description=job_description,
        required_skills=required_skills,
        min_experience=min_experience,
        required_education=required_education,
    )
    scoring = calculate_ats_score(entities, classification, match_data)

    return {
        **scoring,
        "extracted_entities": entities,
        "text_length": len(cleaned_text),
    }
