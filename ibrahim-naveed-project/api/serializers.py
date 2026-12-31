from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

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
from core.services import apply_to_job, create_resume, schedule_interview


class RegisterSerializer(serializers.ModelSerializer):
    """Serializer for registering a Candidate or Recruiter user via the API."""

    ROLE_CHOICES = (
        (User.Role.CANDIDATE, 'Candidate'),
        (User.Role.RECRUITER, 'Recruiter'),
    )

    role = serializers.ChoiceField(choices=ROLE_CHOICES, default=User.Role.CANDIDATE)
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name', 'phone', 'role', 'password')
        read_only_fields = ('id',)

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError('An account with this email already exists.')
        return email

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop('password')
        with transaction.atomic():
            user = User(**validated_data)
            user.set_password(password)
            user.save()
            if user.is_candidate:
                CandidateProfile.objects.create(user=user, phone=user.phone)
        return user


class UserMeSerializer(serializers.ModelSerializer):
    """Serializer for reading and updating the authenticated user's profile."""

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name', 'phone', 'role')
        read_only_fields = ('id', 'username', 'role')

    def validate_email(self, value):
        email = value.strip().lower()
        user = self.instance
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise serializers.ValidationError('Another account already uses this email.')
        return email


class CompanySerializer(serializers.ModelSerializer):
    """Serializer for viewing, creating, and updating a company profile."""

    owner_username = serializers.CharField(source='owner.username', read_only=True)

    class Meta:
        model = Company
        fields = (
            'id',
            'owner_username',
            'name',
            'slug',
            'description',
            'industry',
            'size',
            'location',
            'website',
            'logo_url',
            'is_verified',
            'created_at',
        )
        read_only_fields = ('id', 'owner_username', 'slug', 'is_verified', 'created_at')


class JobReadSerializer(serializers.ModelSerializer):
    """Read serializer for job listings with company summary and salary display."""

    company_name = serializers.CharField(source='company.name', read_only=True)
    company_slug = serializers.CharField(source='company.slug', read_only=True)
    company_verified = serializers.BooleanField(source='company.is_verified', read_only=True)
    salary_display = serializers.CharField(read_only=True)
    is_open = serializers.BooleanField(read_only=True)
    skills_list = serializers.ListField(child=serializers.CharField(), read_only=True)

    class Meta:
        model = JobPost
        fields = (
            'id',
            'company',
            'company_name',
            'company_slug',
            'company_verified',
            'title',
            'slug',
            'description',
            'requirements',
            'location',
            'job_type',
            'work_mode',
            'experience_level',
            'salary_min',
            'salary_max',
            'salary_currency',
            'salary_display',
            'skills_required',
            'skills_list',
            'deadline',
            'status',
            'is_open',
            'created_at',
            'updated_at',
            'published_at',
        )


class JobWriteSerializer(serializers.ModelSerializer):
    """Write serializer for creating and updating recruiter job posts."""

    class Meta:
        model = JobPost
        fields = (
            'id',
            'title',
            'description',
            'requirements',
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
        )
        read_only_fields = ('id',)

    def validate(self, attrs):
        instance = JobPost(**attrs) if self.instance is None else self.instance
        if self.instance is not None:
            for key, value in attrs.items():
                setattr(instance, key, value)
        else:
            company = self.context.get('company')
            if company is not None:
                instance.company = company
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict or exc.messages) from exc
        return attrs


class JobSetStatusSerializer(serializers.Serializer):
    """Action payload for publishing, closing, or reopening a job."""

    action = serializers.ChoiceField(choices=('publish', 'close', 'reopen'))


class ResumeReadSerializer(serializers.ModelSerializer):
    """Read serializer for resume metadata; binary data is never serialized to JSON."""

    size_kb = serializers.FloatField(read_only=True)
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = Resume
        fields = ('id', 'filename', 'size', 'size_kb', 'uploaded_at', 'is_current')

    @extend_schema_field(bool)
    def get_is_current(self, obj):
        return obj.profile.current_resume_id == obj.pk


class ResumeUploadSerializer(serializers.Serializer):
    """Multipart upload serializer for PDF resumes."""

    file = serializers.FileField()

    def create(self, validated_data):
        profile = self.context['profile']
        try:
            return create_resume(profile, validated_data['file'])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'file': exc.messages}) from exc


class CandidateProfileSerializer(serializers.ModelSerializer):
    """Serializer for reading and updating a candidate's career profile."""

    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email', read_only=True)
    completeness = serializers.IntegerField(read_only=True)

    class Meta:
        model = CandidateProfile
        fields = (
            'id',
            'username',
            'email',
            'headline',
            'summary',
            'location',
            'phone',
            'skills',
            'experience_years',
            'education',
            'linkedin_url',
            'github_url',
            'current_resume',
            'completeness',
            'updated_at',
        )
        read_only_fields = ('id', 'username', 'email', 'completeness', 'updated_at')

    def validate_current_resume(self, value):
        if value is not None and value.profile_id != self.instance.pk:
            raise serializers.ValidationError('Selected resume does not belong to your profile.')
        return value


class CandidateApplicationReadSerializer(serializers.ModelSerializer):
    """Candidate-facing application serializer excluding private recruiter notes."""

    job_title = serializers.CharField(source='job.title', read_only=True)
    company_name = serializers.CharField(source='job.company.name', read_only=True)
    resume_filename = serializers.CharField(source='resume.filename', read_only=True)

    class Meta:
        model = Application
        fields = (
            'id',
            'job',
            'job_title',
            'company_name',
            'resume',
            'resume_filename',
            'cover_letter',
            'status',
            'applied_at',
            'updated_at',
        )


class RecruiterApplicationReadSerializer(serializers.ModelSerializer):
    """Recruiter-facing application serializer including candidate info and private notes."""

    job_title = serializers.CharField(source='job.title', read_only=True)
    company_name = serializers.CharField(source='job.company.name', read_only=True)
    candidate_name = serializers.CharField(source='candidate.user.display_name', read_only=True)
    candidate_email = serializers.EmailField(source='candidate.user.email', read_only=True)
    candidate_headline = serializers.CharField(source='candidate.headline', read_only=True)
    candidate_experience_years = serializers.IntegerField(
        source='candidate.experience_years',
        read_only=True,
    )
    resume_filename = serializers.CharField(source='resume.filename', read_only=True)

    class Meta:
        model = Application
        fields = (
            'id',
            'job',
            'job_title',
            'company_name',
            'candidate',
            'candidate_name',
            'candidate_email',
            'candidate_headline',
            'candidate_experience_years',
            'resume',
            'resume_filename',
            'cover_letter',
            'status',
            'recruiter_notes',
            'applied_at',
            'updated_at',
        )


class ApplicationCreateSerializer(serializers.Serializer):
    """Write serializer for submitting an application through the apply_to_job service."""

    job = serializers.PrimaryKeyRelatedField(queryset=JobPost.objects.all())
    resume = serializers.PrimaryKeyRelatedField(queryset=Resume.objects.defer('data'))
    cover_letter = serializers.CharField(required=False, allow_blank=True, default='')

    def create(self, validated_data):
        profile = self.context['profile']
        try:
            return apply_to_job(
                profile,
                validated_data['job'],
                validated_data['resume'],
                validated_data.get('cover_letter', ''),
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'detail': exc.messages[0]}) from exc


class ApplicationStatusChangeSerializer(serializers.Serializer):
    """Payload for recruiter status transition action."""

    status = serializers.ChoiceField(choices=Application.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, default='')


class ApplicationNotesSerializer(serializers.ModelSerializer):
    """Payload for updating private recruiter notes."""

    class Meta:
        model = Application
        fields = ('recruiter_notes',)


class ApplicationStatusHistorySerializer(serializers.ModelSerializer):
    """Read serializer for append-only application status history entries."""

    changed_by_username = serializers.CharField(
        source='changed_by.username',
        read_only=True,
        default=None,
    )

    class Meta:
        model = ApplicationStatusHistory
        fields = ('id', 'from_status', 'to_status', 'changed_by_username', 'note', 'changed_at')


class InterviewSlotReadSerializer(serializers.ModelSerializer):
    """Read serializer for interview slots."""

    job_title = serializers.CharField(source='application.job.title', read_only=True)
    candidate_name = serializers.CharField(
        source='application.candidate.user.display_name',
        read_only=True,
    )
    ends_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = InterviewSlot
        fields = (
            'id',
            'application',
            'job_title',
            'candidate_name',
            'starts_at',
            'ends_at',
            'duration_minutes',
            'mode',
            'meeting_link',
            'location',
            'instructions',
            'status',
            'candidate_confirmed',
            'created_at',
        )


class InterviewSlotWriteSerializer(serializers.ModelSerializer):
    """Write serializer for scheduling and updating interviews with overlap checks."""

    class Meta:
        model = InterviewSlot
        fields = (
            'id',
            'application',
            'starts_at',
            'duration_minutes',
            'mode',
            'meeting_link',
            'location',
            'instructions',
        )
        read_only_fields = ('id',)

    def validate_application(self, value):
        company = self.context['company']
        if value.job.company_id != company.pk:
            raise serializers.ValidationError('Application does not belong to your company.')
        return value

    def create(self, validated_data):
        user = self.context['request'].user
        application = validated_data.pop('application')
        try:
            return schedule_interview(application, user, validated_data)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict or exc.messages) from exc

    def update(self, instance, validated_data):
        validated_data.pop('application', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict or exc.messages) from exc
        instance.save()
        return instance


class SavedJobReadSerializer(serializers.ModelSerializer):
    """Read serializer for saved jobs."""

    job_title = serializers.CharField(source='job.title', read_only=True)
    job_slug = serializers.CharField(source='job.slug', read_only=True)
    company_name = serializers.CharField(source='job.company.name', read_only=True)

    class Meta:
        model = SavedJob
        fields = ('id', 'job', 'job_title', 'job_slug', 'company_name', 'saved_at')


class SavedJobWriteSerializer(serializers.ModelSerializer):
    """Write serializer for bookmarking an open job."""

    class Meta:
        model = SavedJob
        fields = ('id', 'job')
        read_only_fields = ('id',)

    def validate_job(self, value):
        if not value.is_open:
            raise serializers.ValidationError('Only open jobs can be saved.')
        profile = self.context['profile']
        if SavedJob.objects.filter(candidate=profile, job=value).exists():
            raise serializers.ValidationError('This job is already in your saved list.')
        return value

    def create(self, validated_data):
        return SavedJob.objects.create(
            candidate=self.context['profile'],
            job=validated_data['job'],
        )
