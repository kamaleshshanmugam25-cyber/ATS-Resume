from django.urls import path
from apps.jobs import views

app_name = "jobs"

urlpatterns = [
    path("", views.JobListView.as_view(), name="list"),
    path("create/", views.JobCreateView.as_view(), name="create"),
    path("saved/", views.SavedJobsListView.as_view(), name="saved_list"),
    path("recommendations/", views.JobRecommendationsView.as_view(), name="recommendations"),
    path("recommendations/<int:pk>/hide/", views.HideRecommendationView.as_view(), name="hide_recommendation"),
    path("<int:pk>/", views.JobDetailView.as_view(), name="detail"),
    path("<int:pk>/save/", views.ToggleSavedJobView.as_view(), name="toggle_save"),
    path("<int:pk>/edit/", views.JobUpdateView.as_view(), name="edit"),
    path("<int:pk>/delete/", views.JobDeleteView.as_view(), name="delete"),
    path("<int:pk>/status/", views.JobToggleStatusView.as_view(), name="toggle_status"),
]
