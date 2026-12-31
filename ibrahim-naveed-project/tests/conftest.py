from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from core.models import Application, CandidateProfile, Company, JobPost, Resume


def make_recruiter(username='recruiter', **kwargs):
    return User.objects.create_user(
        username=username,
        email=f'{username}@hiretrack.test',
        password='TestPass!234',
        role=User.Role.RECRUITER,
        **kwargs,
    )


def make_admin(username='admin'):
    return User.objects.create_superuser(
        username=username,
        email=f'{username}@hiretrack.test',
        password='TestPass!234',
    )


def make_candidate(username='candidate', **kwargs):
    user = User.objects.create_user(
        username=username,
        email=f'{username}@hiretrack.test',
        password='TestPass!234',
        role=User.Role.CANDIDATE,
        **kwargs,
    )
    return CandidateProfile.objects.create(user=user)


def make_company(owner=None, name='Test Company'):
    owner = owner or make_recruiter()
    return Company.objects.create(
        owner=owner,
        name=name,
        description='A fictional company for tests.',
        industry='Technology',
        size=Company.Size.SMALL,
        location='Lahore',
    )


def make_job(company=None, title='Backend Developer', **kwargs):
    company = company or make_company()
    defaults = {
        'description': 'Build and maintain web applications.',
        'requirements': 'Python and Django experience.',
        'location': 'Lahore',
        'deadline': timezone.localdate() + timedelta(days=30),
        'status': JobPost.Status.OPEN,
        'skills_required': 'Python, Django',
    }
    defaults.update(kwargs)
    return JobPost.objects.create(company=company, title=title, **defaults)


def make_pdf_file(name='resume.pdf', content=b'%PDF-1.4\nDemo resume\n%%EOF'):
    return SimpleUploadedFile(name, content, content_type='application/pdf')


def make_resume(profile=None, name='resume.pdf'):
    profile = profile or make_candidate()
    return Resume.objects.create(
        profile=profile,
        filename=name,
        data=b'%PDF-1.4\nDemo resume\n%%EOF',
        size=25,
    )


def make_application(job=None, candidate=None, resume=None, **kwargs):
    candidate = candidate or make_candidate()
    job = job or make_job()
    resume = resume or make_resume(candidate)
    return Application.objects.create(
        job=job,
        candidate=candidate,
        resume=resume,
        **kwargs,
    )


def _make_api_client():
    return APIClient()


def auth_client(user):
    client = APIClient()
    response = client.post(
        '/api/auth/token/',
        {'username': user.username, 'password': 'TestPass!234'},
        format='json',
    )
    if response.status_code != 200:
        raise AssertionError(f'Could not obtain test JWT: {response.status_code} {response.data}')
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


@pytest.fixture(autouse=True)
def clear_cache(settings):
    cache.clear()
    settings.PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']


@pytest.fixture
def api_client(db):
    return _make_api_client()


@pytest.fixture
def candidate(db):
    return make_candidate()


@pytest.fixture
def recruiter(db):
    return make_recruiter()


@pytest.fixture
def company(recruiter):
    return make_company(recruiter)


@pytest.fixture
def job(company):
    return make_job(company)


@pytest.fixture
def resume(candidate):
    return make_resume(candidate)


@pytest.fixture
def application(job, candidate, resume):
    return make_application(job, candidate, resume)


@pytest.fixture
def authenticated_api_client(candidate):
    return auth_client(candidate.user)
