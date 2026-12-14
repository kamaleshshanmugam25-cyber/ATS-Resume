import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from docx import Document

from ml.pipeline.classifier import classify_resume
from ml.pipeline.duplicate_detector import compute_sha256_bytes, compute_sha256_file
from ml.pipeline.entities import extract_entities, extract_skills, normalize_skill_list
from ml.pipeline.extractor import ResumeExtractionError, extract_resume_text
from ml.pipeline.matcher import compute_tfidf_similarity, match_resume_to_job
from ml.pipeline.scorer import calculate_ats_score


def create_sample_docx(path: Path, paragraphs: list[str]) -> Path:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    doc.save(str(path))
    return path


class MLPipelineTests(TestCase):
    def test_docx_extraction_and_entities(self):
        with tempfile.TemporaryDirectory() as tmp:
            docx_path = Path(tmp) / "john_doe.docx"
            create_sample_docx(
                docx_path,
                [
                    "Johnathan Doe",
                    "Email: john.doe@example.com | Phone: +1-555-234-5678",
                    "Summary: Backend engineer with 4 years of experience in Python, Django, Postgre, and ML.",
                    "Education",
                    "Bachelor's in Computer Science",
                    "Projects",
                    "Built an enterprise REST API with Docker and AWS",
                ],
            )
            text = extract_resume_text(docx_path)
            self.assertIn("Django", text)

            entities = extract_entities(text)
            self.assertEqual(entities["email"], "john.doe@example.com")
            self.assertIsNotNone(entities["phone"])
            self.assertEqual(entities["experience_years"], 4.0)
            self.assertIn("Python", entities["skills"])
            self.assertIn("Django", entities["skills"])
            self.assertIn("PostgreSQL", entities["skills"])
            self.assertIn("Machine Learning", entities["skills"])

    def test_invalid_resume_raises_extraction_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_pdf = Path(tmp) / "corrupt.pdf"
            bad_pdf.write_bytes(b"not a valid pdf")
            with self.assertRaises(ResumeExtractionError):
                extract_resume_text(bad_pdf)

    def test_skill_aliases_normalization(self):
        normalized = normalize_skill_list(["js", "ml", "ai", "postgre", "drf"])
        self.assertEqual(
            normalized,
            [
                "JavaScript",
                "Machine Learning",
                "Artificial Intelligence",
                "PostgreSQL",
                "Django REST Framework",
            ],
        )

    def test_skills_extraction_from_text(self):
        skills, by_cat = extract_skills("Proficient in JS, Python, Postgre, Docker, and AI.")
        self.assertIn("JavaScript", skills)
        self.assertIn("Python", skills)
        self.assertIn("PostgreSQL", skills)
        self.assertIn("Docker", skills)
        self.assertIn("Artificial Intelligence", skills)
        self.assertIn("Programming Languages", by_cat)

    def test_classifier_fallback_marks_untrained(self):
        with patch("ml.pipeline.model_registry.ModelRegistry.get_classifier_bundle", return_value=None):
            res = classify_resume("Python Django PostgreSQL developer", ["Python", "Django", "PostgreSQL"])
            self.assertEqual(res["model_status"], "fallback_untrained")
            self.assertIn("Python", res["predicted_category"])

    def test_tfidf_and_explainable_ats_scoring(self):
        resume_text = (
            "Jane Smith\njane@example.com\n5 years of experience\n"
            "Skills: Python, Django, PostgreSQL, Docker\n"
            "Education: Bachelor's in Computer Science"
        )
        entities = extract_entities(resume_text)
        classification = {
            "predicted_category": "Python / Backend Developer",
            "category_confidence": 0.85,
            "model_status": "fallback_untrained",
            "classification_source": "Skill-Taxonomy Fallback",
        }
        with patch("ml.pipeline.model_registry.ModelRegistry.get_embedder", return_value=None):
            match_data = match_resume_to_job(
                resume_text=resume_text,
                entities=entities,
                job_description="Looking for a Python Django backend engineer with PostgreSQL and AWS experience.",
                required_skills=["Python", "Django", "PostgreSQL", "AWS"],
                min_experience=3,
                required_education="Bachelor's",
            )
        self.assertGreater(compute_tfidf_similarity(resume_text, "Python Django PostgreSQL"), 0.0)
        scored = calculate_ats_score(entities, classification, match_data)
        self.assertGreaterEqual(scored["ats_score"], 0.0)
        self.assertLessEqual(scored["ats_score"], 100.0)
        self.assertIn("AWS", scored["missing_skills"])
        self.assertIn("Python", scored["matched_skills"])
        self.assertEqual(len(scored["suggestions"]), 3)
        self.assertIn("skills", scored["score_breakdown"])

    def test_sha256_duplicate_detector(self):
        content = b"identical-resume-content"
        h1 = compute_sha256_bytes(content)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "r.bin"
            p.write_bytes(content)
            h2 = compute_sha256_file(p)
        self.assertEqual(h1, h2)
