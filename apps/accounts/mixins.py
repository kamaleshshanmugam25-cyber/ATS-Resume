from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied


class RecruiterRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict view access strictly to authenticated Recruiters."""

    def test_func(self) -> bool:
        return self.request.user.is_authenticated and self.request.user.is_recruiter

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied("Recruiter access required.")
        return super().handle_no_permission()


class CandidateRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict view access strictly to authenticated Candidates."""

    def test_func(self) -> bool:
        return self.request.user.is_authenticated and self.request.user.is_candidate

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied("Candidate access required.")
        return super().handle_no_permission()
