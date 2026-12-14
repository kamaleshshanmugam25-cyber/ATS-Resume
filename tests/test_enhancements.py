import io
import os
import tempfile
from datetime import date, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from docx import Document

from ai.services.profile_completion_service import compute_profile_completion
from apps.accounts.models import get_or_create_candidate_profile
from apps.applications.models import (
    Application,
    ApplicationNote,
    CandidateResume,
    Interview,
)
from apps.jobs.models import Job, SavedJob

User = get_user_model()


def make_docx_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(buf)
    return buf.getvalue()


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class EnhancementFeaturesTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.recruiter = User.objects.create_user(
            username="rec_enh",
            email="rec_enh@company.com",
            password="StrongPassword123!",
            first_name="Alice",
            last_name="Recruiter",
            role=User.Role.RECRUITER,
            company="Acme Corp",
        )
        self.other_recruiter = User.objects.create_user(
            username="rec_other",
            email="rec_other@company.com",
            password="StrongPassword123!",
            role=User.Role.RECRUITER,
        )
        self.cand1 = User.objects.create_user(
            username="cand_enh1",
            email="cand_enh1@example.com",
            password="StrongPassword123!",
            first_name="Bob",
            last_name="Builder",
            phone="555-0101",
            location="Remote",
            headline="Python Developer",
            role=User.Role.CANDIDATE,
        )
        self.cand2 = User.objects.create_user(
            username="cand_enh2",
            email="cand_enh2@example.com",
            password="StrongPassword123!",
            first_name="Carol",
            last_name="Coder",
            role=User.Role.CANDIDATE,
        )
        self.job = Job.objects.create(
            recruiter=self.recruiter,
            title="Python Backend Engineer",
            description="Build Django REST APIs with PostgreSQL and Docker.",
            required_skills=["Python", "Django", "PostgreSQL", "Docker"],
            preferred_skills=["Redis"],
            min_experience=2,
            required_education="Bachelor's",
            location="Remote",
            status=Job.Status.PUBLISHED,
        )
        self.draft_job = Job.objects.create(
            recruiter=self.recruiter,
            title="Secret Draft Role",
            description="Internal draft.",
            location="Remote",
            status=Job.Status.DRAFT,
        )

        self.docx_bytes = make_docx_bytes([
            "Bob Builder",
            "cand_enh1@example.com | 555-0101",
            "3 years of experience in Python, Django, PostgreSQL.",
            "Worked on REST APIs and backend services.",
            "Education: Bachelor's in Computer Science",
        ])
        self.app1 = Application.objects.create(
            job=self.job,
            candidate=self.cand1,
            resume=SimpleUploadedFile("bob.docx", self.docx_bytes),
            resume_snapshot_name="Bob Resume",
            ats_score=84.5,
            predicted_category="INFORMATION-TECHNOLOGY",
            matched_skills=["Python", "Django", "PostgreSQL"],
            missing_skills=["Docker"],
            score_breakdown={
                "skills": {"score": 75.0, "weight": 40, "weighted_contribution": 30.0},
                "semantic": {"score": 80.0, "weight": 30, "weighted_contribution": 24.0},
                "experience": {"score": 100.0, "weight": 15, "weighted_contribution": 15.0},
                "education": {"score": 100.0, "weight": 10, "weighted_contribution": 10.0},
                "completeness": {"score": 100.0, "weight": 5, "weighted_contribution": 5.0},
            },
            extracted_entities={
                "name": "Bob Builder",
                "email": "cand_enh1@example.com",
                "skills": ["Python", "Django", "PostgreSQL"],
                "experience_years": 3.0,
                "education_levels": ["Bachelor's"],
            },
            suggestions=["Add Docker experience if applicable."],
        )
        self.app2 = Application.objects.create(
            job=self.job,
            candidate=self.cand2,
            resume=SimpleUploadedFile("carol.docx", self.docx_bytes),
            ats_score=71.0,
            matched_skills=["Python", "Django"],
            missing_skills=["PostgreSQL", "Docker"],
            extracted_entities={"skills": ["Python", "Django"], "experience_years": 2.0},
        )

    def test_interview_scheduling_conflict_and_response(self):
        self.client.force_login(self.recruiter)
        resp = self.client.post(
            reverse("applications:schedule_interview", kwargs={"app_id": self.app1.pk}),
            {
                "interview_type": Interview.InterviewType.TECHNICAL,
                "interview_mode": Interview.InterviewMode.ONLINE,
                "scheduled_date": "2027-01-15",
                "start_time": "10:00",
                "end_time": "11:00",
                "location_or_link": "https://meet.example.com/123",
                "interviewer_name": "Alice Recruiter",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Interview.objects.count(), 1)
        iv = Interview.objects.first()

        # Overlapping slot should be rejected
        self.client.post(
            reverse("applications:schedule_interview", kwargs={"app_id": self.app2.pk}),
            {
                "interview_type": Interview.InterviewType.TECHNICAL,
                "interview_mode": Interview.InterviewMode.ONLINE,
                "scheduled_date": "2027-01-15",
                "start_time": "10:30",
                "end_time": "11:30",
                "location_or_link": "https://meet.example.com/456",
                "interviewer_name": "Alice Recruiter",
            },
        )
        self.assertEqual(Interview.objects.count(), 1)

        # Other recruiter cannot update interview
        self.client.force_login(self.other_recruiter)
        self.assertEqual(
            self.client.post(
                reverse("applications:update_interview", kwargs={"pk": iv.pk}),
                {"status": Interview.Status.CANCELLED},
            ).status_code,
            404,
        )

        # Candidate can accept interview
        self.client.force_login(self.cand1)
        self.client.post(
            reverse("applications:respond_interview", kwargs={"pk": iv.pk}),
            {"candidate_response": Interview.CandidateResponse.ACCEPTED},
        )
        iv.refresh_from_db()
        self.assertEqual(iv.status, Interview.Status.CONFIRMED)

    def test_candidate_comparison_and_advanced_filters(self):
        self.client.force_login(self.recruiter)
        comp_resp = self.client.get(
            reverse("applications:compare"),
            {"job": self.job.pk, "apps": [self.app1.pk, self.app2.pk]},
        )
        self.assertEqual(comp_resp.status_code, 200)
        self.assertContains(comp_resp, "Bob Builder")
        self.assertContains(comp_resp, "Carol Coder")

        # Advanced ORM filter
        rank_resp = self.client.get(
            reverse("applications:ranking"),
            {"min_score": "80", "skill": "PostgreSQL", "sort": "-ats_score"},
        )
        self.assertEqual(rank_resp.status_code, 200)
        self.assertContains(rank_resp, "Bob Builder")
        self.assertNotContains(rank_resp, "Carol Coder")

    def test_internal_notes_privacy_and_insights(self):
        ApplicationNote.objects.create(
            application=self.app1,
            author=self.recruiter,
            note="PRIVATE_RECRUITER_SECRET",
            is_visible_to_candidate=False,
        )
        ApplicationNote.objects.create(
            application=self.app1,
            author=self.recruiter,
            note="SHARED_FEEDBACK_VISIBLE",
            is_visible_to_candidate=True,
        )

        # Recruiter sees insights and both notes
        self.client.force_login(self.recruiter)
        rec_resp = self.client.get(reverse("applications:detail", kwargs={"pk": self.app1.pk}))
        self.assertContains(rec_resp, "AI Candidate Insights")
        self.assertContains(rec_resp, "PRIVATE_RECRUITER_SECRET")

        # Candidate sees ONLY shared feedback
        self.client.force_login(self.cand1)
        cand_resp = self.client.get(reverse("applications:detail", kwargs={"pk": self.app1.pk}))
        self.assertNotContains(cand_resp, "PRIVATE_RECRUITER_SECRET")
        self.assertContains(cand_resp, "SHARED_FEEDBACK_VISIBLE")

    def test_candidate_resume_library_security_and_snapshot(self):
        self.client.force_login(self.cand1)
        upload = SimpleUploadedFile("my_cv.docx", self.docx_bytes)
        resp = self.client.post(
            reverse("applications:resumes"),
            {"name": "Primary Backend CV", "file": upload, "is_default": True},
        )
        self.assertEqual(resp.status_code, 302)
        res_obj = CandidateResume.objects.get(candidate=self.cand1)
        self.assertTrue(res_obj.is_default)

        # Rename
        self.client.post(
            reverse("applications:rename_resume", kwargs={"pk": res_obj.pk}),
            {"name": "Renamed CV"},
        )
        res_obj.refresh_from_db()
        self.assertEqual(res_obj.name, "Renamed CV")

        # Candidate 2 cannot download Candidate 1's resume
        self.client.force_login(self.cand2)
        self.assertEqual(
            self.client.get(reverse("applications:download_candidate_resume", kwargs={"pk": res_obj.pk})).status_code,
            403,
        )

        # Candidate 1 deletes resume from library; historical Application remains intact
        self.client.force_login(self.cand1)
        self.client.post(reverse("applications:delete_resume", kwargs={"pk": res_obj.pk}))
        self.assertFalse(CandidateResume.objects.filter(pk=res_obj.pk).exists())
        self.assertTrue(Application.objects.filter(pk=self.app1.pk).exists())

    def test_saved_jobs_and_profile_completion(self):
        self.client.force_login(self.cand1)
        # Cannot save draft job
        self.assertEqual(
            self.client.post(reverse("jobs:toggle_save", kwargs={"pk": self.draft_job.pk})).status_code,
            404,
        )
        # Save published job twice toggles cleanly without duplicates
        self.client.post(reverse("jobs:toggle_save", kwargs={"pk": self.job.pk}))
        self.assertEqual(SavedJob.objects.filter(candidate=self.cand1, job=self.job).count(), 1)

        profile = get_or_create_candidate_profile(self.cand1)
        profile.no_work_experience = True
        profile.technical_skills = ["Python", "Django"]
        profile.save()
        report = compute_profile_completion(self.cand1, profile)
        self.assertGreater(report["percentage"], 30)

    @patch("ml.pipeline.model_registry.ModelRegistry.get_embedder", return_value=None)
    def test_recommendations_assistant_analyzer_and_tracker(self, _mock_embedder):
        self.client.force_login(self.cand1)
        res_obj = CandidateResume.objects.create(
            candidate=self.cand1,
            name="Analyzer CV",
            file=SimpleUploadedFile("analyzer.docx", self.docx_bytes),
            file_type="DOCX",
            file_size=len(self.docx_bytes),
            is_default=True,
        )
        # Recommendations
        rec_resp = self.client.get(reverse("jobs:recommendations"))
        self.assertEqual(rec_resp.status_code, 200)

        # Resume Assistant + DOCX download
        asst_resp = self.client.get(
            reverse("applications:resume_assistant"),
            {"resume": res_obj.pk, "job": self.job.pk},
        )
        self.assertEqual(asst_resp.status_code, 200)
        self.assertContains(asst_resp, "10-Category Quality Check")

        dl_resp = self.client.post(
            reverse("applications:resume_assistant"),
            {"title": "My Improved CV", "edited_content": "Developed Python Django APIs."},
        )
        self.assertEqual(dl_resp.status_code, 200)
        self.assertIn("wordprocessingml", dl_resp["Content-Type"])

        # Tracker & Withdraw
        tracker_resp = self.client.get(reverse("applications:tracker"))
        self.assertEqual(tracker_resp.status_code, 200)
        self.client.post(reverse("applications:withdraw", kwargs={"pk": self.app1.pk}))
        self.app1.refresh_from_db()
        self.assertEqual(self.app1.status, Application.Status.WITHDRAWN)

    def test_role_switcher(self):
        self.client.force_login(self.cand1)
        self.assertEqual(self.client.get(reverse("dashboard:recruiter")).status_code, 403)

        # Switch Candidate -> Recruiter
        resp = self.client.post(
            reverse("accounts:switch_role"),
            {"role": User.Role.RECRUITER},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.cand1.refresh_from_db()
        self.assertTrue(self.cand1.is_recruiter)
        self.assertEqual(self.client.get(reverse("dashboard:recruiter")).status_code, 200)

        # Switch back Recruiter -> Candidate
        self.client.post(reverse("accounts:switch_role"), {"role": User.Role.CANDIDATE})
        self.cand1.refresh_from_db()
        self.assertTrue(self.cand1.is_candidate)
        self.assertEqual(self.client.get(reverse("dashboard:recruiter")).status_code, 403)
