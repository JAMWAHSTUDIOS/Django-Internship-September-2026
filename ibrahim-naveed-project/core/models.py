from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import phone_validator


def generate_unique_slug(instance, source_text, model_cls):
    """Generate a unique slug from source_text, appending -2, -3 on collisions."""
    base_slug = slugify(source_text)[:90] or 'item'
    candidate = base_slug
    counter = 2
    while model_cls.objects.filter(slug=candidate).exclude(pk=instance.pk).exists():
        candidate = f'{base_slug}-{counter}'
        counter += 1
    return candidate


class Company(models.Model):
    """Employer company profile owned by a single recruiter user."""

    class Size(models.TextChoices):
        MICRO = '1-10', '1-10 employees'
        SMALL = '11-50', '11-50 employees'
        MEDIUM = '51-200', '51-200 employees'
        LARGE = '201-1000', '201-1000 employees'
        ENTERPRISE = '1000+', '1000+ employees'

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='company',
    )
    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    description = models.TextField()
    industry = models.CharField(max_length=100)
    size = models.CharField(max_length=20, choices=Size.choices, default=Size.SMALL)
    location = models.CharField(max_length=120)
    website = models.URLField(blank=True)
    logo_url = models.URLField(blank=True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('name',)
        verbose_name_plural = 'Companies'

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('core:company_detail', kwargs={'slug': self.slug})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name, Company)
        super().save(*args, **kwargs)


class JobPost(models.Model):
    """Job listing published by a company with salary, mode, and deadline rules."""

    class JobType(models.TextChoices):
        FULL_TIME = 'FULL_TIME', 'Full-time'
        PART_TIME = 'PART_TIME', 'Part-time'
        CONTRACT = 'CONTRACT', 'Contract'
        INTERNSHIP = 'INTERNSHIP', 'Internship'

    class WorkMode(models.TextChoices):
        ONSITE = 'ONSITE', 'On-site'
        REMOTE = 'REMOTE', 'Remote'
        HYBRID = 'HYBRID', 'Hybrid'

    class ExperienceLevel(models.TextChoices):
        ENTRY = 'ENTRY', 'Entry'
        MID = 'MID', 'Mid'
        SENIOR = 'SENIOR', 'Senior'

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        OPEN = 'OPEN', 'Open'
        CLOSED = 'CLOSED', 'Closed'

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='jobs')
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    description = models.TextField()
    requirements = models.TextField()
    location = models.CharField(max_length=120)
    job_type = models.CharField(
        max_length=20,
        choices=JobType.choices,
        default=JobType.FULL_TIME,
    )
    work_mode = models.CharField(
        max_length=20,
        choices=WorkMode.choices,
        default=WorkMode.ONSITE,
    )
    experience_level = models.CharField(
        max_length=20,
        choices=ExperienceLevel.choices,
        default=ExperienceLevel.MID,
    )
    salary_min = models.PositiveIntegerField(null=True, blank=True)
    salary_max = models.PositiveIntegerField(null=True, blank=True)
    salary_currency = models.CharField(max_length=10, default='PKR')
    skills_required = models.TextField(blank=True, help_text='Comma-separated skills')
    deadline = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = (
            models.Index(fields=('status', 'created_at')),
            models.Index(fields=('deadline',)),
        )

    def __str__(self):
        return f'{self.title} - {self.company.name}'

    def get_absolute_url(self):
        return reverse('core:job_detail', kwargs={'slug': self.slug})

    @property
    def is_open(self):
        return self.status == self.Status.OPEN and self.deadline >= timezone.localdate()

    @property
    def skills_list(self):
        return [s.strip() for s in self.skills_required.split(',') if s.strip()]

    @property
    def salary_display(self):
        if self.salary_min is not None and self.salary_max is not None:
            return f'{self.salary_currency} {self.salary_min:,} - {self.salary_max:,}'
        if self.salary_min is not None:
            return f'{self.salary_currency} {self.salary_min:,}+'
        if self.salary_max is not None:
            return f'Up to {self.salary_currency} {self.salary_max:,}'
        return 'Not disclosed'

    def clean(self):
        errors = {}
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            errors['salary_max'] = (
                'Maximum salary must be greater than or equal to minimum salary.'
            )

        if self.deadline is not None:
            is_opening = self.status == self.Status.OPEN
            if self.pk is not None and is_opening:
                old_status = (
                    JobPost.objects.filter(pk=self.pk).values_list('status', flat=True).first()
                )
                transitioning_to_open = old_status != self.Status.OPEN
            else:
                transitioning_to_open = is_opening

            if (self.pk is None or transitioning_to_open) and self.deadline < timezone.localdate():
                errors['deadline'] = 'Deadline cannot be in the past.'

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = generate_unique_slug(self, self.title, JobPost)
        if self.status == self.Status.OPEN and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


class CandidateProfile(models.Model):
    """Profile for a candidate user with skills, links, and active resume."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='candidate_profile',
    )
    headline = models.CharField(max_length=160, blank=True)
    summary = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    skills = models.TextField(blank=True, help_text='Comma-separated skills')
    experience_years = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(50)],
    )
    education = models.CharField(max_length=200, blank=True)
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    current_resume = models.ForeignKey(
        'Resume',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('user__username',)

    def __str__(self):
        return f'{self.user.display_name} Profile'

    @property
    def skills_list(self):
        return [s.strip() for s in self.skills.split(',') if s.strip()]

    @property
    def completeness(self):
        checks = (
            bool(self.headline.strip()),
            bool(self.summary.strip()),
            bool(self.location.strip()),
            bool(self.phone.strip()),
            bool(self.skills.strip()),
            bool(self.education.strip()),
            bool(self.linkedin_url.strip()),
            bool(self.github_url.strip()),
            self.current_resume_id is not None,
        )
        return round((sum(checks) / len(checks)) * 100)


class Resume(models.Model):
    """PDF resume stored as binary bytes in the database for ephemeral-disk hosts."""

    profile = models.ForeignKey(
        CandidateProfile,
        on_delete=models.CASCADE,
        related_name='resumes',
    )
    filename = models.CharField(max_length=255)
    data = models.BinaryField()
    size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-uploaded_at',)

    def __str__(self):
        return f'{self.filename} ({self.profile.user.username})'

    @property
    def size_kb(self):
        return round(self.size / 1024, 1)

    def clean(self):
        if not self.filename.lower().endswith('.pdf'):
            raise ValidationError('Resume filename must end with .pdf.')
        raw = bytes(self.data or b'')
        if not raw:
            raise ValidationError('Resume file cannot be empty.')
        if len(raw) > settings.RESUME_MAX_BYTES:
            raise ValidationError('Resume file cannot exceed 2 MB.')
        if not raw.startswith(b'%PDF-'):
            raise ValidationError('File content is not a valid PDF document.')


class Application(models.Model):
    """Job application submitted by a candidate with a resume and ATS pipeline status."""

    class Status(models.TextChoices):
        APPLIED = 'APPLIED', 'Applied'
        SHORTLISTED = 'SHORTLISTED', 'Shortlisted'
        INTERVIEW = 'INTERVIEW', 'Interview'
        HIRED = 'HIRED', 'Hired'
        REJECTED = 'REJECTED', 'Rejected'

    job = models.ForeignKey(JobPost, on_delete=models.PROTECT, related_name='applications')
    candidate = models.ForeignKey(
        CandidateProfile,
        on_delete=models.CASCADE,
        related_name='applications',
    )
    resume = models.ForeignKey(Resume, on_delete=models.PROTECT, related_name='applications')
    cover_letter = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPLIED)
    recruiter_notes = models.TextField(blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-applied_at',)
        constraints = (
            models.UniqueConstraint(
                fields=('job', 'candidate'),
                name='unique_application_per_job_candidate',
            ),
        )
        indexes = (models.Index(fields=('job', 'status')),)

    def __str__(self):
        return f'{self.candidate.user.display_name} -> {self.job.title}'

    def get_absolute_url(self):
        return reverse('core:candidate_application_detail', kwargs={'pk': self.pk})


class ApplicationStatusHistory(models.Model):
    """Append-only audit log of application status transitions."""

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name='history',
    )
    from_status = models.CharField(
        max_length=20,
        choices=Application.Status.choices,
        blank=True,
    )
    to_status = models.CharField(max_length=20, choices=Application.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='status_changes',
    )
    note = models.TextField(blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('changed_at', 'id')
        verbose_name_plural = 'Application status histories'

    def __str__(self):
        origin = self.from_status or 'NEW'
        return f'Application #{self.application_id}: {origin} -> {self.to_status}'


class InterviewSlot(models.Model):
    """Scheduled interview slot linked to an application, with overlap prevention."""

    DURATION_CHOICES = (
        (15, '15 minutes'),
        (30, '30 minutes'),
        (45, '45 minutes'),
        (60, '60 minutes'),
        (90, '90 minutes'),
        (120, '120 minutes'),
    )

    class Mode(models.TextChoices):
        ONLINE = 'ONLINE', 'Online'
        ONSITE = 'ONSITE', 'On-site'
        PHONE = 'PHONE', 'Phone'

    class Status(models.TextChoices):
        SCHEDULED = 'SCHEDULED', 'Scheduled'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name='interviews',
    )
    scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='scheduled_interviews',
    )
    starts_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(choices=DURATION_CHOICES, default=30)
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.ONLINE)
    meeting_link = models.URLField(blank=True)
    location = models.CharField(max_length=200, blank=True)
    instructions = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    candidate_confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('starts_at',)

    def __str__(self):
        return f'Interview #{self.pk} for {self.application}'

    @property
    def ends_at(self):
        return self.starts_at + timedelta(minutes=self.duration_minutes)

    def clean(self):
        errors = {}
        if self.starts_at and self.pk is None and self.starts_at <= timezone.now():
            errors['starts_at'] = 'Interview start time must be in the future.'

        if self.mode == self.Mode.ONLINE and not self.meeting_link.strip():
            errors['meeting_link'] = 'A meeting link is required for online interviews.'

        if self.mode == self.Mode.ONSITE and not self.location.strip():
            errors['location'] = 'A location is required for on-site interviews.'

        if (
            self.status == self.Status.SCHEDULED
            and self.starts_at is not None
            and self.application_id is not None
        ):
            company = self.application.job.company
            new_end = self.ends_at
            window_start = self.starts_at - timedelta(hours=3)
            window_end = new_end + timedelta(hours=3)
            candidates = (
                InterviewSlot.objects.filter(
                    application__job__company=company,
                    status=self.Status.SCHEDULED,
                    starts_at__gte=window_start,
                    starts_at__lte=window_end,
                )
                .exclude(pk=self.pk)
                .only('id', 'starts_at', 'duration_minutes')
            )
            for existing in candidates:
                if self.starts_at < existing.ends_at and existing.starts_at < new_end:
                    errors['starts_at'] = (
                        'This slot overlaps with another scheduled interview for your company.'
                    )
                    break

        if errors:
            raise ValidationError(errors)


class SavedJob(models.Model):
    """Bookmark linking a candidate profile to a saved job post."""

    candidate = models.ForeignKey(
        CandidateProfile,
        on_delete=models.CASCADE,
        related_name='saved_jobs',
    )
    job = models.ForeignKey(JobPost, on_delete=models.CASCADE, related_name='saved_by')
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-saved_at',)
        constraints = (
            models.UniqueConstraint(
                fields=('candidate', 'job'),
                name='unique_saved_job_per_candidate',
            ),
        )

    def __str__(self):
        return f'{self.candidate.user.username} saved {self.job.title}'
