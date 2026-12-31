from django.urls import path

from core import views

app_name = 'core'

urlpatterns = [
    # Public & utility
    path('', views.home_view, name='home'),
    path('jobs/', views.job_list_view, name='job_list'),
    path('jobs/<slug:slug>/', views.job_detail_view, name='job_detail'),
    path('companies/', views.company_list_view, name='company_list'),
    path('companies/<slug:slug>/', views.company_detail_view, name='company_detail'),
    path('healthz/', views.healthz_view, name='healthz'),
    # Candidate
    path('candidate/profile/', views.candidate_profile_view, name='candidate_profile'),
    path('candidate/resumes/', views.candidate_resumes_view, name='candidate_resumes'),
    path(
        'candidate/resumes/<int:pk>/make-current/',
        views.resume_make_current_view,
        name='resume_make_current',
    ),
    path(
        'candidate/resumes/<int:pk>/delete/',
        views.resume_delete_view,
        name='resume_delete',
    ),
    path('jobs/<slug:slug>/apply/', views.job_apply_view, name='job_apply'),
    path('jobs/<slug:slug>/save/', views.job_save_toggle_view, name='job_save_toggle'),
    path('candidate/saved-jobs/', views.candidate_saved_jobs_view, name='candidate_saved_jobs'),
    path(
        'candidate/applications/',
        views.candidate_applications_view,
        name='candidate_applications',
    ),
    path(
        'candidate/applications/<int:pk>/',
        views.candidate_application_detail_view,
        name='candidate_application_detail',
    ),
    path(
        'candidate/applications/<int:pk>/withdraw/',
        views.candidate_application_withdraw_view,
        name='candidate_application_withdraw',
    ),
    path(
        'candidate/interviews/<int:pk>/confirm/',
        views.candidate_interview_confirm_view,
        name='candidate_interview_confirm',
    ),
    # Recruiter
    path('recruiter/dashboard/', views.recruiter_dashboard_view, name='recruiter_dashboard'),
    path('recruiter/company/create/', views.company_create_view, name='company_create'),
    path('recruiter/company/edit/', views.company_edit_view, name='company_edit'),
    path('recruiter/jobs/', views.recruiter_jobs_view, name='recruiter_jobs'),
    path('recruiter/jobs/new/', views.recruiter_job_create_view, name='recruiter_job_create'),
    path('recruiter/jobs/<int:pk>/edit/', views.recruiter_job_edit_view, name='recruiter_job_edit'),
    path(
        'recruiter/jobs/<int:pk>/delete/',
        views.recruiter_job_delete_view,
        name='recruiter_job_delete',
    ),
    path(
        'recruiter/jobs/<int:pk>/status/',
        views.recruiter_job_status_view,
        name='recruiter_job_status',
    ),
    path(
        'recruiter/jobs/<int:pk>/applicants/',
        views.recruiter_job_applicants_view,
        name='recruiter_job_applicants',
    ),
    path(
        'recruiter/jobs/<int:pk>/pipeline/',
        views.recruiter_job_pipeline_view,
        name='recruiter_job_pipeline',
    ),
    path(
        'recruiter/jobs/<int:pk>/applicants.csv',
        views.recruiter_job_applicants_csv_view,
        name='recruiter_job_applicants_csv',
    ),
    path(
        'recruiter/applications/<int:pk>/',
        views.recruiter_application_detail_view,
        name='recruiter_application_detail',
    ),
    path(
        'recruiter/applications/<int:pk>/status/',
        views.recruiter_application_status_view,
        name='recruiter_application_status',
    ),
    path(
        'recruiter/applications/<int:pk>/notes/',
        views.recruiter_application_notes_view,
        name='recruiter_application_notes',
    ),
    path(
        'recruiter/applications/<int:pk>/interviews/new/',
        views.recruiter_interview_create_view,
        name='recruiter_interview_create',
    ),
    path('recruiter/interviews/', views.recruiter_interviews_view, name='recruiter_interviews'),
    path(
        'recruiter/interviews/<int:pk>/cancel/',
        views.recruiter_interview_cancel_view,
        name='recruiter_interview_cancel',
    ),
    path(
        'recruiter/interviews/<int:pk>/complete/',
        views.recruiter_interview_complete_view,
        name='recruiter_interview_complete',
    ),
    # Resumes & Admin
    path('resumes/<int:pk>/download/', views.resume_download_view, name='resume_download'),
    path('dashboard/admin/', views.admin_dashboard_view, name='admin_dashboard'),
]
