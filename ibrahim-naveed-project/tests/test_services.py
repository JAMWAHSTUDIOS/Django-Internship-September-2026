from datetime import timedelta

import pytest
from conftest import make_candidate, make_job, make_pdf_file, make_resume
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.models import (
    Application,
    ApplicationStatusHistory,
    InterviewSlot,
    JobPost,
)
from core.services import (
    ALLOWED_TRANSITIONS,
    apply_to_job,
    change_application_status,
    create_resume,
    get_admin_stats,
    get_recruiter_stats,
    schedule_interview,
    validate_resume_pdf,
)


def test_validate_resume_accepts_pdf_magic_and_extension():
    filename, data = validate_resume_pdf(make_pdf_file('../My Resume.pdf'))
    assert filename == 'my-resume.pdf'
    assert data.startswith(b'%PDF-')


@pytest.mark.parametrize(
    ('name', 'content'),
    [
        ('resume.txt', b'%PDF-1.4 fake'),
        ('resume.pdf', b'This is text, not PDF'),
        ('empty.pdf', b''),
    ],
)
def test_validate_resume_rejects_invalid_files(name, content):
    upload = SimpleUploadedFile(name, content, content_type='application/pdf')
    with pytest.raises(ValidationError):
        validate_resume_pdf(upload)


def test_validate_resume_rejects_oversize_file(settings):
    settings.RESUME_MAX_BYTES = 12
    with pytest.raises(ValidationError, match='2 MB'):
        validate_resume_pdf(make_pdf_file(content=b'%PDF-1.4' + b'x' * 20))


def test_create_resume_sets_current_resume(candidate):
    resume = create_resume(candidate, make_pdf_file())
    candidate.refresh_from_db()
    assert candidate.current_resume_id == resume.pk
    assert bytes(resume.data).startswith(b'%PDF-')


def test_apply_to_job_creates_application_and_initial_history(job, candidate, resume):
    application = apply_to_job(candidate, job, resume, '  Please consider me.  ')
    assert application.status == Application.Status.APPLIED
    assert application.cover_letter == 'Please consider me.'
    history = application.history.get()
    assert history.from_status == ''
    assert history.to_status == Application.Status.APPLIED


@pytest.mark.parametrize(
    'job_kwargs',
    [
        {'status': JobPost.Status.CLOSED},
        {'deadline': timezone.localdate() - timedelta(days=1)},
    ],
)
def test_apply_to_job_rejects_closed_or_expired_job(candidate, resume, job_kwargs):
    job = make_job(**job_kwargs)
    with pytest.raises(ValidationError, match='closed'):
        apply_to_job(candidate, job, resume)


def test_apply_to_job_rejects_another_candidates_resume(job, candidate):
    other_candidate = make_candidate(username='resume-owner')
    foreign_resume = make_resume(other_candidate)
    with pytest.raises(ValidationError, match='valid resume'):
        apply_to_job(candidate, job, foreign_resume)


def test_apply_to_job_rejects_duplicate(job, candidate, resume):
    apply_to_job(candidate, job, resume)
    with pytest.raises(ValidationError, match='already applied'):
        apply_to_job(candidate, job, resume)


@pytest.mark.parametrize(
    ('old_status', 'new_status'),
    [
        (Application.Status.APPLIED, Application.Status.SHORTLISTED),
        (Application.Status.APPLIED, Application.Status.REJECTED),
        (Application.Status.SHORTLISTED, Application.Status.REJECTED),
        (Application.Status.INTERVIEW, Application.Status.HIRED),
        (Application.Status.INTERVIEW, Application.Status.REJECTED),
    ],
)
def test_change_application_status_allows_valid_transitions(
    application, recruiter, old_status, new_status
):
    application.status = old_status
    application.save(update_fields=['status'])
    change_application_status(application, new_status, recruiter)
    application.refresh_from_db()
    assert application.status == new_status
    assert application.history.filter(to_status=new_status).exists()


def test_change_application_status_requires_slot_for_interview(application, recruiter):
    application.status = Application.Status.SHORTLISTED
    application.save(update_fields=['status'])
    with pytest.raises(ValidationError, match='Schedule an interview'):
        change_application_status(application, Application.Status.INTERVIEW, recruiter)


@pytest.mark.parametrize(
    ('old_status', 'new_status'),
    [
        (Application.Status.APPLIED, Application.Status.INTERVIEW),
        (Application.Status.SHORTLISTED, Application.Status.HIRED),
        (Application.Status.HIRED, Application.Status.REJECTED),
        (Application.Status.REJECTED, Application.Status.SHORTLISTED),
    ],
)
def test_change_application_status_rejects_invalid_transitions(
    application, recruiter, old_status, new_status
):
    application.status = old_status
    application.save(update_fields=['status'])
    with pytest.raises(ValidationError):
        change_application_status(application, new_status, recruiter)


def test_schedule_interview_moves_shortlisted_application_to_interview(
    application, recruiter
):
    application.status = Application.Status.SHORTLISTED
    application.save(update_fields=['status'])
    slot = schedule_interview(
        application,
        recruiter,
        {
            'starts_at': timezone.now() + timedelta(days=2),
            'duration_minutes': 30,
            'mode': InterviewSlot.Mode.ONLINE,
            'meeting_link': 'https://hiretrack.demo/interview',
        },
    )
    application.refresh_from_db()
    assert slot.pk
    assert application.status == Application.Status.INTERVIEW
    assert ApplicationStatusHistory.objects.filter(
        application=application,
        to_status=Application.Status.INTERVIEW,
    ).exists()


def test_recruiter_stats_report_company_counts(application):
    stats = get_recruiter_stats(application.job.company)
    assert stats['total_jobs'] == 1
    assert stats['total_applications'] == 1
    assert stats['applications_by_status'][Application.Status.APPLIED] == 1
    assert len(stats['applications_last_30_days']) == 30


def test_admin_stats_include_users_jobs_and_applications(application):
    stats = get_admin_stats()
    assert stats['total_users'] >= 2
    assert stats['total_jobs'] == 1
    assert stats['total_applications'] == 1


def test_allowed_transitions_have_terminal_states():
    assert ALLOWED_TRANSITIONS[Application.Status.HIRED] == ()
    assert ALLOWED_TRANSITIONS[Application.Status.REJECTED] == ()
