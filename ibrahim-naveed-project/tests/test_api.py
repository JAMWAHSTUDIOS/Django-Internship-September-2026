from datetime import timedelta

import pytest
from conftest import auth_client, make_application, make_job, make_pdf_file
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import Application, InterviewSlot, JobPost, Resume, SavedJob


def test_api_requires_token_returns_401(api_client):
    response = api_client.get('/api/jobs/')
    assert response.status_code == 401


@pytest.mark.parametrize(
    'path',
    ['/api/companies/', '/api/applications/', '/api/interviews/', '/api/profile/'],
)
def test_api_protected_collections_require_token(api_client, path):
    assert api_client.get(path).status_code == 401


def test_token_obtain_works(candidate):
    response = APIClient().post(
        '/api/auth/token/',
        {'username': candidate.user.username, 'password': 'TestPass!234'},
        format='json',
    )
    assert response.status_code == 200
    assert 'access' in response.data
    assert 'refresh' in response.data


def test_token_rejects_wrong_password(candidate):
    response = APIClient().post(
        '/api/auth/token/',
        {'username': candidate.user.username, 'password': 'wrong-password'},
        format='json',
    )
    assert response.status_code == 401


def test_authenticated_candidate_can_list_open_jobs(authenticated_api_client, job):
    response = authenticated_api_client.get('/api/jobs/')
    assert response.status_code == 200
    assert 'results' in response.data
    assert response.data['results'][0]['id'] == job.pk


def test_recruiter_can_create_job(recruiter, company):
    client = auth_client(recruiter)
    response = client.post(
        '/api/jobs/',
        {
            'title': 'API Created Engineer',
            'description': 'Build reliable services.',
            'requirements': 'Python and Django',
            'location': 'Lahore',
            'job_type': JobPost.JobType.FULL_TIME,
            'work_mode': JobPost.WorkMode.REMOTE,
            'experience_level': JobPost.ExperienceLevel.MID,
            'salary_min': 100000,
            'salary_max': 200000,
            'deadline': (timezone.localdate() + timedelta(days=30)).isoformat(),
            'status': JobPost.Status.DRAFT,
            'skills_required': 'Python, Django',
        },
        format='json',
    )
    assert response.status_code == 201
    assert JobPost.objects.filter(company=company, title='API Created Engineer').exists()


def test_candidate_cannot_create_job(authenticated_api_client):
    response = authenticated_api_client.post('/api/jobs/', {}, format='json')
    assert response.status_code == 403


def test_candidate_application_response_hides_recruiter_notes(
    authenticated_api_client, job, candidate, resume
):
    make_application(job=job, candidate=candidate, resume=resume, recruiter_notes='Private note')
    response = authenticated_api_client.get('/api/applications/')
    assert response.status_code == 200
    assert 'recruiter_notes' not in response.data['results'][0]


def test_candidate_can_submit_application(authenticated_api_client, job, resume, candidate):
    response = authenticated_api_client.post(
        '/api/applications/',
        {'job': job.pk, 'resume': resume.pk, 'cover_letter': 'Interested.'},
        format='json',
    )
    assert response.status_code == 201
    assert response.data['status'] == Application.Status.APPLIED
    assert Application.objects.filter(job=job, candidate=candidate).exists()


def test_candidate_cannot_change_application_status(authenticated_api_client, application):
    response = authenticated_api_client.post(
        f'/api/applications/{application.pk}/change-status/',
        {'status': Application.Status.SHORTLISTED},
        format='json',
    )
    assert response.status_code == 403


def test_recruiter_cannot_change_another_company_application(application):
    from conftest import make_recruiter

    other_recruiter = make_recruiter(username='other-recruiter')
    client = auth_client(other_recruiter)
    response = client.post(
        f'/api/applications/{application.pk}/change-status/',
        {'status': Application.Status.SHORTLISTED},
        format='json',
    )
    assert response.status_code == 404


def test_invalid_status_transition_returns_allowed_next_steps(recruiter, application):
    client = auth_client(recruiter)
    response = client.post(
        f'/api/applications/{application.pk}/change-status/',
        {'status': Application.Status.HIRED},
        format='json',
    )
    assert response.status_code == 400
    assert 'Allowed next statuses' in response.data['detail']


def test_job_delete_with_applications_returns_conflict(recruiter, application):
    client = auth_client(recruiter)
    response = client.delete(f'/api/jobs/{application.job_id}/')
    assert response.status_code == 409
    assert 'Close this job instead' in response.data['detail']


def test_schema_swagger_and_redoc_are_public(client, db):
    assert client.get('/api/schema/').status_code == 200
    assert client.get('/api/docs/').status_code == 200
    assert client.get('/api/redoc/').status_code == 200


def test_resume_upload_stores_metadata_without_bytes_in_response(
    authenticated_api_client, candidate
):
    response = authenticated_api_client.post(
        '/api/resumes/',
        {'file': make_pdf_file()},
        format='multipart',
    )
    assert response.status_code == 201
    assert 'data' not in response.data
    assert Resume.objects.filter(profile=candidate, filename='resume.pdf').exists()


def test_api_register_creates_candidate_profile(api_client, db):
    response = api_client.post(
        '/api/auth/register/',
        {
            'username': 'api-candidate',
            'email': 'api-candidate@hiretrack.test',
            'first_name': 'API',
            'last_name': 'Candidate',
            'role': 'CANDIDATE',
            'password': 'StrongPass!234',
        },
        format='json',
    )
    assert response.status_code == 201
    assert response.data['role'] == 'CANDIDATE'


def test_current_user_endpoint_returns_authenticated_user(authenticated_api_client, candidate):
    response = authenticated_api_client.get('/api/auth/me/')
    assert response.status_code == 200
    assert response.data['id'] == candidate.user_id


def test_recruiter_can_change_application_status_and_read_history(recruiter, application):
    client = auth_client(recruiter)
    response = client.post(
        f'/api/applications/{application.pk}/change-status/',
        {'status': Application.Status.SHORTLISTED, 'note': 'Invite to review.'},
        format='json',
    )
    assert response.status_code == 200
    assert response.data['status'] == Application.Status.SHORTLISTED
    history = client.get(f'/api/applications/{application.pk}/history/')
    assert history.status_code == 200
    assert history.data[-1]['note'] == 'Invite to review.'


def test_recruiter_can_update_private_application_notes(recruiter, application):
    client = auth_client(recruiter)
    response = client.patch(
        f'/api/applications/{application.pk}/notes/',
        {'recruiter_notes': 'Strong interview feedback.'},
        format='json',
    )
    assert response.status_code == 200
    assert response.data['recruiter_notes'] == 'Strong interview feedback.'


def test_recruiter_can_schedule_and_cancel_interview(recruiter, application):
    application.status = Application.Status.SHORTLISTED
    application.save(update_fields=['status'])
    client = auth_client(recruiter)
    response = client.post(
        '/api/interviews/',
        {
            'application': application.pk,
            'starts_at': (timezone.now() + timedelta(days=3)).isoformat(),
            'duration_minutes': 30,
            'mode': InterviewSlot.Mode.ONLINE,
            'meeting_link': 'https://hiretrack.demo/review',
        },
        format='json',
    )
    assert response.status_code == 201
    slot_id = response.data['id']
    assert application.__class__.objects.get(pk=application.pk).status == Application.Status.INTERVIEW
    cancelled = client.delete(f'/api/interviews/{slot_id}/')
    assert cancelled.status_code == 200
    assert cancelled.data['status'] == InterviewSlot.Status.CANCELLED


def test_candidate_can_confirm_owned_interview(authenticated_api_client, application):
    slot = InterviewSlot.objects.create(
        application=application,
        starts_at=timezone.now() + timedelta(days=2),
        mode=InterviewSlot.Mode.ONLINE,
        meeting_link='https://hiretrack.demo/meeting',
    )
    response = authenticated_api_client.post(f'/api/interviews/{slot.pk}/confirm/')
    assert response.status_code == 200
    assert response.data['candidate_confirmed'] is True


def test_candidate_can_save_and_remove_open_job(authenticated_api_client, job):
    response = authenticated_api_client.post(
        '/api/saved-jobs/', {'job': job.pk}, format='json'
    )
    assert response.status_code == 201
    saved_id = response.data['id']
    listed = authenticated_api_client.get('/api/saved-jobs/')
    assert listed.status_code == 200
    removed = authenticated_api_client.delete(f'/api/saved-jobs/{saved_id}/')
    assert removed.status_code == 204
    assert not SavedJob.objects.filter(pk=saved_id).exists()


def test_resume_download_returns_pdf_for_owner(authenticated_api_client, resume):
    response = authenticated_api_client.get(f'/api/resumes/{resume.pk}/download/')
    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response.content.startswith(b'%PDF-')


def test_resume_delete_with_application_returns_conflict(
    authenticated_api_client, application
):
    response = authenticated_api_client.delete(f'/api/resumes/{application.resume_id}/')
    assert response.status_code == 409


def test_candidate_can_update_their_profile(authenticated_api_client):
    response = authenticated_api_client.patch(
        '/api/profile/',
        {'headline': 'Senior Python engineer', 'location': 'Lahore'},
        format='json',
    )
    assert response.status_code == 200
    assert response.data['headline'] == 'Senior Python engineer'


def test_recruiter_dashboard_stats_are_company_scoped(recruiter, application):
    client = auth_client(recruiter)
    response = client.get('/api/dashboard/stats/')
    assert response.status_code == 200
    assert response.data['total_applications'] == 1
    assert response.data['applications_by_status'][Application.Status.APPLIED] == 1


def test_recruiter_can_create_a_company_without_one(api_client, recruiter):
    client = auth_client(recruiter)
    response = client.post(
        '/api/companies/',
        {
            'name': 'API Test Company',
            'description': 'A test employer profile.',
            'industry': 'Technology',
            'size': '11-50',
            'location': 'Lahore',
        },
        format='json',
    )
    assert response.status_code == 201
    assert response.data['is_verified'] is False


def test_company_cannot_be_deleted_through_api(recruiter, company):
    response = auth_client(recruiter).delete(f'/api/companies/{company.pk}/')
    assert response.status_code == 405


def test_recruiter_can_publish_their_draft_job(recruiter, company):
    draft = make_job(company=company, status=JobPost.Status.DRAFT)
    response = auth_client(recruiter).post(
        f'/api/jobs/{draft.pk}/set-status/', {'action': 'publish'}, format='json'
    )
    assert response.status_code == 200
    draft.refresh_from_db()
    assert draft.status == JobPost.Status.OPEN
