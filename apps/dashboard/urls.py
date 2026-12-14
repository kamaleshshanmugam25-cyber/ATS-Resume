from django.urls import path
from apps.dashboard import views

app_name = "dashboard"

urlpatterns = [
    path("", views.DashboardHomeView.as_view(), name="home"),
    path("recruiter/", views.RecruiterDashboardView.as_view(), name="recruiter"),
    path("candidate/", views.CandidateDashboardView.as_view(), name="candidate"),
]
