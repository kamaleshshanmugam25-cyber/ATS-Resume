"""Text preprocessing and lemmatization utilities."""
import re
from ml.pipeline.model_registry import ModelRegistry


def clean_text(text: str) -> str:
    """Normalize whitespace and strip non-printable control cfharacters."""
    if not text:
        return ""
    text = text.replace("\x00", " ")
    text = re.sub(r"[\r\t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def _normalize_raw_text(text: str) -> str:
    """Lowercase and strip URLs, emails, and punctuation noise."""
    if not text:
        return ""
    cleaned = text.lower()
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", cleaned)
    cleaned = re.sub(r"\S+@\S+", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9+#.\s-]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:100000]


def _lemmatize_doc(doc) -> str:
    tokens = []
    for token in doc:
        if token.is_stop or token.is_space or len(token.text) <= 1:
            continue
        lemma = token.lemma_.strip() if token.lemma_ else token.text
        tokens.append(lemma or token.text)
    return " ".join(tokens)


def preprocess_for_ml(text: str) -> str:
    """Lowercase, remove URLs/emails/punctuation noise, and lemmatize for ML models."""
    normalized = _normalize_raw_text(text)
    if not normalized:
        return ""

    nlp = ModelRegistry.get_spacy()
    disabled = [p for p in ("parser", "ner") if p in nlp.pipe_names]
    with nlp.select_pipes(disable=disabled):
        doc = nlp(normalized)
    return _lemmatize_doc(doc)


def preprocess_batch_for_ml(texts: list[str], batch_size: int = 64) -> list[str]:
    """Batch-preprocess and lemmatize texts efficiently via spaCy nlp.pipe."""
    normalized = [_normalize_raw_text(t) for t in texts]
    nlp = ModelRegistry.get_spacy()
    disabled = [p for p in ("parser", "ner") if p in nlp.pipe_names]
    results = []
    for doc in nlp.pipe(normalized, disable=disabled, batch_size=batch_size):
        results.append(_lemmatize_doc(doc))
    return results
