import csv
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, ProtectedError, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User
from core.forms import (
    ApplicationForm,
    CandidateProfileForm,
    CompanyForm,
    InterviewSlotForm,
    JobPostForm,
    RecruiterNoteForm,
    ResumeUploadForm,
)
from core.models import (
    Application,
    CandidateProfile,
    Company,
    InterviewSlot,
    JobPost,
    Resume,
    SavedJob,
)
from core.services import (
    apply_to_job,
    change_application_status,
    create_resume,
    get_admin_stats,
    get_recruiter_stats,
    schedule_interview,
)


def _get_candidate_profile(user):
    profile, _ = CandidateProfile.objects.get_or_create(user=user)
    return profile


def _safe_redirect(request, fallback_name, **fallback_kwargs):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback_name, **fallback_kwargs)


def _csv_safe(value):
    text = '' if value is None else str(value)
    if text and text[0] in ('=', '+', '-', '@'):
        return f"'{text}"
    return text


# --- Public & Utility Views ---


def home_view(request):
    """Landing page with live platform counts and the latest open jobs."""
    today = timezone.localdate()
    open_jobs_qs = JobPost.objects.filter(
        status=JobPost.Status.OPEN,
        deadline__gte=today,
    ).select_related('company')

    context = {
        'open_jobs_count': open_jobs_qs.count(),
        'companies_count': Company.objects.count(),
        'applications_count': Application.objects.count(),
        'latest_jobs': open_jobs_qs[:6],
    }
    return render(request, 'core/home.html', context)


def job_list_view(request):
    """Search and filter open, non-expired jobs with query-preserving pagination."""
    today = timezone.localdate()
    jobs_qs = JobPost.objects.filter(
        status=JobPost.Status.OPEN,
        deadline__gte=today,
    ).select_related('company')

    q = request.GET.get('q', '').strip()
    location = request.GET.get('location', '').strip()
    job_type = request.GET.get('job_type', '').strip()
    work_mode = request.GET.get('work_mode', '').strip()
    experience_level = request.GET.get('experience_level', '').strip()
    min_salary = request.GET.get('min_salary', '').strip()
    posted_within = request.GET.get('posted_within', '').strip()
    sort = request.GET.get('sort', 'newest').strip() or 'newest'

    if q:
        jobs_qs = jobs_qs.filter(
            Q(title__icontains=q)
            | Q(company__name__icontains=q)
            | Q(skills_required__icontains=q)
            | Q(description__icontains=q)
        )
    if location:
        jobs_qs = jobs_qs.filter(location__icontains=location)
    if job_type and job_type in JobPost.JobType.values:
        jobs_qs = jobs_qs.filter(job_type=job_type)
    if work_mode and work_mode in JobPost.WorkMode.values:
        jobs_qs = jobs_qs.filter(work_mode=work_mode)
    if experience_level and experience_level in JobPost.ExperienceLevel.values:
        jobs_qs = jobs_qs.filter(experience_level=experience_level)
    if min_salary.isdigit():
        salary_val = int(min_salary)
        jobs_qs = jobs_qs.filter(Q(salary_max__gte=salary_val) | Q(salary_min__gte=salary_val))
    if posted_within in ('7', '30'):
        since = timezone.now() - timedelta(days=int(posted_within))
        jobs_qs = jobs_qs.filter(created_at__gte=since)

    sort_map = {
        'newest': ('-created_at',),
        'deadline': ('deadline', '-created_at'),
        'salary': ('-salary_max', '-salary_min', '-created_at'),
    }
    jobs_qs = jobs_qs.order_by(*sort_map.get(sort, ('-created_at',)))

    paginator = Paginator(jobs_qs, 9)
    page_obj = paginator.get_page(request.GET.get('page'))

    saved_job_ids = set()
    if request.user.is_authenticated and request.user.is_candidate:
        job_ids = [job.id for job in page_obj.object_list]
        if job_ids:
            saved_job_ids = set(
                SavedJob.objects.filter(
                    candidate__user=request.user,
                    job_id__in=job_ids,
                ).values_list('job_id', flat=True)
            )

    active_filters = []
    if q:
        active_filters.append(('q', f'Keyword: {q}'))
    if location:
        active_filters.append(('location', f'Location: {location}'))
    if job_type and job_type in JobPost.JobType.values:
        active_filters.append(('job_type', f'Type: {JobPost.JobType(job_type).label}'))
    if work_mode and work_mode in JobPost.WorkMode.values:
        active_filters.append(('work_mode', f'Mode: {JobPost.WorkMode(work_mode).label}'))
    if experience_level and experience_level in JobPost.ExperienceLevel.values:
        active_filters.append(
            ('experience_level', f'Level: {JobPost.ExperienceLevel(experience_level).label}')
        )
    if min_salary.isdigit():
        active_filters.append(('min_salary', f'Min salary: {int(min_salary):,}'))
    if posted_within in ('7', '30'):
        active_filters.append(('posted_within', f'Last {posted_within} days'))

    context = {
        'page_obj': page_obj,
        'result_count': paginator.count,
        'saved_job_ids': saved_job_ids,
        'active_filters': active_filters,
        'filters': {
            'q': q,
            'location': location,
            'job_type': job_type,
            'work_mode': work_mode,
            'experience_level': experience_level,
            'min_salary': min_salary,
            'posted_within': posted_within,
            'sort': sort,
        },
        'job_types': JobPost.JobType.choices,
        'work_modes': JobPost.WorkMode.choices,
        'experience_levels': JobPost.ExperienceLevel.choices,
    }
    return render(request, 'core/job_list.html', context)


def job_detail_view(request, slug):
    """Show job details; hide draft/closed jobs from non-owners."""
    job = get_object_or_404(JobPost.objects.select_related('company'), slug=slug)
    is_owner = (
        request.user.is_authenticated
        and request.user.is_recruiter
        and job.company.owner_id == request.user.pk
    )
    if not job.is_open and not (
        is_owner or (request.user.is_authenticated and request.user.is_platform_admin)
    ):
        raise Http404('Job not found.')

    existing_application = None
    is_saved = False
    if request.user.is_authenticated and request.user.is_candidate:
        profile = _get_candidate_profile(request.user)
        existing_application = Application.objects.filter(job=job, candidate=profile).first()
        is_saved = SavedJob.objects.filter(candidate=profile, job=job).exists()

    return render(
        request,
        'core/job_detail.html',
        {
            'job': job,
            'is_owner': is_owner,
            'existing_application': existing_application,
            'is_saved': is_saved,
        },
    )


def company_list_view(request):
    """Browse companies with counts of currently open jobs."""
    today = timezone.localdate()
    companies = Company.objects.annotate(
        open_jobs_count=Count(
            'jobs',
            filter=Q(jobs__status=JobPost.Status.OPEN, jobs__deadline__gte=today),
        )
    ).order_by('-is_verified', 'name')
    paginator = Paginator(companies, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'core/company_list.html', {'page_obj': page_obj})


def company_detail_view(request, slug):
    """Display a company profile and its open positions."""
    today = timezone.localdate()
    company = get_object_or_404(Company, slug=slug)
    open_jobs = company.jobs.filter(
        status=JobPost.Status.OPEN,
        deadline__gte=today,
    ).select_related('company')
    paginator = Paginator(open_jobs, 9)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'core/company_detail.html',
        {'company': company, 'page_obj': page_obj},
    )


def healthz_view(request):
    """Lightweight health check endpoint for Render."""
    return HttpResponse('ok', content_type='text/plain')


def error_403_view(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def error_404_view(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def error_500_view(request):
    return render(request, 'errors/500.html', status=500)


# --- Candidate Views ---


@role_required(User.Role.CANDIDATE)
def candidate_profile_view(request):
    """Edit candidate career profile and display completeness score."""
    profile = _get_candidate_profile(request.user)
    if request.method == 'POST':
        form = CandidateProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Candidate profile saved.')
            return redirect('core:candidate_profile')
    else:
        form = CandidateProfileForm(instance=profile)

    return render(
        request,
        'core/candidate_profile.html',
        {'form': form, 'profile': profile},
    )


@role_required(User.Role.CANDIDATE)
def candidate_resumes_view(request):
    """List candidate resumes (without binary data) and handle PDF upload."""
    profile = _get_candidate_profile(request.user)
    if request.method == 'POST':
        form = ResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                resume = create_resume(profile, form.cleaned_data['file'])
                messages.success(request, f'Uploaded {resume.filename}.')
                return redirect('core:candidate_resumes')
            except ValidationError as exc:
                form.add_error('file', exc)
    else:
        form = ResumeUploadForm()

    resumes = profile.resumes.defer('data')
    return render(
        request,
        'core/candidate_resumes.html',
        {'form': form, 'resumes': resumes, 'profile': profile},
    )


@role_required(User.Role.CANDIDATE)
@require_POST
def resume_make_current_view(request, pk):
    """Set one of the candidate's resumes as their default resume."""
    profile = _get_candidate_profile(request.user)
    resume = get_object_or_404(Resume.objects.defer('data'), pk=pk, profile=profile)
    profile.current_resume = resume
    profile.save(update_fields=['current_resume', 'updated_at'])
    messages.success(request, f'{resume.filename} is now your default resume.')
    return redirect('core:candidate_resumes')


@role_required(User.Role.CANDIDATE)
@require_POST
def resume_delete_view(request, pk):
    """Delete a resume unless it is referenced by an existing application."""
    profile = _get_candidate_profile(request.user)
    resume = get_object_or_404(Resume.objects.defer('data'), pk=pk, profile=profile)
    try:
        filename = resume.filename
        resume.delete()
        messages.success(request, f'Deleted {filename}.')
    except ProtectedError:
        messages.error(
            request,
            'This resume is attached to an existing application and cannot be deleted.',
        )
    return redirect('core:candidate_resumes')


@role_required(User.Role.CANDIDATE)
def job_apply_view(request, slug):
    """Submit an application for an open job using a resume from the library."""
    profile = _get_candidate_profile(request.user)
    job = get_object_or_404(JobPost.objects.select_related('company'), slug=slug)

    existing = Application.objects.filter(job=job, candidate=profile).first()
    if existing:
        messages.info(request, 'You have already applied to this job.')
        return redirect('core:candidate_application_detail', pk=existing.pk)

    if not job.is_open:
        messages.error(request, 'Applications are closed for this job.')
        return redirect('core:job_detail', slug=job.slug)

    if not profile.resumes.exists():
        messages.info(request, 'Upload a PDF resume before applying to jobs.')
        return redirect('core:candidate_resumes')

    if request.method == 'POST':
        form = ApplicationForm(request.POST, profile=profile)
        if form.is_valid():
            try:
                application = apply_to_job(
                    profile,
                    job,
                    form.cleaned_data['resume'],
                    form.cleaned_data['cover_letter'],
                )
                messages.success(request, 'Your application was sent.')
                return redirect('core:candidate_application_detail', pk=application.pk)
            except ValidationError as exc:
                messages.error(request, exc.message)
    else:
        form = ApplicationForm(profile=profile)

    return render(request, 'core/job_apply.html', {'form': form, 'job': job})


@role_required(User.Role.CANDIDATE)
@require_POST
def job_save_toggle_view(request, slug):
    """Toggle a job in the candidate's saved jobs list."""
    profile = _get_candidate_profile(request.user)
    job = get_object_or_404(JobPost, slug=slug, status=JobPost.Status.OPEN)
    saved = SavedJob.objects.filter(candidate=profile, job=job).first()
    if saved:
        saved.delete()
        messages.info(request, 'Removed job from saved list.')
    else:
        SavedJob.objects.create(candidate=profile, job=job)
        messages.success(request, 'Job saved.')
    return _safe_redirect(request, 'core:job_detail', slug=job.slug)


@role_required(User.Role.CANDIDATE)
def candidate_saved_jobs_view(request):
    """Display the candidate's saved jobs."""
    profile = _get_candidate_profile(request.user)
    saved_qs = profile.saved_jobs.select_related('job', 'job__company')
    paginator = Paginator(saved_qs, 9)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'core/candidate_saved_jobs.html', {'page_obj': page_obj})


@role_required(User.Role.CANDIDATE)
def candidate_applications_view(request):
    """List the candidate's applications with optional status filtering."""
    profile = _get_candidate_profile(request.user)
    status_filter = request.GET.get('status', '').strip()
    apps_qs = (
        profile.applications.select_related('job', 'job__company', 'resume')
        .defer('resume__data')
    )
    if status_filter and status_filter in Application.Status.values:
        apps_qs = apps_qs.filter(status=status_filter)

    paginator = Paginator(apps_qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'core/candidate_applications.html',
        {
            'page_obj': page_obj,
            'status_filter': status_filter,
            'status_choices': Application.Status.choices,
            'profile': profile,
        },
    )


@role_required(User.Role.CANDIDATE)
def candidate_application_detail_view(request, pk):
    """View application details, status timeline, and scheduled interviews."""
    profile = _get_candidate_profile(request.user)
    application = get_object_or_404(
        Application.objects.select_related('job', 'job__company', 'resume').defer('resume__data'),
        pk=pk,
        candidate=profile,
    )
    history = application.history.select_related('changed_by')
    interviews = application.interviews.all()
    return render(
        request,
        'core/candidate_application_detail.html',
        {
            'application': application,
            'history': history,
            'interviews': interviews,
        },
    )


@role_required(User.Role.CANDIDATE)
@require_POST
def candidate_application_withdraw_view(request, pk):
    """Withdraw an application if it is still in APPLIED status."""
    profile = _get_candidate_profile(request.user)
    application = get_object_or_404(Application, pk=pk, candidate=profile)
    if application.status != Application.Status.APPLIED:
        messages.error(request, 'Only applications in Applied status can be withdrawn.')
        return redirect('core:candidate_application_detail', pk=application.pk)

    job_title = application.job.title
    application.delete()
    messages.success(request, f'Withdrew your application for {job_title}.')
    return redirect('core:candidate_applications')


@role_required(User.Role.CANDIDATE)
@require_POST
def candidate_interview_confirm_view(request, pk):
    """Allow a candidate to confirm attendance on a scheduled interview slot."""
    profile = _get_candidate_profile(request.user)
    slot = get_object_or_404(
        InterviewSlot,
        pk=pk,
        application__candidate=profile,
        status=InterviewSlot.Status.SCHEDULED,
    )
    slot.candidate_confirmed = True
    slot.save(update_fields=['candidate_confirmed'])
    messages.success(request, 'Interview attendance confirmed.')
    return redirect('core:candidate_application_detail', pk=slot.application_id)


# --- Recruiter Views ---


def _require_company_or_redirect(request):
    company = Company.objects.filter(owner=request.user).first()
    if company is None:
        messages.info(request, 'Create your company profile before managing jobs.')
        return None
    return company


@role_required(User.Role.RECRUITER)
def company_create_view(request):
    """Create the recruiter's company profile."""
    existing = Company.objects.filter(owner=request.user).first()
    if existing:
        return redirect('core:company_edit')

    if request.method == 'POST':
        form = CompanyForm(request.POST)
        if form.is_valid():
            company = form.save(commit=False)
            company.owner = request.user
            company.save()
            messages.success(request, f'{company.name} profile created.')
            return redirect('core:recruiter_dashboard')
    else:
        form = CompanyForm()

    return render(
        request,
        'core/company_form.html',
        {'form': form, 'is_edit': False},
    )


@role_required(User.Role.RECRUITER)
def company_edit_view(request):
    """Edit the recruiter's existing company profile."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    if request.method == 'POST':
        form = CompanyForm(request.POST, instance=company)
        if form.is_valid():
            form.save()
            messages.success(request, 'Company profile updated.')
            return redirect('core:company_edit')
    else:
        form = CompanyForm(instance=company)

    return render(
        request,
        'core/company_form.html',
        {'form': form, 'is_edit': True, 'company': company},
    )


@role_required(User.Role.RECRUITER)
def recruiter_dashboard_view(request):
    """Recruiter analytics dashboard with status charts, recent applicants, and interviews."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    stats = get_recruiter_stats(company)
    recent_applications = (
        Application.objects.filter(job__company=company)
        .select_related('job', 'candidate__user')
        .order_by('-applied_at')[:5]
    )
    upcoming_interviews = (
        InterviewSlot.objects.filter(
            application__job__company=company,
            status=InterviewSlot.Status.SCHEDULED,
            starts_at__gte=timezone.now(),
        )
        .select_related('application__job', 'application__candidate__user')
        .order_by('starts_at')[:5]
    )
    chart_data = {
        'status_labels': [Application.Status(s).label for s in stats['applications_by_status']],
        'status_counts': list(stats['applications_by_status'].values()),
        'trend_labels': [item['date'] for item in stats['applications_last_30_days']],
        'trend_counts': [item['count'] for item in stats['applications_last_30_days']],
    }
    return render(
        request,
        'core/recruiter_dashboard.html',
        {
            'company': company,
            'stats': stats,
            'recent_applications': recent_applications,
            'upcoming_interviews': upcoming_interviews,
            'chart_data': chart_data,
        },
    )


@role_required(User.Role.RECRUITER)
def recruiter_jobs_view(request):
    """List the recruiter's own job listings with applicant counts and status filter."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    status_filter = request.GET.get('status', '').strip()
    jobs_qs = company.jobs.annotate(applicant_count=Count('applications')).order_by('-created_at')
    if status_filter and status_filter in JobPost.Status.values:
        jobs_qs = jobs_qs.filter(status=status_filter)

    paginator = Paginator(jobs_qs, 10)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'core/recruiter_jobs.html',
        {
            'company': company,
            'page_obj': page_obj,
            'status_filter': status_filter,
            'status_choices': JobPost.Status.choices,
        },
    )


@role_required(User.Role.RECRUITER)
def recruiter_job_create_view(request):
    """Create a new job listing under the recruiter's company."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    if request.method == 'POST':
        form = JobPostForm(request.POST)
        if form.is_valid():
            job = form.save(commit=False)
            job.company = company
            job.save()
            messages.success(request, f'Job "{job.title}" saved.')
            return redirect('core:recruiter_jobs')
    else:
        form = JobPostForm()

    return render(
        request,
        'core/recruiter_job_form.html',
        {'form': form, 'is_edit': False, 'company': company},
    )


@role_required(User.Role.RECRUITER)
def recruiter_job_edit_view(request, pk):
    """Edit an existing job listing owned by the recruiter's company."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    job = get_object_or_404(JobPost, pk=pk, company=company)
    if request.method == 'POST':
        form = JobPostForm(request.POST, instance=job)
        if form.is_valid():
            form.save()
            messages.success(request, f'Updated "{job.title}".')
            return redirect('core:recruiter_jobs')
    else:
        form = JobPostForm(instance=job)

    return render(
        request,
        'core/recruiter_job_form.html',
        {'form': form, 'is_edit': True, 'job': job, 'company': company},
    )


@role_required(User.Role.RECRUITER)
@require_POST
def recruiter_job_delete_view(request, pk):
    """Delete a job listing if it has no applications; otherwise advise closing it."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    job = get_object_or_404(JobPost, pk=pk, company=company)
    if job.applications.exists():
        messages.error(
            request,
            'This job already has applications and cannot be deleted. Close this job instead.',
        )
        return redirect('core:recruiter_jobs')

    try:
        title = job.title
        job.delete()
        messages.success(request, f'Deleted job "{title}".')
    except ProtectedError:
        messages.error(
            request,
            'This job already has applications and cannot be deleted. Close this job instead.',
        )
    return redirect('core:recruiter_jobs')


@role_required(User.Role.RECRUITER)
@require_POST
def recruiter_job_status_view(request, pk):
    """Publish, close, or reopen a job listing."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    job = get_object_or_404(JobPost, pk=pk, company=company)
    action = request.POST.get('action', '').strip()
    if action in ('publish', 'reopen'):
        if job.deadline < timezone.localdate():
            messages.error(
                request,
                'Update the deadline to today or later before opening this job.',
            )
            return redirect('core:recruiter_job_edit', pk=job.pk)
        job.status = JobPost.Status.OPEN
        job.save()
        messages.success(request, f'"{job.title}" is now open.')
    elif action == 'close':
        job.status = JobPost.Status.CLOSED
        job.save()
        messages.info(request, f'"{job.title}" has been closed.')
    else:
        messages.error(request, 'Invalid job status action.')

    return _safe_redirect(request, 'core:recruiter_jobs')


@role_required(User.Role.RECRUITER)
def recruiter_job_applicants_view(request, pk):
    """Filterable table of applicants for a single job listing."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    job = get_object_or_404(JobPost, pk=pk, company=company)
    apps_qs = (
        job.applications.select_related('candidate__user', 'resume')
        .defer('resume__data')
    )

    status_filter = request.GET.get('status', '').strip()
    min_exp = request.GET.get('min_exp', '').strip()
    q = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'newest').strip() or 'newest'

    if status_filter and status_filter in Application.Status.values:
        apps_qs = apps_qs.filter(status=status_filter)
    if min_exp.isdigit():
        apps_qs = apps_qs.filter(candidate__experience_years__gte=int(min_exp))
    if q:
        apps_qs = apps_qs.filter(
            Q(candidate__user__username__icontains=q)
            | Q(candidate__user__first_name__icontains=q)
            | Q(candidate__user__last_name__icontains=q)
            | Q(candidate__headline__icontains=q)
            | Q(candidate__skills__icontains=q)
        )

    sort_map = {
        'newest': ('-applied_at',),
        'oldest': ('applied_at',),
        'experience': ('-candidate__experience_years', '-applied_at'),
    }
    apps_qs = apps_qs.order_by(*sort_map.get(sort, ('-applied_at',)))

    paginator = Paginator(apps_qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(
        request,
        'core/recruiter_job_applicants.html',
        {
            'company': company,
            'job': job,
            'page_obj': page_obj,
            'status_choices': Application.Status.choices,
            'filters': {
                'status': status_filter,
                'min_exp': min_exp,
                'q': q,
                'sort': sort,
            },
        },
    )


@role_required(User.Role.RECRUITER)
def recruiter_job_pipeline_view(request, pk):
    """Five-column server-rendered hiring pipeline board for a job."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    job = get_object_or_404(JobPost, pk=pk, company=company)
    applications = (
        job.applications.select_related('candidate__user', 'resume')
        .defer('resume__data')
        .annotate(
            scheduled_interviews=Count(
                'interviews',
                filter=Q(interviews__status=InterviewSlot.Status.SCHEDULED),
            )
        )
        .order_by('-applied_at')
    )

    columns_by_status = {
        status.value: {'code': status.value, 'label': status.label, 'items': []}
        for status in Application.Status
    }
    for app in applications:
        columns_by_status[app.status]['items'].append(app)

    return render(
        request,
        'core/recruiter_job_pipeline.html',
        {
            'company': company,
            'job': job,
            'columns': list(columns_by_status.values()),
        },
    )


@role_required(User.Role.RECRUITER)
def recruiter_job_applicants_csv_view(request, pk):
    """Export job applicants to CSV with formula-injection protection."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    job = get_object_or_404(JobPost, pk=pk, company=company)
    applications = (
        job.applications.select_related('candidate__user')
        .prefetch_related('interviews')
        .order_by('-applied_at')
    )

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="applicants-{job.slug}.csv"'
    writer = csv.writer(response)
    writer.writerow(
        [
            'Name',
            'Email',
            'Phone',
            'Headline',
            'Experience Years',
            'Status',
            'Applied Date',
            'Interview Date',
        ]
    )

    for app in applications:
        user = app.candidate.user
        scheduled = [
            slot for slot in app.interviews.all() if slot.status == InterviewSlot.Status.SCHEDULED
        ]
        interview_str = ''
        if scheduled:
            latest = scheduled[0]
            interview_str = timezone.localtime(latest.starts_at).strftime('%Y-%m-%d %H:%M')

        writer.writerow(
            [
                _csv_safe(user.display_name),
                _csv_safe(user.email),
                _csv_safe(app.candidate.phone or user.phone),
                _csv_safe(app.candidate.headline),
                app.candidate.experience_years,
                app.get_status_display(),
                timezone.localtime(app.applied_at).strftime('%Y-%m-%d'),
                interview_str,
            ]
        )
    return response


@role_required(User.Role.RECRUITER)
def recruiter_application_detail_view(request, pk):
    """Recruiter view for reviewing an applicant, notes, history, and interviews."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    application = get_object_or_404(
        Application.objects.select_related('job', 'job__company', 'candidate__user', 'resume')
        .defer('resume__data'),
        pk=pk,
        job__company=company,
    )
    notes_form = RecruiterNoteForm(instance=application)
    history = application.history.select_related('changed_by')
    interviews = application.interviews.select_related('scheduled_by')
    has_scheduled_interview = any(
        slot.status == InterviewSlot.Status.SCHEDULED for slot in interviews
    )
    return render(
        request,
        'core/recruiter_application_detail.html',
        {
            'company': company,
            'application': application,
            'notes_form': notes_form,
            'history': history,
            'interviews': interviews,
            'has_scheduled_interview': has_scheduled_interview,
            'can_schedule_interview': application.status
            in (Application.Status.SHORTLISTED, Application.Status.INTERVIEW),
        },
    )


@role_required(User.Role.RECRUITER)
@require_POST
def recruiter_application_status_view(request, pk):
    """Change an application's status following ALLOWED_TRANSITIONS."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    application = get_object_or_404(
        Application.objects.select_related('job', 'job__company', 'candidate__user'),
        pk=pk,
        job__company=company,
    )
    new_status = request.POST.get('status', '').strip()
    note = request.POST.get('note', '').strip()
    try:
        change_application_status(application, new_status, request.user, note=note)
        messages.success(
            request,
            f'Application status updated to {application.get_status_display()}.',
        )
    except ValidationError as exc:
        messages.error(request, exc.message)

    return _safe_redirect(request, 'core:recruiter_application_detail', pk=application.pk)


@role_required(User.Role.RECRUITER)
@require_POST
def recruiter_application_notes_view(request, pk):
    """Update private recruiter notes for an application."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    application = get_object_or_404(Application, pk=pk, job__company=company)
    form = RecruiterNoteForm(request.POST, instance=application)
    if form.is_valid():
        form.save()
        messages.success(request, 'Recruiter notes saved.')
    return redirect('core:recruiter_application_detail', pk=application.pk)


@role_required(User.Role.RECRUITER)
def recruiter_interview_create_view(request, pk):
    """Schedule a new interview slot for a Shortlisted or Interview application."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    application = get_object_or_404(
        Application.objects.select_related('job', 'job__company', 'candidate__user'),
        pk=pk,
        job__company=company,
    )
    if application.status not in (
        Application.Status.SHORTLISTED,
        Application.Status.INTERVIEW,
    ):
        messages.error(
            request,
            'Interviews can only be scheduled for Shortlisted or Interview applications.',
        )
        return redirect('core:recruiter_application_detail', pk=application.pk)

    if request.method == 'POST':
        form = InterviewSlotForm(request.POST, application=application)
        if form.is_valid():
            try:
                schedule_interview(application, request.user, form.cleaned_data)
                messages.success(request, 'Interview scheduled and candidate notified.')
                return redirect('core:recruiter_application_detail', pk=application.pk)
            except ValidationError as exc:
                for field, errs in exc.message_dict.items():
                    target = field if field in form.fields else None
                    for err in errs:
                        form.add_error(target, err)
    else:
        form = InterviewSlotForm(application=application)

    return render(
        request,
        'core/recruiter_interview_form.html',
        {'form': form, 'application': application, 'company': company},
    )


@role_required(User.Role.RECRUITER)
def recruiter_interviews_view(request):
    """List upcoming and past interview slots for the recruiter's company."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    now = timezone.now()
    base_qs = (
        InterviewSlot.objects.filter(application__job__company=company)
        .select_related('application__job', 'application__candidate__user')
    )
    upcoming = base_qs.filter(
        status=InterviewSlot.Status.SCHEDULED,
        starts_at__gte=now,
    ).order_by('starts_at')
    past = base_qs.exclude(
        status=InterviewSlot.Status.SCHEDULED,
        starts_at__gte=now,
    ).order_by('-starts_at')

    return render(
        request,
        'core/recruiter_interviews.html',
        {'company': company, 'upcoming': upcoming, 'past': past},
    )


@role_required(User.Role.RECRUITER)
@require_POST
def recruiter_interview_cancel_view(request, pk):
    """Cancel a scheduled interview slot belonging to the recruiter's company."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    slot = get_object_or_404(
        InterviewSlot,
        pk=pk,
        application__job__company=company,
        status=InterviewSlot.Status.SCHEDULED,
    )
    slot.status = InterviewSlot.Status.CANCELLED
    slot.save(update_fields=['status'])
    messages.info(request, 'Interview cancelled.')
    return _safe_redirect(request, 'core:recruiter_interviews')


@role_required(User.Role.RECRUITER)
@require_POST
def recruiter_interview_complete_view(request, pk):
    """Mark a scheduled interview slot as completed."""
    company = _require_company_or_redirect(request)
    if company is None:
        return redirect('core:company_create')

    slot = get_object_or_404(
        InterviewSlot,
        pk=pk,
        application__job__company=company,
        status=InterviewSlot.Status.SCHEDULED,
    )
    slot.status = InterviewSlot.Status.COMPLETED
    slot.save(update_fields=['status'])
    messages.success(request, 'Interview marked as completed.')
    return _safe_redirect(request, 'core:recruiter_interviews')


# --- Secure Resume Download & Admin Dashboard ---


@login_required
def resume_download_view(request, pk):
    """Serve PDF resume bytes only to the owner, hiring company recruiter, or admin."""
    resume = get_object_or_404(Resume.objects.select_related('profile__user'), pk=pk)
    user = request.user
    allowed = (
        user.is_platform_admin
        or resume.profile.user_id == user.pk
        or (
            user.is_recruiter
            and Application.objects.filter(
                resume=resume,
                job__company__owner=user,
            ).exists()
        )
    )
    if not allowed:
        raise Http404('Resume not found.')

    response = HttpResponse(bytes(resume.data), content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="{resume.filename}"'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@role_required(User.Role.ADMIN)
def admin_dashboard_view(request):
    """Platform-wide statistics dashboard and company verification queue."""
    if request.method == 'POST':
        company = get_object_or_404(Company, pk=request.POST.get('company_id'))
        action = request.POST.get('action')
        if action == 'verify':
            company.is_verified = True
            company.save(update_fields=['is_verified'])
            messages.success(request, f'{company.name} marked as verified.')
        elif action == 'unverify':
            company.is_verified = False
            company.save(update_fields=['is_verified'])
            messages.info(request, f'{company.name} verification removed.')
        return redirect('core:admin_dashboard')

    stats = get_admin_stats()
    unverified_companies = Company.objects.filter(is_verified=False).select_related('owner')
    verified_companies = Company.objects.filter(is_verified=True).select_related('owner')[:10]
    chart_data = {
        'user_labels': [User.Role(r).label for r in stats['users_by_role']],
        'user_counts': list(stats['users_by_role'].values()),
        'job_labels': [JobPost.Status(s).label for s in stats['jobs_by_status']],
        'job_counts': list(stats['jobs_by_status'].values()),
        'app_labels': [Application.Status(s).label for s in stats['applications_by_status']],
        'app_counts': list(stats['applications_by_status'].values()),
    }
    return render(
        request,
        'core/admin_dashboard.html',
        {
            'stats': stats,
            'unverified_companies': unverified_companies,
            'verified_companies': verified_companies,
            'chart_data': chart_data,
        },
    )
