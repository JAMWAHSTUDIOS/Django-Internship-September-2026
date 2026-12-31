from datetime import timedelta

from conftest import make_application, make_candidate, make_job, make_resume
from django.urls import reverse
from django.utils import timezone

from core.models import Application, InterviewSlot, JobPost


def test_home_page_loads(client, db):
    response = client.get(reverse('core:home'))
    assert response.status_code == 200


def test_candidate_cannot_open_recruiter_dashboard(client, candidate, db):
    client.force_login(candidate.user)
    response = client.get(reverse('core:recruiter_dashboard'))
    assert response.status_code == 403


def test_signup_creates_candidate_profile(client, db):
    response = client.post(
        reverse('accounts:signup'),
        {
            'username': 'new-candidate',
            'email': 'new-candidate@hiretrack.test',
            'first_name': 'New',
            'last_name': 'Candidate',
            'phone': '+92 300 1234567',
            'role': 'CANDIDATE',
            'password1': 'StrongPass!234',
            'password2': 'StrongPass!234',
        },
    )
    assert response.status_code == 302
    assert response.url == reverse('dashboard')
    assert client.session['_auth_user_id']


def test_signup_for_recruiter_redirects_to_company_setup(client, db):
    response = client.post(
        reverse('accounts:signup'),
        {
            'username': 'new-recruiter',
            'email': 'new-recruiter@hiretrack.test',
            'first_name': 'New',
            'last_name': 'Recruiter',
            'phone': '+92 300 1234567',
            'role': 'RECRUITER',
            'password1': 'StrongPass!234',
            'password2': 'StrongPass!234',
        },
    )
    assert response.status_code == 302
    assert response.url == reverse('core:company_create')


def test_logout_is_post_only(client, candidate):
    client.force_login(candidate.user)
    assert client.get(reverse('accounts:logout')).status_code == 405
    assert client.post(reverse('accounts:logout')).status_code == 302


def test_dashboard_redirects_candidate_to_applications(client, candidate):
    client.force_login(candidate.user)
    response = client.get(reverse('dashboard'))
    assert response.status_code == 302
    assert response.url == reverse('core:candidate_applications')


def test_job_search_filters_by_title(client, company, db):
    make_job(company=company, title='Backend Engineer')
    make_job(company=company, title='Product Designer')
    response = client.get(reverse('core:job_list'), {'q': 'Backend'})
    assert response.status_code == 200
    assert 'Backend Engineer' in response.content.decode()
    assert 'Product Designer' not in response.content.decode()


def test_draft_job_detail_is_hidden(client, company, db):
    job = make_job(company=company, status=JobPost.Status.DRAFT)
    response = client.get(reverse('core:job_detail', kwargs={'slug': job.slug}))
    assert response.status_code == 404


def test_candidate_can_apply_to_open_job(client, candidate, company):
    from core.forms import ApplicationForm

    resume = make_resume(candidate)
    form = ApplicationForm(
        {'resume': str(resume.pk), 'cover_letter': 'Interested in this role.'}, profile=candidate
    )
    assert form.is_valid(), form.errors
    job = make_job(company=company)
    client.force_login(candidate.user)
    response = client.post(
        reverse('core:job_apply', kwargs={'slug': job.slug}),
        {'resume': str(resume.pk), 'cover_letter': 'Interested in this role.'},
    )
    assert response.wsgi_request.POST['resume'] == str(resume.pk)
    assert response.status_code == 302
    assert Application.objects.filter(job=job, candidate=candidate).exists()


def test_duplicate_apply_shows_helpful_message(client, application):
    client.force_login(application.candidate.user)
    response = client.post(
        reverse('core:job_apply', kwargs={'slug': application.job.slug}),
        {'resume': application.resume_id},
        follow=True,
    )
    assert response.status_code == 200
    assert any('already applied' in str(message).lower() for message in response.context['messages'])


def test_save_job_toggle_creates_and_removes_bookmark(client, candidate, job):
    client.force_login(candidate.user)
    url = reverse('core:job_save_toggle', kwargs={'slug': job.slug})
    client.post(url)
    assert candidate.saved_jobs.filter(job=job).exists()
    client.post(url)
    assert not candidate.saved_jobs.filter(job=job).exists()


def test_resume_download_requires_owner_login(client, resume):
    url = reverse('core:resume_download', kwargs={'pk': resume.pk})
    assert client.get(url).status_code == 302
    client.force_login(resume.profile.user)
    response = client.get(url)
    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response['X-Content-Type-Options'] == 'nosniff'


def test_other_candidate_cannot_download_resume(client, resume):
    other = make_candidate(username='other-candidate')
    client.force_login(other.user)
    assert client.get(reverse('core:resume_download', kwargs={'pk': resume.pk})).status_code == 404


def test_other_recruiter_cannot_view_application(client, application):
    from conftest import make_recruiter

    from core.models import Company

    other_recruiter = make_recruiter(username='other-recruiter')
    Company.objects.create(
        owner=other_recruiter,
        name='Other Test Company',
        description='Another fictional company.',
        industry='Technology',
        size='11-50',
        location='Lahore',
    )
    client.force_login(other_recruiter)
    response = client.get(
        reverse('core:recruiter_application_detail', kwargs={'pk': application.pk})
    )
    assert response.status_code == 404


def test_pipeline_board_displays_status_columns(client, company, recruiter, application):
    application.job.company = company
    application.job.save()
    client.force_login(recruiter)
    response = client.get(
        reverse('core:recruiter_job_pipeline', kwargs={'pk': application.job_id})
    )
    assert response.status_code == 200
    assert 'Shortlisted' in response.content.decode()


def test_csv_export_prefixes_formula_like_cells(client, company, recruiter, job):
    candidate = make_candidate(username='csv-candidate', first_name='=2+2', last_name='User')
    resume = make_resume(candidate)
    make_application(job=job, candidate=candidate, resume=resume)
    client.force_login(recruiter)
    response = client.get(
        reverse('core:recruiter_job_applicants_csv', kwargs={'pk': job.pk})
    )
    assert response.status_code == 200
    assert response['Content-Type'] == 'text/csv'
    assert "'=2+2 User" in response.content.decode()


def test_healthz_returns_ok(client, db):
    response = client.get('/healthz/')
    assert response.status_code == 200
    assert response.content == b'ok'


def test_closed_job_apply_is_rejected(client, candidate, company):
    job = make_job(company=company, status=JobPost.Status.CLOSED)
    resume = make_resume(candidate)
    client.force_login(candidate.user)
    response = client.post(
        reverse('core:job_apply', kwargs={'slug': job.slug}),
        {'resume': resume.pk},
    )
    assert response.status_code == 302
    assert not Application.objects.filter(job=job, candidate=candidate).exists()


def test_interview_confirmation_is_candidate_owned(client, application):
    slot = InterviewSlot.objects.create(
        application=application,
        starts_at=timezone.now() + timedelta(days=2),
        mode=InterviewSlot.Mode.ONLINE,
        meeting_link='https://hiretrack.demo/meeting',
    )
    client.force_login(application.candidate.user)
    response = client.post(
        reverse('core:candidate_interview_confirm', kwargs={'pk': slot.pk})
    )
    assert response.status_code == 302
    slot.refresh_from_db()
    assert slot.candidate_confirmed


def test_company_list_and_detail_load(client, company, job):
    assert client.get(reverse('core:company_list')).status_code == 200
    detail = client.get(reverse('core:company_detail', kwargs={'slug': company.slug}))
    assert detail.status_code == 200
    assert job.title in detail.content.decode()


def test_candidate_profile_can_be_updated(client, candidate):
    client.force_login(candidate.user)
    response = client.post(
        reverse('core:candidate_profile'),
        {
            'headline': 'Python engineer',
            'summary': 'Builds web applications.',
            'location': 'Lahore',
            'phone': candidate.phone,
            'experience_years': '3',
            'education': 'BS Software Engineering',
            'skills': 'Python, Django',
            'linkedin_url': '',
            'github_url': '',
        },
    )
    assert response.status_code == 302
    candidate.refresh_from_db()
    assert candidate.headline == 'Python engineer'


def test_candidate_can_upload_and_set_current_resume(client, candidate):
    from conftest import make_pdf_file

    client.force_login(candidate.user)
    response = client.post(
        reverse('core:candidate_resumes'), {'file': make_pdf_file()}
    )
    assert response.status_code == 302
    resume = candidate.resumes.get()
    candidate.refresh_from_db()
    assert candidate.current_resume_id == resume.pk
    second = make_resume(candidate, name='second.pdf')
    response = client.post(
        reverse('core:resume_make_current', kwargs={'pk': second.pk}),
    )
    assert response.status_code == 302
    candidate.refresh_from_db()
    assert candidate.current_resume_id == second.pk


def test_candidate_cannot_delete_resume_used_by_application(client, application):
    client.force_login(application.candidate.user)
    response = client.post(
        reverse('core:resume_delete', kwargs={'pk': application.resume_id}),
        follow=True,
    )
    assert response.status_code == 200
    assert application.resume.__class__.objects.filter(pk=application.resume_id).exists()


def test_candidate_can_open_saved_jobs_and_application_pages(client, application):
    application.candidate.saved_jobs.create(job=application.job)
    client.force_login(application.candidate.user)
    assert client.get(reverse('core:candidate_saved_jobs')).status_code == 200
    assert client.get(reverse('core:candidate_applications')).status_code == 200
    detail = client.get(
        reverse('core:candidate_application_detail', kwargs={'pk': application.pk})
    )
    assert detail.status_code == 200


def test_candidate_can_withdraw_only_applied_application(client, application):
    client.force_login(application.candidate.user)
    response = client.post(
        reverse('core:candidate_application_withdraw', kwargs={'pk': application.pk})
    )
    assert response.status_code == 302
    assert not Application.objects.filter(pk=application.pk).exists()


def test_candidate_cannot_withdraw_after_shortlisting(client, application):
    application.status = Application.Status.SHORTLISTED
    application.save(update_fields=['status'])
    client.force_login(application.candidate.user)
    response = client.post(
        reverse('core:candidate_application_withdraw', kwargs={'pk': application.pk})
    )
    assert response.status_code == 302
    assert Application.objects.filter(pk=application.pk).exists()


def test_recruiter_dashboard_and_job_lists_render(client, recruiter, company, job):
    client.force_login(recruiter)
    assert client.get(reverse('core:recruiter_dashboard')).status_code == 200
    assert client.get(reverse('core:recruiter_jobs')).status_code == 200
    assert client.get(reverse('core:recruiter_interviews')).status_code == 200


def test_recruiter_can_create_company(client, recruiter):
    client.force_login(recruiter)
    response = client.post(
        reverse('core:company_create'),
        {
            'name': 'New Test Employer',
            'industry': 'Technology',
            'size': '11-50',
            'location': 'Lahore',
            'description': 'A company created in a web test.',
            'website': '',
            'logo_url': '',
        },
    )
    assert response.status_code == 302
    assert recruiter.company.name == 'New Test Employer'


def test_recruiter_can_close_job(client, recruiter, job):
    client.force_login(recruiter)
    response = client.post(
        reverse('core:recruiter_job_status', kwargs={'pk': job.pk}),
        {'action': 'close'},
    )
    assert response.status_code == 302
    job.refresh_from_db()
    assert job.status == JobPost.Status.CLOSED


def test_recruiter_can_delete_job_without_applications(client, recruiter, job):
    client.force_login(recruiter)
    response = client.post(reverse('core:recruiter_job_delete', kwargs={'pk': job.pk}))
    assert response.status_code == 302
    assert not JobPost.objects.filter(pk=job.pk).exists()


def test_recruiter_job_with_applications_cannot_be_deleted(client, recruiter, application):
    client.force_login(recruiter)
    response = client.post(
        reverse('core:recruiter_job_delete', kwargs={'pk': application.job_id}), follow=True
    )
    assert response.status_code == 200
    assert JobPost.objects.filter(pk=application.job_id).exists()


def test_recruiter_can_view_applicants_and_private_detail(client, recruiter, application):
    client.force_login(recruiter)
    applicants = client.get(
        reverse('core:recruiter_job_applicants', kwargs={'pk': application.job_id}),
        {'status': 'APPLIED', 'min_exp': '0', 'q': 'candidate', 'sort': 'oldest'},
    )
    assert applicants.status_code == 200
    detail = client.get(
        reverse('core:recruiter_application_detail', kwargs={'pk': application.pk})
    )
    assert detail.status_code == 200


def test_recruiter_can_change_status_and_save_private_notes(client, recruiter, application):
    client.force_login(recruiter)
    response = client.post(
        reverse('core:recruiter_application_status', kwargs={'pk': application.pk}),
        {'status': Application.Status.SHORTLISTED, 'note': 'Advance to interview.'},
    )
    assert response.status_code == 302
    application.refresh_from_db()
    assert application.status == Application.Status.SHORTLISTED
    client.post(
        reverse('core:recruiter_application_notes', kwargs={'pk': application.pk}),
        {'recruiter_notes': 'Private assessment.'},
    )
    application.refresh_from_db()
    assert application.recruiter_notes == 'Private assessment.'


def test_recruiter_can_schedule_and_complete_interview(client, recruiter, application):
    application.status = Application.Status.SHORTLISTED
    application.save(update_fields=['status'])
    client.force_login(recruiter)
    start = timezone.localtime(timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M')
    response = client.post(
        reverse('core:recruiter_interview_create', kwargs={'pk': application.pk}),
        {
            'starts_at': start,
            'duration_minutes': '30',
            'mode': InterviewSlot.Mode.ONLINE,
            'meeting_link': 'https://hiretrack.demo/interview',
            'location': '',
            'instructions': 'Join from your computer.',
        },
    )
    assert response.status_code == 302
    slot = application.interviews.get()
    response = client.post(reverse('core:recruiter_interview_complete', kwargs={'pk': slot.pk}))
    assert response.status_code == 302
    slot.refresh_from_db()
    assert slot.status == InterviewSlot.Status.COMPLETED


def test_recruiter_can_download_applicant_resume(client, recruiter, application):
    client.force_login(recruiter)
    response = client.get(reverse('core:resume_download', kwargs={'pk': application.resume_id}))
    assert response.status_code == 200
    assert response.content.startswith(b'%PDF-')


def test_admin_dashboard_can_verify_and_unverify_company(client, company, db):
    from conftest import make_admin

    client.force_login(make_admin())
    assert client.get(reverse('core:admin_dashboard')).status_code == 200
    response = client.post(
        reverse('core:admin_dashboard'), {'company_id': company.pk, 'action': 'verify'}
    )
    assert response.status_code == 302
    company.refresh_from_db()
    assert company.is_verified
    client.post(
        reverse('core:admin_dashboard'), {'company_id': company.pk, 'action': 'unverify'}
    )
    company.refresh_from_db()
    assert not company.is_verified
