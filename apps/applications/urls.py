from django.urls import path
from apps.applications import views, views_candidate_tools, views_interviews

app_name = "applications"

urlpatterns = [
    path("", views.ApplicationListView.as_view(), name="list"),
    path("apply/<int:job_id>/", views.ApplyToJobView.as_view(), name="apply"),
    path("tracker/", views_candidate_tools.ApplicationTrackerView.as_view(), name="tracker"),
    path("<int:pk>/withdraw/", views_candidate_tools.WithdrawApplicationView.as_view(), name="withdraw"),
    path("<int:pk>/", views.ApplicationDetailView.as_view(), name="detail"),
    path("<int:pk>/resume/", views.DownloadResumeView.as_view(), name="download_resume"),
    path("<int:pk>/status/", views.UpdateApplicationStatusView.as_view(), name="update_status"),
    path("<int:pk>/notes/", views.AddApplicationNoteView.as_view(), name="add_note"),
    path("ranking/", views.CandidateRankingView.as_view(), name="ranking"),
    path("ranking/recalculate/", views.RecalculateMissingScoresView.as_view(), name="recalculate_scores"),
    path("ranking/export/", views.ExportRankingCSVView.as_view(), name="export_csv"),
    path("compare/", views.CandidateComparisonView.as_view(), name="compare"),
    path("pipeline/", views.PipelineBoardView.as_view(), name="pipeline"),
    path("bulk/", views.BulkUploadView.as_view(), name="bulk_upload"),
    path("bulk/<int:pk>/", views.BulkBatchDetailView.as_view(), name="bulk_detail"),
    path("bulk/<int:pk>/status/", views.BulkBatchStatusAPIView.as_view(), name="bulk_status_api"),
    # Interview Scheduling
    path("interviews/", views_interviews.InterviewListView.as_view(), name="interviews"),
    path("<int:app_id>/interviews/schedule/", views_interviews.ScheduleInterviewView.as_view(), name="schedule_interview"),
    path("interviews/<int:pk>/update/", views_interviews.UpdateInterviewView.as_view(), name="update_interview"),
    path("interviews/<int:pk>/respond/", views_interviews.RespondInterviewView.as_view(), name="respond_interview"),
    # Candidate Resume Management & AI Tools
    path("resumes/", views_candidate_tools.ResumeLibraryView.as_view(), name="resumes"),
    path("resumes/<int:pk>/rename/", views_candidate_tools.RenameCandidateResumeView.as_view(), name="rename_resume"),
    path("resumes/<int:pk>/default/", views_candidate_tools.SetDefaultCandidateResumeView.as_view(), name="set_default_resume"),
    path("resumes/<int:pk>/delete/", views_candidate_tools.DeleteCandidateResumeView.as_view(), name="delete_resume"),
    path("resumes/<int:pk>/download/", views_candidate_tools.DownloadCandidateResumeView.as_view(), name="download_candidate_resume"),
    path("resume-assistant/", views_candidate_tools.ResumeImprovementAssistantView.as_view(), name="resume_assistant"),
]
