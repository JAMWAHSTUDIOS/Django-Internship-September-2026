import os
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import User
from core.models import (
    Application,
    ApplicationStatusHistory,
    Company,
    InterviewSlot,
    JobPost,
    Resume,
)

ALLOWED_TRANSITIONS = {
    Application.Status.APPLIED: (
        Application.Status.SHORTLISTED,
        Application.Status.REJECTED,
    ),
    Application.Status.SHORTLISTED: (
        Application.Status.INTERVIEW,
        Application.Status.REJECTED,
    ),
    Application.Status.INTERVIEW: (
        Application.Status.HIRED,
        Application.Status.REJECTED,
    ),
    Application.Status.HIRED: (),
    Application.Status.REJECTED: (),
}


def validate_resume_pdf(uploaded_file):
    """Validate PDF extension, magic bytes, and size; return sanitized filename and bytes."""
    if uploaded_file is None:
        raise ValidationError('Please choose a PDF file to upload.')

    raw_name = os.path.basename(getattr(uploaded_file, 'name', '') or '')
    stem, ext = os.path.splitext(raw_name)
    if ext.lower() != '.pdf':
        raise ValidationError('Only PDF files (.pdf) are allowed.')

    uploaded_file.seek(0)
    data = uploaded_file.read()
    uploaded_file.seek(0)

    if not data:
        raise ValidationError('The uploaded PDF file is empty.')
    if len(data) > settings.RESUME_MAX_BYTES:
        raise ValidationError('Resume file cannot exceed 2 MB.')
    if not data.startswith(b'%PDF-'):
        raise ValidationError('Invalid PDF content: file must be a valid PDF document.')

    safe_stem = slugify(stem)[:80] or 'resume'
    return f'{safe_stem}.pdf', data


def create_resume(profile, uploaded_file):
    """Validate and save a PDF resume, setting it as current if the profile has none."""
    filename, data = validate_resume_pdf(uploaded_file)
    with transaction.atomic():
        resume = Resume.objects.create(
            profile=profile,
            filename=filename,
            data=data,
            size=len(data),
        )
        if profile.current_resume_id is None:
            profile.current_resume = resume
            profile.save(update_fields=['current_resume', 'updated_at'])
    return resume


def apply_to_job(profile, job, resume, cover_letter=''):
    """Submit a job application and initial history entry inside a transaction."""
    if not job.is_open:
        raise ValidationError('Applications are closed for this job.')

    if resume is None or resume.profile_id != profile.pk:
        raise ValidationError('Please select a valid resume from your library.')

    if Application.objects.filter(job=job, candidate=profile).exists():
        raise ValidationError('You have already applied to this job.')

    try:
        with transaction.atomic():
            application = Application.objects.create(
                job=job,
                candidate=profile,
                resume=resume,
                cover_letter=(cover_letter or '').strip(),
                status=Application.Status.APPLIED,
            )
            ApplicationStatusHistory.objects.create(
                application=application,
                from_status='',
                to_status=Application.Status.APPLIED,
                changed_by=profile.user,
                note='Application submitted',
            )
    except IntegrityError as exc:
        raise ValidationError('You have already applied to this job.') from exc

    return application


def change_application_status(
    application,
    new_status,
    user,
    note='',
    *,
    allow_auto_interview=False,
):
    """Move an application along ALLOWED_TRANSITIONS, log history, and notify candidate."""
    allowed = ALLOWED_TRANSITIONS.get(application.status, ())
    if new_status not in allowed:
        if not allowed:
            raise ValidationError(
                f'Applications in {application.get_status_display()} status cannot be changed.'
            )
        allowed_labels = ', '.join(Application.Status(s).label for s in allowed)
        raise ValidationError(
            f'Cannot move from {application.get_status_display()} to {new_status}. '
            f'Allowed next statuses: {allowed_labels}.'
        )

    if new_status == Application.Status.INTERVIEW and not allow_auto_interview:
        has_scheduled = application.interviews.filter(
            status=InterviewSlot.Status.SCHEDULED
        ).exists()
        if not has_scheduled:
            raise ValidationError(
                'Schedule an interview slot before moving this application to Interview.'
            )

    with transaction.atomic():
        old_status = application.status
        application.status = new_status
        application.save(update_fields=['status', 'updated_at'])
        ApplicationStatusHistory.objects.create(
            application=application,
            from_status=old_status,
            to_status=new_status,
            changed_by=user,
            note=(note or '').strip(),
        )

    candidate_email = application.candidate.user.email
    if candidate_email:
        send_mail(
            subject=f'HireTrack update: {application.job.title}',
            message=(
                f'Hello {application.candidate.user.display_name},\n\n'
                f'Your application for {application.job.title} at {application.job.company.name} '
                f'is now: {application.get_status_display()}.\n'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[candidate_email],
            fail_silently=True,
        )
    return application


def schedule_interview(application, user, data):
    """Schedule a non-overlapping interview for a Shortlisted or Interview application."""
    if application.status not in (
        Application.Status.SHORTLISTED,
        Application.Status.INTERVIEW,
    ):
        raise ValidationError(
            'Interviews can only be scheduled for Shortlisted or Interview applications.'
        )

    slot = InterviewSlot(
        application=application,
        scheduled_by=user,
        starts_at=data['starts_at'],
        duration_minutes=data['duration_minutes'],
        mode=data['mode'],
        meeting_link=(data.get('meeting_link') or '').strip(),
        location=(data.get('location') or '').strip(),
        instructions=(data.get('instructions') or '').strip(),
        status=InterviewSlot.Status.SCHEDULED,
    )
    slot.full_clean()

    with transaction.atomic():
        slot.save()
        if application.status == Application.Status.SHORTLISTED:
            change_application_status(
                application,
                Application.Status.INTERVIEW,
                user,
                note='Interview scheduled',
                allow_auto_interview=True,
            )

    candidate_email = application.candidate.user.email
    if candidate_email:
        local_start = timezone.localtime(slot.starts_at)
        send_mail(
            subject=f'Interview scheduled: {application.job.title}',
            message=(
                f'Hello {application.candidate.user.display_name},\n\n'
                f'An interview ({slot.get_mode_display()}) has been scheduled for '
                f'{application.job.title} at {application.job.company.name} on '
                f'{local_start:%Y-%m-%d %H:%M %Z}.\n'
                'Please log in to HireTrack to confirm your attendance.\n'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[candidate_email],
            fail_silently=True,
        )
    return slot


def _build_30_day_series(queryset):
    """Return daily application counts over the trailing 30 days in local timezone."""
    today = timezone.localdate()
    start_date = today - timedelta(days=29)
    rows = (
        queryset.filter(applied_at__date__gte=start_date)
        .annotate(day=TruncDate('applied_at'))
        .values('day')
        .annotate(count=Count('id'))
    )
    counts_by_day = {row['day']: row['count'] for row in rows}
    series = []
    for offset in range(30):
        day = start_date + timedelta(days=offset)
        series.append({'date': day.isoformat(), 'count': counts_by_day.get(day, 0)})
    return series


def get_recruiter_stats(company):
    """Aggregate job, pipeline, interview, and 30-day trend stats for a company."""
    job_counts = JobPost.objects.filter(company=company).aggregate(
        total=Count('id'),
        open_jobs=Count('id', filter=Q(status=JobPost.Status.OPEN)),
        draft_jobs=Count('id', filter=Q(status=JobPost.Status.DRAFT)),
        closed_jobs=Count('id', filter=Q(status=JobPost.Status.CLOSED)),
    )

    company_apps = Application.objects.filter(job__company=company)
    status_rows = company_apps.values('status').annotate(count=Count('id'))
    status_map = {row['status']: row['count'] for row in status_rows}
    applications_by_status = {
        status.value: status_map.get(status.value, 0) for status in Application.Status
    }

    top_jobs = list(
        JobPost.objects.filter(company=company)
        .annotate(applicant_count=Count('applications'))
        .order_by('-applicant_count', '-created_at')
        .values('id', 'title', 'slug', 'status', 'applicant_count')[:5]
    )

    upcoming_interviews = InterviewSlot.objects.filter(
        application__job__company=company,
        status=InterviewSlot.Status.SCHEDULED,
        starts_at__gte=timezone.now(),
    ).count()

    return {
        'total_jobs': job_counts['total'],
        'open_jobs': job_counts['open_jobs'],
        'draft_jobs': job_counts['draft_jobs'],
        'closed_jobs': job_counts['closed_jobs'],
        'jobs_by_status': {
            JobPost.Status.OPEN.value: job_counts['open_jobs'],
            JobPost.Status.DRAFT.value: job_counts['draft_jobs'],
            JobPost.Status.CLOSED.value: job_counts['closed_jobs'],
        },
        'total_applications': sum(applications_by_status.values()),
        'applications_by_status': applications_by_status,
        'applications_last_30_days': _build_30_day_series(company_apps),
        'top_jobs': top_jobs,
        'upcoming_interviews': upcoming_interviews,
    }


def get_admin_stats():
    """Aggregate platform-wide user, company, job, and application metrics."""
    user_rows = User.objects.values('role').annotate(count=Count('id'))
    user_map = {row['role']: row['count'] for row in user_rows}
    users_by_role = {role.value: user_map.get(role.value, 0) for role in User.Role}

    company_counts = Company.objects.aggregate(
        total=Count('id'),
        verified=Count('id', filter=Q(is_verified=True)),
        unverified=Count('id', filter=Q(is_verified=False)),
    )

    job_rows = JobPost.objects.values('status').annotate(count=Count('id'))
    job_map = {row['status']: row['count'] for row in job_rows}
    jobs_by_status = {status.value: job_map.get(status.value, 0) for status in JobPost.Status}

    app_rows = Application.objects.values('status').annotate(count=Count('id'))
    app_map = {row['status']: row['count'] for row in app_rows}
    applications_by_status = {
        status.value: app_map.get(status.value, 0) for status in Application.Status
    }

    return {
        'total_users': sum(users_by_role.values()),
        'users_by_role': users_by_role,
        'total_companies': company_counts['total'],
        'verified_companies': company_counts['verified'],
        'unverified_companies': company_counts['unverified'],
        'total_jobs': sum(jobs_by_status.values()),
        'jobs_by_status': jobs_by_status,
        'total_applications': sum(applications_by_status.values()),
        'applications_by_status': applications_by_status,
        'applications_last_30_days': _build_30_day_series(Application.objects.all()),
    }
