from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeDoneView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme

from accounts.forms import (
    AccountProfileForm,
    HireTrackPasswordChangeForm,
    HireTrackPasswordResetForm,
    HireTrackSetPasswordForm,
    LoginForm,
    SignupForm,
)


def signup_view(request):
    """Register a Candidate or Recruiter account and initialize role profile."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                if user.is_candidate:
                    # Local import keeps accounts independent until core models migrate.
                    from core.models import CandidateProfile

                    CandidateProfile.objects.create(user=user, phone=user.phone)

            login(request, user)
            if user.is_recruiter:
                messages.info(
                    request,
                    'Account created. Complete your company profile to post jobs.',
                )
                return redirect('core:company_create')

            messages.success(request, 'Account created. Complete your profile to start applying.')
            return redirect('dashboard')
    else:
        initial_role = request.GET.get('role', '').upper()
        initial = {}
        if initial_role in {'CANDIDATE', 'RECRUITER'}:
            initial['role'] = initial_role
        form = SignupForm(initial=initial)

    return render(request, 'accounts/signup.html', {'form': form})


class HireTrackLoginView(LoginView):
    """Log in users and validate any `next` redirect target."""

    template_name = 'accounts/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        next_url = self.request.POST.get('next') or self.request.GET.get('next')
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            return next_url
        return super().get_success_url()


class HireTrackLogoutView(LogoutView):
    """POST-only logout view (Django 5 rejects GET automatically)."""

    next_page = reverse_lazy('core:home')


@login_required
def profile_view(request):
    """Update basic account details (name, email, phone)."""
    if request.method == 'POST':
        form = AccountProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Account details updated.')
            return redirect('accounts:profile')
    else:
        form = AccountProfileForm(instance=request.user)

    return render(request, 'accounts/profile.html', {'form': form})


class HireTrackPasswordChangeView(PasswordChangeView):
    template_name = 'accounts/password_change.html'
    form_class = HireTrackPasswordChangeForm
    success_url = reverse_lazy('accounts:password_change_done')


class HireTrackPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = 'accounts/password_change_done.html'


class HireTrackPasswordResetView(PasswordResetView):
    template_name = 'accounts/password_reset.html'
    email_template_name = 'accounts/password_reset_email.txt'
    subject_template_name = 'accounts/password_reset_subject.txt'
    form_class = HireTrackPasswordResetForm
    success_url = reverse_lazy('accounts:password_reset_done')


class HireTrackPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class HireTrackPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    form_class = HireTrackSetPasswordForm
    success_url = reverse_lazy('accounts:password_reset_complete')


class HireTrackPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'


@login_required
def dashboard_redirect_view(request):
    """Route authenticated users to their role-specific workspace."""
    user = request.user
    if user.is_platform_admin:
        return redirect('core:admin_dashboard')
    if user.is_recruiter:
        if not hasattr(user, 'company'):
            messages.info(request, 'Create your company profile before posting jobs.')
            return redirect('core:company_create')
        return redirect('core:recruiter_dashboard')
    return redirect('core:candidate_applications')
