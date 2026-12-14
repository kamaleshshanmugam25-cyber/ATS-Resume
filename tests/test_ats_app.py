import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from docx import Document

from apps.applications.models import Application, BulkResumeItem, BulkUploadBatch
from apps.jobs.models import Job
from ml.pipeline.batch_processor import process_bulk_batch

User = get_user_model()


def make_docx_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(buf)
    return buf.getvalue()


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class ATSWorkflowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.recruiter1 = User.objects.create_user(
            username="rec1",
            email="rec1@company.com",
            password="StrongPassword123!",
            first_name="Alice",
            last_name="Recruiter",
            role=User.Role.RECRUITER,
            company="Acme Corp",
        )
        self.recruiter2 = User.objects.create_user(
            username="rec2",
            email="rec2@other.com",
            password="StrongPassword123!",
            first_name="Bob",
            last_name="Other",
            role=User.Role.RECRUITER,
            company="Other Corp",
        )
        self.candidate1 = User.objects.create_user(
            username="cand1",
            email="cand1@example.com",
            password="StrongPassword123!",
            first_name="Charlie",
            last_name="Candidate",
            role=User.Role.CANDIDATE,
        )
        self.job = Job.objects.create(
            recruiter=self.recruiter1,
            title="Senior Python Engineer",
            description="Build Django APIs with PostgreSQL and Docker.",
            required_skills=["Python", "Django", "PostgreSQL", "Docker"],
            min_experience=3,
            required_education="Bachelor's",
            location="Remote",
            status=Job.Status.PUBLISHED,
        )

    def test_registration_and_login(self):
        resp = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newcand",
                "email": "newcand@example.com",
                "first_name": "New",
                "last_name": "User",
                "role": User.Role.CANDIDATE,
                "password1": "ComplexPass99!",
                "password2": "ComplexPass99!",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(User.objects.filter(username="newcand").exists())

    def test_role_permissions_and_unauthorized_access(self):
        # Candidate cannot access recruiter job creation or ranking
        self.client.force_login(self.candidate1)
        self.assertEqual(self.client.get(reverse("jobs:create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("applications:ranking")).status_code, 403)
        self.assertEqual(self.client.get(reverse("applications:bulk_upload")).status_code, 403)

        # Recruiter 2 cannot access Recruiter 1's job edit or applicants
        self.client.force_login(self.recruiter2)
        self.assertEqual(
            self.client.get(reverse("jobs:edit", kwargs={"pk": self.job.pk})).status_code,
            404,
        )

    def test_recruiter_job_creation(self):
        self.client.force_login(self.recruiter1)
        resp = self.client.post(
            reverse("jobs:create"),
            {
                "title": "ML Engineer",
                "location": "New York",
                "employment_type": Job.EmploymentType.FULL_TIME,
                "min_experience": 2,
                "required_education": "Master's",
                "salary_range": "$140k-$170k",
                "status": Job.Status.PUBLISHED,
                "description": "Train NLP and ML models in Python.",
                "required_skills_input": "Python, ML, Scikit-learn",
            },
        )
        self.assertEqual(resp.status_code, 302)
        created = Job.objects.get(title="ML Engineer")
        self.assertIn("Machine Learning", created.required_skills)

    @patch("ml.pipeline.model_registry.ModelRegistry.get_embedder", return_value=None)
    def test_candidate_apply_ranking_csv_and_pipeline(self, _mock_embedder):
        self.client.force_login(self.candidate1)
        docx_bytes = make_docx_bytes([
            "Charlie Candidate",
            "cand1@example.com | +1 555 111 2222",
            "4 years of experience building Python, Django, and PostgreSQL services.",
            "Education: Bachelor's in Computer Science",
        ])
        resume = SimpleUploadedFile(
            "charlie_resume.docx",
            docx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        resp = self.client.post(
            reverse("applications:apply", kwargs={"job_id": self.job.pk}),
            {"resume": resume},
        )
        self.assertEqual(resp.status_code, 302)
        app = Application.objects.get(job=self.job, candidate=self.candidate1)
        self.assertGreater(app.ats_score, 0)

        # Duplicate application prevented
        resume_dup = SimpleUploadedFile("charlie_resume2.docx", docx_bytes)
        self.client.post(reverse("applications:apply", kwargs={"job_id": self.job.pk}), {"resume": resume_dup})
        self.assertEqual(Application.objects.filter(job=self.job, candidate=self.candidate1).count(), 1)

        # Recruiter 2 cannot download candidate1's resume
        self.client.force_login(self.recruiter2)
        self.assertEqual(
            self.client.get(reverse("applications:download_resume", kwargs={"pk": app.pk})).status_code,
            403,
        )

        # Recruiter 1 can view ranking, export CSV, and update stage via pipeline AJAX
        self.client.force_login(self.recruiter1)
        rank_resp = self.client.get(reverse("applications:ranking"))
        self.assertEqual(rank_resp.status_code, 200)
        self.assertContains(rank_resp, "Charlie Candidate")

        csv_resp = self.client.get(reverse("applications:export_csv"))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp["Content-Type"])
        self.assertIn("Charlie Candidate", csv_resp.content.decode("utf-8"))

        ajax_resp = self.client.post(
            reverse("applications:update_status", kwargs={"pk": app.pk}),
            data=json.dumps({"status": Application.Status.SHORTLISTED}),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(ajax_resp.status_code, 200)
        app.refresh_from_db()
        self.assertEqual(app.status, Application.Status.SHORTLISTED)

    @patch("ml.pipeline.model_registry.ModelRegistry.get_embedder", return_value=None)
    @patch("apps.applications.views.launch_bulk_batch_async")
    def test_bulk_upload_duplicate_and_failed_handling(self, mock_launch, _mock_embedder):
        self.client.force_login(self.recruiter1)
        valid_bytes = make_docx_bytes([
            "Dana Bulk",
            "dana.bulk@example.com",
            "5 years of experience in Python, Django, Docker, PostgreSQL.",
            "Bachelor's in Software Engineering",
        ])
        valid_file = SimpleUploadedFile("dana.docx", valid_bytes)
        dup_file = SimpleUploadedFile("dana_copy.docx", valid_bytes)
        bad_file = SimpleUploadedFile("invalid.txt", b"plain text", content_type="text/plain")
        corrupt_pdf = SimpleUploadedFile("broken.pdf", b"%PDF-corrupt-no-text", content_type="application/pdf")

        resp = self.client.post(
            reverse("applications:bulk_upload"),
            {
                "job_id": self.job.id,
                "resumes": [valid_file, dup_file, bad_file, corrupt_pdf],
            },
        )
        self.assertEqual(resp.status_code, 200)
        batch_id = resp.json()["batch_id"]
        self.assertTrue(mock_launch.called)

        # Run batch processor synchronously for deterministic test verification
        process_bulk_batch(batch_id)

        batch = BulkUploadBatch.objects.get(id=batch_id)
        self.assertEqual(batch.total_files, 4)
        self.assertEqual(batch.successful_files, 1)
        self.assertEqual(batch.duplicate_files, 1)
        self.assertEqual(batch.failed_files, 2)
        self.assertEqual(batch.status, BulkUploadBatch.Status.PARTIAL)
        self.assertEqual(
            batch.items.filter(processing_status=BulkResumeItem.ProcessingStatus.COMPLETED).count(),
            1,
        )
