"""Machine Learning resume classification and training pipeline."""
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.preprocessing import LabelEncoder
from sklearn.svm import LinearSVC

from ml.config import (
    BEST_CLASSIFIER_PATH,
    LABEL_ENCODER_PATH,
    MODELS_DIR,
    TFIDF_VECTORIZER_PATH,
    TRAINING_REPORT_PATH,
)
from ml.pipeline.model_registry import ModelRegistry
from ml.pipeline.preprocessor import preprocess_batch_for_ml, preprocess_for_ml

logger = logging.getLogger(__name__)

# Category heuristic mapping used ONLY when trained ML artifacts are unavailable
TAXONOMY_CATEGORY_HINTS = {
    "Python / Backend Developer": ["Python", "Django", "Flask", "FastAPI", "PostgreSQL", "REST API"],
    "Data Science & ML": ["Machine Learning", "Scikit-learn", "Pandas", "NumPy", "PyTorch", "TensorFlow", "NLP"],
    "Frontend Developer": ["JavaScript", "TypeScript", "React", "Angular", "Vue.js", "HTML5", "CSS3"],
    "Full-Stack Developer": ["JavaScript", "Python", "Node.js", "React", "Django", "SQL", "Docker"],
    "DevOps & Cloud Engineer": ["Docker", "Kubernetes", "AWS", "CI/CD", "Terraform", "Linux"],
    "Cybersecurity Analyst": ["Cybersecurity", "OWASP", "Penetration Testing", "Network Security", "SIEM"],
    "UI/UX Designer": ["UI/UX Design", "Figma", "Wireframing", "Prototyping", "Design Systems"],
    "QA / Test Engineer": ["pytest", "Selenium", "Playwright", "Cypress", "Test Automation"],
}


def classify_resume(text: str, extracted_skills: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Classify a resume using the trained Joblib ML model when available.
    If no trained model exists, returns a transparent fallback classification
    explicitly marked as untrained.
    """
    bundle = ModelRegistry.get_classifier_bundle()
    if bundle is not None:
        cleaned = preprocess_for_ml(text)
        vectorizer = bundle["vectorizer"]
        classifier = bundle["classifier"]
        label_encoder = bundle["label_encoder"]

        features = vectorizer.transform([cleaned])
        pred_idx = classifier.predict(features)[0]
        predicted_category = str(label_encoder.inverse_transform([pred_idx])[0])

        confidence = 0.0
        if hasattr(classifier, "predict_proba"):
            probs = classifier.predict_proba(features)[0]
            confidence = float(max(probs))
        elif hasattr(classifier, "decision_function"):
            import numpy as np

            scores = classifier.decision_function(features)
            if scores.ndim > 1:
                exp_scores = np.exp(scores[0] - np.max(scores[0]))
                probs = exp_scores / exp_scores.sum()
                confidence = float(np.max(probs))
            else:
                confidence = float(1.0 / (1.0 + np.exp(-abs(scores[0]))))

        return {
            "predicted_category": predicted_category,
            "category_confidence": round(confidence, 4),
            "model_status": "trained",
            "classification_source": "Trained ML Classifier (Joblib)",
        }

    # Fallback when no trained dataset/model is present
    skills_set = {s.lower() for s in (extracted_skills or [])}
    best_cat = "General Software / Unclassified (Model Training Pending)"
    best_overlap = 0

    for category, hint_skills in TAXONOMY_CATEGORY_HINTS.items():
        overlap = sum(1 for hs in hint_skills if hs.lower() in skills_set)
        if overlap > best_overlap:
            best_overlap = overlap
            best_cat = category

    confidence = round(min(0.65, 0.25 + 0.10 * best_overlap), 2) if best_overlap > 0 else 0.0
    return {
        "predicted_category": best_cat,
        "category_confidence": confidence,
        "model_status": "fallback_untrained",
        "classification_source": "Skill-Taxonomy Fallback (ML model training pending)",
    }


def train_resume_classifier(
    dataset_path: Path,
    text_column: str = "Resume_str",
    category_column: str = "Category",
    test_size: float = 0.2,
    random_state: int = 42,
) -> Dict[str, Any]:
    """
    Train and compare Logistic Regression, Linear SVM, Naive Bayes, and Random Forest
    on a resume dataset CSV, saving the best model and evaluation report.
    """
    df = pd.read_csv(dataset_path)
    if text_column not in df.columns or category_column not in df.columns:
        raise ValueError(
            f"Dataset must contain '{text_column}' and '{category_column}' columns. "
            f"Found: {list(df.columns)}"
        )

    df = df[[text_column, category_column]].dropna().drop_duplicates()
    df["cleaned_text"] = preprocess_batch_for_ml(df[text_column].astype(str).tolist())
    df = df[df["cleaned_text"].str.len() > 20]

    label_encoder = LabelEncoder()
    y = label_encoder.fit_transform(df[category_column].astype(str))

    X_train_text, X_test_text, y_train, y_test = train_test_split(
        df["cleaned_text"],
        y,
        test_size=test_size,
        random_state=random_state,
        stratify=y,
    )

    vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1, 2), sublinear_tf=True)
    X_train = vectorizer.fit_transform(X_train_text)
    X_test = vectorizer.transform(X_test_text)

    candidates = {
        "LogisticRegression": LogisticRegression(max_iter=1000, random_state=random_state),
        "LinearSVM": LinearSVC(random_state=random_state),
        "MultinomialNB": MultinomialNB(),
        "RandomForest": RandomForestClassifier(n_estimators=200, random_state=random_state, n_jobs=-1),
    }

    results: Dict[str, Any] = {}
    best_name = None
    best_model = None
    best_acc = -1.0

    for name, model in candidates.items():
        model.fit(X_train, y_train)
        preds = model.predict(X_test)
        acc = float(accuracy_score(y_test, preds))
        report = classification_report(
            y_test,
            preds,
            target_names=label_encoder.classes_,
            output_dict=True,
            zero_division=0,
        )
        cm = confusion_matrix(y_test, preds).tolist()
        results[name] = {
            "accuracy": round(acc, 4),
            "classification_report": report,
            "confusion_matrix": cm,
        }
        if acc > best_acc:
            best_acc = acc
            best_name = name
            best_model = model

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_model, BEST_CLASSIFIER_PATH)
    joblib.dump(vectorizer, TFIDF_VECTORIZER_PATH)
    joblib.dump(label_encoder, LABEL_ENCODER_PATH)

    summary = {
        "dataset": str(dataset_path),
        "total_samples": int(len(df)),
        "num_classes": int(len(label_encoder.classes_)),
        "classes": list(label_encoder.classes_),
        "best_model": best_name,
        "best_accuracy": round(best_acc, 4),
        "models": results,
    }
    with open(TRAINING_REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    ModelRegistry.reset_classifier_cache()
    return summary
