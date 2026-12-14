"""Thread-safe lazy model registry for spaCy, SentenceTransformers, and Joblib classifiers."""
import json
import logging
import threading
from typing import Any, Dict, Optional

import joblib

from ml.config import (
    BEST_CLASSIFIER_PATH,
    EMBEDDING_MODEL_NAME,
    LABEL_ENCODER_PATH,
    SKILLS_DB_PATH,
    SPACY_MODEL_NAME,
    TFIDF_VECTORIZER_PATH,
)

logger = logging.getLogger(__name__)


class ModelRegistry:
    """Singleton registry for heavy NLP/ML models with graceful fallbacks."""

    _lock = threading.Lock()
    _spacy_nlp = None
    _embedder = None
    _embedder_failed = False
    _classifier_bundle: Optional[Dict[str, Any]] = None
    _skills_db: Optional[Dict[str, Any]] = None

    @classmethod
    def get_skills_db(cls) -> Dict[str, Any]:
        if cls._skills_db is None:
            with cls._lock:
                if cls._skills_db is None:
                    with open(SKILLS_DB_PATH, "r", encoding="utf-8") as f:
                        cls._skills_db = json.load(f)
        return cls._skills_db

    @classmethod
    def get_spacy(cls):
        if cls._spacy_nlp is None:
            with cls._lock:
                if cls._spacy_nlp is None:
                    import spacy

                    try:
                        cls._spacy_nlp = spacy.load(SPACY_MODEL_NAME)
                    except OSError:
                        logger.warning(
                            "spaCy model '%s' not found; falling back to spacy.blank('en').",
                            SPACY_MODEL_NAME,
                        )
                        cls._spacy_nlp = spacy.blank("en")
        return cls._spacy_nlp

    @classmethod
    def get_embedder(cls):
        if cls._embedder is None and not cls._embedder_failed:
            with cls._lock:
                if cls._embedder is None and not cls._embedder_failed:
                    try:
                        from sentence_transformers import SentenceTransformer

                        cls._embedder = SentenceTransformer(EMBEDDING_MODEL_NAME)
                    except Exception as exc:
                        logger.warning(
                            "Could not load SentenceTransformer '%s': %s. Using TF-IDF semantic fallback.",
                            EMBEDDING_MODEL_NAME,
                            exc,
                        )
                        cls._embedder_failed = True
        return cls._embedder

    @classmethod
    def get_classifier_bundle(cls) -> Optional[Dict[str, Any]]:
        if cls._classifier_bundle is None:
            with cls._lock:
                if cls._classifier_bundle is None:
                    if (
                        BEST_CLASSIFIER_PATH.exists()
                        and TFIDF_VECTORIZER_PATH.exists()
                        and LABEL_ENCODER_PATH.exists()
                    ):
                        try:
                            cls._classifier_bundle = {
                                "classifier": joblib.load(BEST_CLASSIFIER_PATH),
                                "vectorizer": joblib.load(TFIDF_VECTORIZER_PATH),
                                "label_encoder": joblib.load(LABEL_ENCODER_PATH),
                            }
                        except Exception as exc:
                            logger.error("Failed to load classifier artifacts: %s", exc)
                            cls._classifier_bundle = None
        return cls._classifier_bundle

    @classmethod
    def reset_classifier_cache(cls) -> None:
        with cls._lock:
            cls._classifier_bundle = None
