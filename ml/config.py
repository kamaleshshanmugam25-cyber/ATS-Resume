"""Configuration for ML, NLP, and ATS scoring pipeline."""
import os
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
BASE_DIR = ML_DIR.parent

SKILLS_DB_PATH = ML_DIR / "skills_db.json"
MODELS_DIR = ML_DIR / "models"
DATA_RAW_DIR = ML_DIR / "data" / "raw"
DATA_PROCESSED_DIR = ML_DIR / "data" / "processed"

BEST_CLASSIFIER_PATH = MODELS_DIR / "best_classifier.joblib"
TFIDF_VECTORIZER_PATH = MODELS_DIR / "tfidf_vectorizer.joblib"
LABEL_ENCODER_PATH = MODELS_DIR / "label_encoder.joblib"
TRAINING_REPORT_PATH = MODELS_DIR / "training_report.json"

EMBEDDING_MODEL_NAME = os.environ.get(
    "EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2"
)
SPACY_MODEL_NAME = os.environ.get("SPACY_MODEL_NAME", "en_core_web_sm")

# Explainable ATS Scoring Weights (must sum to 1.0)
SCORING_WEIGHTS = {
    "skills": 0.40,
    "semantic": 0.30,
    "experience": 0.15,
    "education": 0.10,
    "completeness": 0.05,
}
