from io import StringIO

from django.core.management import call_command

from accounts.models import User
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


def _demo_counts():
    return (
        User.objects.filter(username__startswith='demo_').count(),
        Company.objects.filter(owner__username__startswith='demo_recruiter').count(),
        JobPost.objects.filter(company__owner__username__startswith='demo_recruiter').count(),
        CandidateProfile.objects.filter(user__username__startswith='demo_candidate').count(),
        Resume.objects.filter(profile__user__username__startswith='demo_candidate').count(),
        Application.objects.filter(
            job__company__owner__username__startswith='demo_recruiter'
        ).count(),
        ApplicationStatusHistory.objects.filter(
            application__job__company__owner__username__startswith='demo_recruiter'
        ).count(),
        InterviewSlot.objects.filter(
            application__job__company__owner__username__startswith='demo_recruiter'
        ).count(),
        SavedJob.objects.filter(candidate__user__username__startswith='demo_candidate').count(),
    )


def test_seed_demo_data_is_repeatable_and_resettable(db, monkeypatch):
    monkeypatch.delenv('DJANGO_SUPERUSER_USERNAME', raising=False)
    monkeypatch.delenv('DJANGO_SUPERUSER_PASSWORD', raising=False)
    call_command('seed_demo_data', stdout=StringIO())
    assert User.objects.get(username='demo_recruiter').check_password('Demo@12345')
    assert User.objects.get(username='demo_candidate').check_password('Demo@12345')
    first_counts = _demo_counts()
    demo_interviews = InterviewSlot.objects.filter(
        application__job__company__owner__username__startswith='demo_recruiter'
    )
    assert demo_interviews.count() == 5
    assert not demo_interviews.exclude(mode=InterviewSlot.Mode.PHONE, meeting_link='').exists()
    call_command('seed_demo_data', stdout=StringIO())
    assert _demo_counts() == first_counts
    assert User.objects.get(username='demo_recruiter').check_password('Demo@12345')
    assert first_counts[:6] == (11, 3, 15, 8, 8, 20)
    call_command('seed_demo_data', '--reset', stdout=StringIO())
    assert _demo_counts() == first_counts
