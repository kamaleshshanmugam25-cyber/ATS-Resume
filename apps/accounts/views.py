from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView

from ai.services.profile_completion_service import compute_profile_completion
from apps.accounts.forms import (
    CandidateProfileForm,
    CustomAuthenticationForm,
    UserProfileForm,
    UserRegistrationForm,
)
from apps.accounts.models import User, get_or_create_candidate_profile


class RegisterView(CreateView):
    model = User
    form_class = UserRegistrationForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("dashboard:home")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(
            self.request,
            f"Welcome to TalentPulse ATS, {self.object.full_name}!",
        )
        return response


class CustomLoginView(LoginView):
    form_class = CustomAuthenticationForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("accounts:login")


class ProfileView(LoginRequiredMixin, View):
    """Unified profile management for Recruiters and Candidates (with completion tracker)."""

    template_name = "accounts/profile.html"

    def get(self, request):
        user = request.user
        form = UserProfileForm(instance=user)
        candidate_form = None
        completion = None
        if user.is_candidate:
            profile = get_or_create_candidate_profile(user)
            candidate_form = CandidateProfileForm(instance=profile)
            completion = compute_profile_completion(user, profile)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "candidate_form": candidate_form,
                "completion": completion,
            },
        )


class SwitchRoleView(LoginRequiredMixin, View):
    """Switch active portal role between Recruiter and Candidate."""

    def post(self, request):
        target = request.POST.get("role", "").strip().lower()
        if target not in (User.Role.RECRUITER, User.Role.CANDIDATE):
            target = (
                User.Role.CANDIDATE
                if request.user.is_recruiter
                else User.Role.RECRUITER
            )

        if request.user.role != target:
            request.user.role = target
            request.user.save(update_fields=["role"])
            if target == User.Role.CANDIDATE:
                get_or_create_candidate_profile(request.user)
            messages.success(
                request,
                f"Switched active portal to {request.user.get_role_display()}.",
            )
        return redirect("dashboard:home")

    def post(self, request):
        user = request.user
        form = UserProfileForm(request.POST, request.FILES, instance=user)
        candidate_form = None
        completion = None

        if user.is_candidate:
            profile = get_or_create_candidate_profile(user)
            candidate_form = CandidateProfileForm(request.POST, instance=profile)
            if form.is_valid() and candidate_form.is_valid():
                form.save()
                candidate_form.save()
                compute_profile_completion(user, profile)
                messages.success(request, "Profile and candidate details updated.")
                return redirect("accounts:profile")
            completion = compute_profile_completion(user, profile)
        else:
            if form.is_valid():
                form.save()
                messages.success(request, "Profile updated successfully.")
                return redirect("accounts:profile")

        return render(
            request,
            self.template_name,
            {
                "form": form,
                "candidate_form": candidate_form,
                "completion": completion,
            },
        )


class SwitchRoleView(LoginRequiredMixin, View):
    """Switch active portal role between Recruiter and Candidate."""

    def post(self, request):
        target = request.POST.get("role", "").strip().lower()
        if target not in (User.Role.RECRUITER, User.Role.CANDIDATE):
            target = (
                User.Role.CANDIDATE
                if request.user.is_recruiter
                else User.Role.RECRUITER
            )

        if request.user.role != target:
            request.user.role = target
            request.user.save(update_fields=["role"])
            if target == User.Role.CANDIDATE:
                get_or_create_candidate_profile(request.user)
            messages.success(
                request,
                f"Switched active portal to {request.user.get_role_display()}.",
            )
        return redirect("dashboard:home")
