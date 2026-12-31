import django_filters

from core.models import Application, JobPost


class JobFilter(django_filters.FilterSet):
    """FilterSet for querying jobs by type, mode, experience, location, company, and status."""

    location = django_filters.CharFilter(field_name='location', lookup_expr='icontains')

    class Meta:
        model = JobPost
        fields = (
            'job_type',
            'work_mode',
            'experience_level',
            'location',
            'company',
            'status',
        )


class ApplicationFilter(django_filters.FilterSet):
    """FilterSet for filtering applications by job or pipeline status."""

    class Meta:
        model = Application
        fields = ('job', 'status')
