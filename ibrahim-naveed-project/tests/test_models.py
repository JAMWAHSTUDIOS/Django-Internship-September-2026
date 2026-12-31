from datetime import timedelta

import pytest
from conftest import make_application, make_candidate, make_company, make_job
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from core.models import (
    InterviewSlot,
    JobPost,
    SavedJob,
)


def test_job_str_returns_title_and_company(db):
    job = make_job(title='Platform Engineer')
    assert str(job) == 'Platform Engineer - Test Company'


def test_duplicate_application_is_rejected(db):
    application = make_application()
    with pytest.raises(IntegrityError), transaction.atomic():
        make_application(
            job=application.job,
            candidate=application.candidate,
            resume=application.resume,
        )


def test_open_job_is_open_until_deadline(db):
    job = make_job()
    assert job.is_open
    job.deadline = timezone.localdate() - timedelta(days=1)
    job.save(update_fields=['deadline'])
    assert not job.is_open


def test_closed_job_is_not_open(db):
    job = make_job(status=JobPost.Status.CLOSED)
    assert not job.is_open


def test_job_rejects_minimum_salary_above_maximum(db):
    job = make_job(salary_min=200000, salary_max=100000)
    with pytest.raises(ValidationError) as error:
        job.full_clean()
    assert 'salary_max' in error.value.message_dict


def test_job_slug_is_unique_for_duplicate_titles(db):
    company = make_company()
    first = make_job(company=company, title='Data Analyst')
    second = make_job(company=company, title='Data Analyst')
    assert first.slug == 'data-analyst'
    assert second.slug == 'data-analyst-2'


@pytest.mark.parametrize(
    ('minimum', 'maximum', 'expected'),
    [
        (100000, 200000, 'PKR 100,000 - 200,000'),
        (100000, None, 'PKR 100,000+'),
        (None, 200000, 'Up to PKR 200,000'),
        (None, None, 'Not disclosed'),
    ],
)
def test_salary_display(minimum, maximum, expected, db):
    job = make_job(salary_min=minimum, salary_max=maximum)
    assert job.salary_display == expected


def test_candidate_profile_completeness_starts_at_zero(candidate):
    assert candidate.completeness == 0


def test_candidate_profile_completeness_counts_filled_fields(candidate):
    candidate.headline = 'Django developer'
    candidate.summary = 'Experienced in building web apps.'
    candidate.location = 'Lahore'
    candidate.phone = '+92 300 1234567'
    candidate.skills = 'Python, Django'
    candidate.education = 'BS Software Engineering'
    candidate.linkedin_url = 'https://linkedin.com/in/candidate'
    candidate.github_url = 'https://github.com/candidate'
    candidate.save()
    assert candidate.completeness == 89


def test_interview_rejects_past_start(application):
    slot = InterviewSlot(
        application=application,
        starts_at=timezone.now() - timedelta(days=1),
        mode=InterviewSlot.Mode.ONLINE,
        meeting_link='https://hiretrack.demo/meeting',
    )
    with pytest.raises(ValidationError) as error:
        slot.full_clean()
    assert 'starts_at' in error.value.message_dict


def test_online_interview_requires_meeting_link(application):
    slot = InterviewSlot(
        application=application,
        starts_at=timezone.now() + timedelta(days=1),
        mode=InterviewSlot.Mode.ONLINE,
    )
    with pytest.raises(ValidationError) as error:
        slot.full_clean()
    assert 'meeting_link' in error.value.message_dict


def test_onsite_interview_requires_location(application):
    slot = InterviewSlot(
        application=application,
        starts_at=timezone.now() + timedelta(days=1),
        mode=InterviewSlot.Mode.ONSITE,
    )
    with pytest.raises(ValidationError) as error:
        slot.full_clean()
    assert 'location' in error.value.message_dict


def test_interview_slots_cannot_overlap_for_company(application, recruiter):
    starts_at = timezone.now() + timedelta(days=2)
    InterviewSlot.objects.create(
        application=application,
        scheduled_by=recruiter,
        starts_at=starts_at,
        mode=InterviewSlot.Mode.ONLINE,
        meeting_link='https://hiretrack.demo/meeting-1',
    )
    other_profile = make_candidate(username='another-candidate')
    other_job = make_job(company=application.job.company, title='Another role')
    other_application = make_application(job=other_job, candidate=other_profile)
    slot = InterviewSlot(
        application=other_application,
        starts_at=starts_at + timedelta(minutes=15),
        mode=InterviewSlot.Mode.ONLINE,
        meeting_link='https://hiretrack.demo/meeting-2',
    )
    with pytest.raises(ValidationError) as error:
        slot.full_clean()
    assert 'overlaps' in error.value.message_dict['starts_at'][0]


def test_saved_job_unique_constraint(db):
    candidate = make_candidate()
    job = make_job()
    SavedJob.objects.create(candidate=candidate, job=job)
    with pytest.raises(IntegrityError), transaction.atomic():
        SavedJob.objects.create(candidate=candidate, job=job)


def test_superuser_role_is_admin(db):
    user = User.objects.create_superuser(
        username='site-admin',
        email='admin@hiretrack.test',
        password='TestPass!234',
    )
    assert user.role == User.Role.ADMIN
