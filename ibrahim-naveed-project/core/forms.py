from django import forms

from core.mixins import BootstrapFormMixin
from core.models import (
    Application,
    CandidateProfile,
    Company,
    InterviewSlot,
    JobPost,
    Resume,
)
from core.services import validate_resume_pdf


class CompanyForm(BootstrapFormMixin, forms.ModelForm):
    """Form for creating or updating a recruiter's company profile."""

    class Meta:
        model = Company
        fields = ('name', 'industry', 'size', 'location', 'description', 'website', 'logo_url')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
            'website': forms.URLInput(attrs={'placeholder': 'https://your-company.example'}),
            'logo_url': forms.URLInput(attrs={'placeholder': 'https://.../logo.png'}),
        }


class JobPostForm(BootstrapFormMixin, forms.ModelForm):
    """Form for creating and editing job listings."""

    class Meta:
        model = JobPost
        fields = (
            'title',
            'location',
            'job_type',
            'work_mode',
            'experience_level',
            'salary_min',
            'salary_max',
            'salary_currency',
            'skills_required',
            'deadline',
            'status',
            'description',
            'requirements',
        )
        widgets = {
            'deadline': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 5}),
            'requirements': forms.Textarea(attrs={'rows': 4}),
            'skills_required': forms.TextInput(
                attrs={'placeholder': 'Python, Django, PostgreSQL, REST API'}
            ),
        }


class CandidateProfileForm(BootstrapFormMixin, forms.ModelForm):
    """Form for editing candidate career profile details."""

    class Meta:
        model = CandidateProfile
        fields = (
            'headline',
            'location',
            'phone',
            'experience_years',
            'education',
            'skills',
            'summary',
            'linkedin_url',
            'github_url',
        )
        widgets = {
            'headline': forms.TextInput(
                attrs={'placeholder': 'e.g. Backend Software Engineer (Django / Python)'}
            ),
            'skills': forms.TextInput(attrs={'placeholder': 'Python, Django, SQL, Git'}),
            'summary': forms.Textarea(attrs={'rows': 4}),
        }


class ResumeUploadForm(BootstrapFormMixin, forms.Form):
    """Form for uploading a PDF resume up to 2 MB."""

    file = forms.FileField(
        label='PDF Resume (max 2 MB)',
        help_text='Only .pdf files up to 2 MB are accepted.',
        widget=forms.ClearableFileInput(attrs={'accept': '.pdf,application/pdf'}),
    )

    def clean_file(self):
        uploaded = self.cleaned_data.get('file')
        validate_resume_pdf(uploaded)
        return uploaded


class ApplicationForm(BootstrapFormMixin, forms.Form):
    """Form for applying to a job with a chosen resume and optional cover letter."""

    resume = forms.ModelChoiceField(
        queryset=Resume.objects.none(),
        empty_label=None,
        label='Select resume',
    )
    cover_letter = forms.CharField(
        required=False,
        label='Cover letter',
        widget=forms.Textarea(
            attrs={'rows': 5, 'placeholder': 'Share why you are a strong fit for this role.'}
        ),
    )

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        if profile is not None:
            self.fields['resume'].queryset = profile.resumes.defer('data')
            if profile.current_resume_id:
                self.fields['resume'].initial = profile.current_resume_id


class RecruiterNoteForm(BootstrapFormMixin, forms.ModelForm):
    """Form for updating private recruiter evaluation notes on an application."""

    class Meta:
        model = Application
        fields = ('recruiter_notes',)
        labels = {'recruiter_notes': 'Private recruiter notes'}
        widgets = {
            'recruiter_notes': forms.Textarea(
                attrs={'rows': 4, 'placeholder': 'Visible only to your recruiting team.'}
            ),
        }


class InterviewSlotForm(BootstrapFormMixin, forms.ModelForm):
    """Form for scheduling an interview slot with overlap and mode validation."""

    class Meta:
        model = InterviewSlot
        fields = (
            'starts_at',
            'duration_minutes',
            'mode',
            'meeting_link',
            'location',
            'instructions',
        )
        widgets = {
            'starts_at': forms.DateTimeInput(
                attrs={'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'meeting_link': forms.URLInput(attrs={'placeholder': 'https://meet.hiretrack.demo/...'}),
            'location': forms.TextInput(attrs={'placeholder': 'Office address and room'}),
            'instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, application=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['starts_at'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M']
        if application is not None:
            self.instance.application = application
