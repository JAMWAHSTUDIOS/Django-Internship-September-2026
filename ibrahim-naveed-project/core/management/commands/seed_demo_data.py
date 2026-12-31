from datetime import datetime, time, timedelta
from os import environ

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from core.models import (
    Application,
    ApplicationStatusHistory,
    CandidateProfile,
    Company,
    InterviewSlot,
    JobPost,
    Resume,
    SavedJob,
)
from core.services import create_resume

User = get_user_model()
DEMO_PASSWORD = 'Demo@12345'
RECRUITER_USERS = ('demo_recruiter', 'demo_recruiter2', 'demo_recruiter3')
CANDIDATE_USERS = tuple(f'demo_candidate{n}' if n > 1 else 'demo_candidate' for n in range(1, 9))

COMPANIES = (
    {
        'name': 'Nova Harbor Labs',
        'industry': 'Information Technology',
        'size': Company.Size.MEDIUM,
        'location': 'Lahore',
        'verified': True,
    },
    {
        'name': 'Crescent Field Analytics',
        'industry': 'Data and Finance',
        'size': Company.Size.SMALL,
        'location': 'Karachi',
        'verified': False,
    },
    {
        'name': 'Ravi Route Operations',
        'industry': 'Logistics and Operations',
        'size': Company.Size.MEDIUM,
        'location': 'Islamabad',
        'verified': False,
    },
)

JOB_TITLES = (
    ('Backend Django Developer', JobPost.JobType.FULL_TIME, JobPost.WorkMode.HYBRID, JobPost.ExperienceLevel.MID, 'Lahore', 'Python, Django, PostgreSQL'),
    ('Frontend Web Developer', JobPost.JobType.FULL_TIME, JobPost.WorkMode.REMOTE, JobPost.ExperienceLevel.ENTRY, 'Remote', 'JavaScript, HTML, CSS'),
    ('Product Designer', JobPost.JobType.CONTRACT, JobPost.WorkMode.HYBRID, JobPost.ExperienceLevel.MID, 'Lahore', 'Figma, prototyping, research'),
    ('Data Analyst', JobPost.JobType.FULL_TIME, JobPost.WorkMode.ONSITE, JobPost.ExperienceLevel.ENTRY, 'Karachi', 'SQL, Excel, Python'),
    ('Data Engineer', JobPost.JobType.FULL_TIME, JobPost.WorkMode.REMOTE, JobPost.ExperienceLevel.SENIOR, 'Remote', 'Python, ETL, PostgreSQL'),
    ('Finance Associate', JobPost.JobType.FULL_TIME, JobPost.WorkMode.ONSITE, JobPost.ExperienceLevel.ENTRY, 'Karachi', 'Financial analysis, Excel'),
    ('Marketing Coordinator', JobPost.JobType.PART_TIME, JobPost.WorkMode.HYBRID, JobPost.ExperienceLevel.ENTRY, 'Lahore', 'Content, analytics, campaigns'),
    ('Operations Coordinator', JobPost.JobType.FULL_TIME, JobPost.WorkMode.ONSITE, JobPost.ExperienceLevel.MID, 'Islamabad', 'Planning, communication, Excel'),
    ('Quality Assurance Engineer', JobPost.JobType.FULL_TIME, JobPost.WorkMode.REMOTE, JobPost.ExperienceLevel.MID, 'Remote', 'Testing, Python, API'),
    ('Cloud Platform Engineer', JobPost.JobType.CONTRACT, JobPost.WorkMode.HYBRID, JobPost.ExperienceLevel.SENIOR, 'Islamabad', 'Linux, cloud, CI/CD'),
    ('UX Research Assistant', JobPost.JobType.INTERNSHIP, JobPost.WorkMode.ONSITE, JobPost.ExperienceLevel.ENTRY, 'Lahore', 'Research, interviews, Figma'),
    ('Business Intelligence Analyst', JobPost.JobType.FULL_TIME, JobPost.WorkMode.HYBRID, JobPost.ExperienceLevel.MID, 'Karachi', 'SQL, dashboards, reporting'),
    ('People Operations Assistant', JobPost.JobType.PART_TIME, JobPost.WorkMode.ONSITE, JobPost.ExperienceLevel.ENTRY, 'Islamabad', 'Recruiting, coordination'),
    ('Mobile App Developer', JobPost.JobType.FULL_TIME, JobPost.WorkMode.REMOTE, JobPost.ExperienceLevel.MID, 'Remote', 'Kotlin, Android, APIs'),
    ('Supply Chain Analyst', JobPost.JobType.FULL_TIME, JobPost.WorkMode.HYBRID, JobPost.ExperienceLevel.MID, 'Islamabad', 'Forecasting, Excel, logistics'),
)

APPLICATIONS = (
    (0, 0, Application.Status.APPLIED),
    (1, 1, Application.Status.SHORTLISTED),
    (2, 2, Application.Status.INTERVIEW),
    (3, 3, Application.Status.HIRED),
    (4, 4, Application.Status.REJECTED),
    (5, 5, Application.Status.APPLIED),
    (6, 6, Application.Status.SHORTLISTED),
    (7, 7, Application.Status.INTERVIEW),
    (8, 8, Application.Status.APPLIED),
    (9, 9, Application.Status.REJECTED),
    (10, 10, Application.Status.SHORTLISTED),
    (11, 11, Application.Status.INTERVIEW),
    (12, 12, Application.Status.HIRED),
    (13, 13, Application.Status.INTERVIEW),
    (14, 14, Application.Status.REJECTED),
    (15, 0, Application.Status.SHORTLISTED),
    (0, 3, Application.Status.INTERVIEW),
    (1, 6, Application.Status.APPLIED),
    (2, 9, Application.Status.HIRED),
    (3, 12, Application.Status.SHORTLISTED),
)


def _minimal_pdf():
    """Build a small, valid one-page PDF resume without an extra dependency."""
    content = b'BT /F1 18 Tf 72 730 Td (HireTrack Demo Resume) Tj ET'
    objects = (
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        (
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
            b'/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>'
        ),
        b'<< /Length ' + str(len(content)).encode() + b' >>\nstream\n' + content + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    )
    data = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f'{index} 0 obj\n'.encode() + body + b'\nendobj\n')
    xref_position = len(data)
    data.extend(f'xref\n0 {len(offsets)}\n'.encode())
    data.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        data.extend(f'{offset:010} 00000 n \n'.encode())
    data.extend(
        f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n'
        f'startxref\n{xref_position}\n%%EOF\n'.encode()
    )
    return bytes(data)


def _user_data(role, first_name, last_name, email, phone):
    return {
        'role': role,
        'first_name': first_name,
        'last_name': last_name,
        'email': email,
        'phone': phone,
        'is_active': True,
    }


def _ensure_demo_password(user):
    """Make documented demo accounts usable without resetting custom passwords."""
    if not user.check_password(DEMO_PASSWORD):
        user.set_password(DEMO_PASSWORD)
        user.save(update_fields=['password'])


class Command(BaseCommand):
    """Create repeatable demo accounts and hiring data for local review."""

    help = 'Seed fictional HireTrack demo data. Use --reset to replace demo records.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete only the known demo users and their related demo records first.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options['reset']:
            self._reset_demo_records()
            self.stdout.write('Removed existing demo records.')

        recruiters = self._create_recruiters()
        companies = self._create_companies(recruiters)
        jobs = self._create_jobs(companies)
        candidates = self._create_candidates()
        profiles = self._create_profiles_and_resumes(candidates)
        applications = self._create_applications(jobs, profiles, recruiters)
        self._create_interviews(applications, recruiters)
        self._create_saved_jobs(jobs, profiles)
        self._create_optional_admin()

        self.stdout.write(
            self.style.SUCCESS(
                'Demo data ready: 3 recruiters, 3 companies, 15 jobs, 8 candidates, '
                f'{len(applications)} applications, 5 interviews, and saved jobs.'
            )
        )
        self.stdout.write('Shared demo password: Demo@12345')

    def _reset_demo_records(self):
        recruiter_users = User.objects.filter(username__in=RECRUITER_USERS)
        candidate_users = User.objects.filter(username__in=CANDIDATE_USERS)
        companies = Company.objects.filter(owner__in=recruiter_users)
        applications = Application.objects.filter(job__company__in=companies)
        SavedJob.objects.filter(candidate__user__in=candidate_users).delete()
        SavedJob.objects.filter(job__company__in=companies).delete()
        applications.delete()
        companies.delete()
        CandidateProfile.objects.filter(user__in=candidate_users).delete()
        User.objects.filter(username__in=(*RECRUITER_USERS, *CANDIDATE_USERS)).delete()

    def _create_recruiters(self):
        recruiters = []
        names = (
            ('Areeba', 'Siddiqui'),
            ('Hamza', 'Qureshi'),
            ('Maham', 'Raza'),
        )
        for index, username in enumerate(RECRUITER_USERS):
            first_name, last_name = names[index]
            user, _ = User.objects.get_or_create(
                username=username,
                defaults=_user_data(
                    User.Role.RECRUITER,
                    first_name,
                    last_name,
                    f'{username}@hiretrack.demo',
                    f'+92 300 555 01{index:02d}',
                ),
            )
            _ensure_demo_password(user)
            recruiters.append(user)
        return recruiters

    def _create_companies(self, recruiters):
        companies = []
        for recruiter, data in zip(recruiters, COMPANIES):
            company, _ = Company.objects.get_or_create(
                owner=recruiter,
                defaults={
                    'name': data['name'],
                    'description': (
                        f'{data["name"]} is a fictional Pakistan-based team building '
                        'practical services for local businesses.'
                    ),
                    'industry': data['industry'],
                    'size': data['size'],
                    'location': data['location'],
                    'is_verified': data['verified'],
                },
            )
            companies.append(company)
        return companies

    def _create_jobs(self, companies):
        jobs = []
        today = timezone.localdate()
        for index, job_data in enumerate(JOB_TITLES):
            title, job_type, mode, level, location, skills = job_data
            company = companies[index % len(companies)]
            slug = slugify(f'{title}-{company.slug}')[:170]
            status_value = (
                JobPost.Status.CLOSED
                if index == 14
                else JobPost.Status.DRAFT
                if index in (5, 10)
                else JobPost.Status.OPEN
            )
            deadline = today + timedelta(days=60 + index)
            job, _ = JobPost.objects.get_or_create(
                slug=slug,
                defaults={
                    'company': company,
                    'title': title,
                    'description': (
                        f'Join the fictional {company.name} team as a {title}. '
                        'Work with colleagues to ship useful, reliable outcomes.'
                    ),
                    'requirements': f'Experience with {skills} and clear written communication.',
                    'location': location,
                    'job_type': job_type,
                    'work_mode': mode,
                    'experience_level': level,
                    'salary_min': 90000 + index * 5000,
                    'salary_max': 150000 + index * 7000,
                    'skills_required': skills,
                    'deadline': deadline,
                    'status': status_value,
                },
            )
            jobs.append(job)
        return jobs

    def _create_candidates(self):
        names = (
            ('Sara', 'Malik'),
            ('Bilal', 'Ahmed'),
            ('Noor', 'Khan'),
            ('Zain', 'Ali'),
            ('Hira', 'Iqbal'),
            ('Daniyal', 'Sheikh'),
            ('Mehwish', 'Tariq'),
            ('Usman', 'Farooq'),
        )
        candidates = []
        for index, username in enumerate(CANDIDATE_USERS):
            first_name, last_name = names[index]
            user, _ = User.objects.get_or_create(
                username=username,
                defaults=_user_data(
                    User.Role.CANDIDATE,
                    first_name,
                    last_name,
                    f'{username}@hiretrack.demo',
                    f'+92 321 555 02{index:02d}',
                ),
            )
            _ensure_demo_password(user)
            candidates.append(user)
        return candidates

    def _create_profiles_and_resumes(self, candidates):
        profiles = []
        pdf = _minimal_pdf()
        for index, user in enumerate(candidates):
            profile, _ = CandidateProfile.objects.get_or_create(
                user=user,
                defaults={
                    'headline': (
                        'Software engineer' if index % 2 == 0 else 'Analyst and problem solver'
                    ),
                    'summary': 'A fictional candidate profile for local HireTrack demonstrations.',
                    'location': ('Lahore', 'Karachi', 'Islamabad', 'Remote')[index % 4],
                    'phone': user.phone,
                    'skills': ('Python, Django, SQL' if index % 2 == 0 else 'Excel, SQL, research'),
                    'experience_years': index % 6,
                    'education': 'BS Software Engineering',
                },
            )
            filename = f'{user.username}-resume.pdf'
            resume = Resume.objects.filter(profile=profile, filename=filename).first()
            if resume is None:
                resume = create_resume(
                    profile,
                    SimpleUploadedFile(filename, pdf, content_type='application/pdf'),
                )
            elif profile.current_resume_id is None:
                profile.current_resume = resume
                profile.save(update_fields=['current_resume', 'updated_at'])
            profiles.append(profile)
        return profiles

    def _create_applications(self, jobs, profiles, recruiters):
        created = []
        status_paths = {
            Application.Status.APPLIED: (Application.Status.APPLIED,),
            Application.Status.SHORTLISTED: (
                Application.Status.APPLIED,
                Application.Status.SHORTLISTED,
            ),
            Application.Status.INTERVIEW: (
                Application.Status.APPLIED,
                Application.Status.SHORTLISTED,
                Application.Status.INTERVIEW,
            ),
            Application.Status.HIRED: (
                Application.Status.APPLIED,
                Application.Status.SHORTLISTED,
                Application.Status.INTERVIEW,
                Application.Status.HIRED,
            ),
            Application.Status.REJECTED: (
                Application.Status.APPLIED,
                Application.Status.REJECTED,
            ),
        }
        for index, (candidate_index, job_index, target_status) in enumerate(APPLICATIONS):
            profile = profiles[candidate_index % len(profiles)]
            job = jobs[job_index]
            resume = profile.resumes.order_by('-uploaded_at').first()
            application, _ = Application.objects.get_or_create(
                job=job,
                candidate=profile,
                defaults={
                    'resume': resume,
                    'cover_letter': (
                        f'I am interested in the {job.title} role and bring relevant '
                        'experience in the listed skills.'
                    ),
                    'status': target_status,
                    'recruiter_notes': 'Demo note: review the candidate portfolio and interview feedback.',
                },
            )
            if application.status != target_status:
                application.status = target_status
                application.save(update_fields=['status', 'updated_at'])
            recruiter = next(
                user for user in recruiters if user.pk == job.company.owner_id
            )
            for path_index, path_status in enumerate(status_paths[target_status]):
                previous = '' if path_index == 0 else status_paths[target_status][path_index - 1]
                ApplicationStatusHistory.objects.get_or_create(
                    application=application,
                    to_status=path_status,
                    defaults={
                        'from_status': previous,
                        'changed_by': profile.user if path_index == 0 else recruiter,
                        'note': (
                            'Application submitted'
                            if path_index == 0
                            else f'Demo pipeline update to {path_status.title()}.'
                        ),
                    },
                )
            created.append(application)
        return created

    def _create_interviews(self, applications, recruiters):
        interview_apps = [
            application
            for application in applications
            if application.status == Application.Status.INTERVIEW
        ][:5]
        for index, application in enumerate(interview_apps):
            recruiter = next(
                user for user in recruiters if user.pk == application.job.company.owner_id
            )
            starts_at = timezone.make_aware(
                datetime.combine(
                    timezone.localdate() + timedelta(days=3 + index),
                    time(hour=10 + index % 3),
                )
            )
            slot, _ = InterviewSlot.objects.get_or_create(
                application=application,
                starts_at=starts_at,
                defaults={
                    'scheduled_by': recruiter,
                    'duration_minutes': 45,
                    'mode': InterviewSlot.Mode.PHONE,
                    'instructions': 'The recruiter will call using the phone number in your profile.',
                    'status': InterviewSlot.Status.SCHEDULED,
                    'candidate_confirmed': index % 2 == 0,
                },
            )
            slot.full_clean()
            slot.save()

    def _create_saved_jobs(self, jobs, profiles):
        for index, profile in enumerate(profiles[:6]):
            job = jobs[(index + 2) % len(jobs)]
            if job.status == JobPost.Status.OPEN:
                SavedJob.objects.get_or_create(candidate=profile, job=job)

    def _create_optional_admin(self):
        username = environ.get('DJANGO_SUPERUSER_USERNAME')
        password = environ.get('DJANGO_SUPERUSER_PASSWORD')
        if not username or not password:
            self.stdout.write('Optional admin skipped: set DJANGO_SUPERUSER_USERNAME and DJANGO_SUPERUSER_PASSWORD.')
            return
        email = environ.get('DJANGO_SUPERUSER_EMAIL', '')
        admin, created = User.objects.get_or_create(
            username=username,
            defaults={
                'email': email,
                'is_staff': True,
                'is_superuser': True,
                'is_active': True,
            },
        )
        if created:
            admin.set_password(password)
            admin.save()
            self.stdout.write('Created optional admin from environment settings.')
        else:
            self.stdout.write('Optional admin already exists; left it unchanged.')
