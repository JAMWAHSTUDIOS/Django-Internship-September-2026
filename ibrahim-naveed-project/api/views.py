from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError, Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

from api.filters import ApplicationFilter, JobFilter
from api.permissions import (
    IsApplicationParticipant,
    IsCandidate,
    IsCompanyOwner,
    IsRecruiter,
)
from api.serializers import (
    ApplicationCreateSerializer,
    ApplicationNotesSerializer,
    ApplicationStatusChangeSerializer,
    ApplicationStatusHistorySerializer,
    CandidateApplicationReadSerializer,
    CandidateProfileSerializer,
    CompanySerializer,
    InterviewSlotReadSerializer,
    InterviewSlotWriteSerializer,
    JobReadSerializer,
    JobSetStatusSerializer,
    JobWriteSerializer,
    RecruiterApplicationReadSerializer,
    RegisterSerializer,
    ResumeReadSerializer,
    ResumeUploadSerializer,
    SavedJobReadSerializer,
    SavedJobWriteSerializer,
    UserMeSerializer,
)
from core.models import (
    Application,
    CandidateProfile,
    Company,
    InterviewSlot,
    JobPost,
    Resume,
    SavedJob,
)
from core.services import change_application_status, get_recruiter_stats


def _get_candidate_profile(user):
    profile, _ = CandidateProfile.objects.get_or_create(user=user)
    return profile


def _get_recruiter_company(user):
    company = Company.objects.filter(owner=user).first()
    if company is None:
        raise DRFValidationError({'detail': 'Create a company profile before using this endpoint.'})
    return company


class RegisterAPIView(APIView):
    """Register a new Candidate or Recruiter user."""

    permission_classes = (AllowAny,)
    throttle_scope = 'auth'

    @extend_schema(
        request=RegisterSerializer,
        responses={201: UserMeSerializer},
        summary='Register user account',
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserMeSerializer(user).data, status=status.HTTP_201_CREATED)


class HireTrackTokenObtainPairView(TokenObtainPairView):
    """Obtain JWT access and refresh token pair."""

    permission_classes = (AllowAny,)
    throttle_scope = 'auth'


class HireTrackTokenRefreshView(TokenRefreshView):
    """Refresh JWT access token."""

    permission_classes = (AllowAny,)


class HireTrackTokenVerifyView(TokenVerifyView):
    """Verify JWT token validity."""

    permission_classes = (AllowAny,)


class MeAPIView(APIView):
    """Retrieve or update the authenticated user's account fields."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: UserMeSerializer}, summary='Get current user')
    def get(self, request):
        return Response(UserMeSerializer(request.user).data)

    @extend_schema(request=UserMeSerializer, responses={200: UserMeSerializer}, summary='Update me')
    def patch(self, request):
        serializer = UserMeSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class CompanyViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """API endpoints for browsing companies and managing the recruiter's company."""

    serializer_class = CompanySerializer
    queryset = Company.objects.select_related('owner').all()
    search_fields = ('name', 'industry', 'location')
    ordering_fields = ('name', 'created_at')

    def get_permissions(self):
        if self.action == 'create':
            return (IsAuthenticated(), IsRecruiter())
        if self.action in ('update', 'partial_update'):
            return (IsAuthenticated(), IsRecruiter(), IsCompanyOwner())
        return (IsAuthenticated(),)

    def perform_create(self, serializer):
        if Company.objects.filter(owner=self.request.user).exists():
            raise DRFValidationError({'detail': 'You already have a company profile.'})
        serializer.save(owner=self.request.user)


class JobViewSet(viewsets.ModelViewSet):
    """API endpoints for searching open jobs and managing a company's job listings."""

    filterset_class = JobFilter
    search_fields = ('title', 'skills_required', 'company__name')
    ordering_fields = ('created_at', 'deadline', 'salary_min')

    def get_queryset(self):
        user = self.request.user
        today = timezone.localdate()
        base = JobPost.objects.select_related('company')
        if self.action in ('update', 'partial_update', 'destroy', 'set_status'):
            if user.is_authenticated and user.is_recruiter:
                return base.filter(company__owner=user)
            return base.none()

        open_q = Q(status=JobPost.Status.OPEN, deadline__gte=today)
        if user.is_authenticated and user.is_recruiter:
            return base.filter(open_q | Q(company__owner=user)).distinct()
        return base.filter(open_q)

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return JobWriteSerializer
        if self.action == 'set_status':
            return JobSetStatusSerializer
        return JobReadSerializer

    def get_permissions(self):
        if self.action in ('create', 'update', 'partial_update', 'destroy', 'set_status'):
            return (IsAuthenticated(), IsRecruiter(), IsCompanyOwner())
        return (IsAuthenticated(),)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.user.is_authenticated and self.request.user.is_recruiter:
            context['company'] = Company.objects.filter(owner=self.request.user).first()
        return context

    def create(self, request, *args, **kwargs):
        company = _get_recruiter_company(request.user)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = serializer.save(company=company)
        return Response(JobReadSerializer(job).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        job = serializer.save()
        return Response(JobReadSerializer(job).data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.applications.exists():
            return Response(
                {'detail': 'Cannot delete a job that has applications. Close this job instead.'},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            instance.delete()
        except ProtectedError:
            return Response(
                {'detail': 'Cannot delete a job that has applications. Close this job instead.'},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        request=JobSetStatusSerializer,
        responses={200: JobReadSerializer},
        examples=[
            OpenApiExample('Publish job', value={'action': 'publish'}),
            OpenApiExample('Close job', value={'action': 'close'}),
        ],
        summary='Publish, close, or reopen a job',
    )
    @action(detail=True, methods=['post'], url_path='set-status')
    def set_status(self, request, pk=None):
        job = self.get_object()
        serializer = JobSetStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        act = serializer.validated_data['action']
        if act in ('publish', 'reopen'):
            if job.deadline < timezone.localdate():
                return Response(
                    {'detail': 'Deadline cannot be in the past when opening a job.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            job.status = JobPost.Status.OPEN
        elif act == 'close':
            job.status = JobPost.Status.CLOSED
        job.save()
        return Response(JobReadSerializer(job).data)


class ApplicationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """API endpoints for submitting, reviewing, and advancing job applications."""

    filterset_class = ApplicationFilter
    search_fields = (
        'candidate__user__username',
        'candidate__user__first_name',
        'candidate__user__last_name',
        'job__title',
    )
    ordering_fields = ('applied_at', 'updated_at')

    def get_queryset(self):
        base = (
            Application.objects.select_related(
                'job',
                'job__company',
                'candidate__user',
                'resume',
            )
            .defer('resume__data')
        )
        if getattr(self, 'swagger_fake_view', False) or not self.request.user.is_authenticated:
            return base.none()
        user = self.request.user
        if user.is_recruiter:
            return base.filter(job__company__owner=user)
        if user.is_candidate:
            return base.filter(candidate__user=user)
        return base.none()

    def get_permissions(self):
        if self.action in ('create', 'destroy'):
            return (IsAuthenticated(), IsCandidate())
        if self.action in ('change_status', 'notes'):
            return (IsAuthenticated(), IsRecruiter())
        if self.action == 'history':
            return (IsAuthenticated(), IsApplicationParticipant())
        return (IsAuthenticated(),)

    def get_serializer_class(self):
        if self.action == 'create':
            return ApplicationCreateSerializer
        if self.action == 'change_status':
            return ApplicationStatusChangeSerializer
        if self.action == 'notes':
            return ApplicationNotesSerializer
        if self.action == 'history':
            return ApplicationStatusHistorySerializer
        if self.request.user.is_authenticated and self.request.user.is_recruiter:
            return RecruiterApplicationReadSerializer
        return CandidateApplicationReadSerializer

    def create(self, request, *args, **kwargs):
        profile = _get_candidate_profile(request.user)
        serializer = ApplicationCreateSerializer(
            data=request.data,
            context={'profile': profile, 'request': request},
        )
        serializer.is_valid(raise_exception=True)
        application = serializer.save()
        return Response(
            CandidateApplicationReadSerializer(application).data,
            status=status.HTTP_201_CREATED,
        )

    def destroy(self, request, *args, **kwargs):
        application = self.get_object()
        if application.status != Application.Status.APPLIED:
            return Response(
                {'detail': 'Only applications in APPLIED status can be withdrawn.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        application.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        request=ApplicationStatusChangeSerializer,
        responses={200: RecruiterApplicationReadSerializer},
        examples=[
            OpenApiExample(
                'Shortlist applicant',
                value={'status': 'SHORTLISTED', 'note': 'Strong Python and Django background.'},
            ),
        ],
        summary='Transition application pipeline status (Recruiter only)',
    )
    @action(detail=True, methods=['post'], url_path='change-status')
    def change_status(self, request, pk=None):
        application = self.get_object()
        serializer = ApplicationStatusChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            change_application_status(
                application,
                serializer.validated_data['status'],
                request.user,
                note=serializer.validated_data.get('note', ''),
            )
        except DjangoValidationError as exc:
            return Response({'detail': exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(RecruiterApplicationReadSerializer(application).data)

    @extend_schema(
        request=ApplicationNotesSerializer,
        responses={200: RecruiterApplicationReadSerializer},
        summary='Update private recruiter notes (Recruiter only)',
    )
    @action(detail=True, methods=['patch'], url_path='notes')
    def notes(self, request, pk=None):
        application = self.get_object()
        serializer = ApplicationNotesSerializer(application, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(RecruiterApplicationReadSerializer(application).data)

    @extend_schema(
        responses={200: ApplicationStatusHistorySerializer(many=True)},
        summary='Get application status history',
    )
    @action(detail=True, methods=['get'], url_path='history')
    def history(self, request, pk=None):
        application = self.get_object()
        entries = application.history.select_related('changed_by')
        return Response(ApplicationStatusHistorySerializer(entries, many=True).data)


class InterviewSlotViewSet(viewsets.ModelViewSet):
    """API endpoints for scheduling, updating, cancelling, and confirming interviews."""

    ordering_fields = ('starts_at', 'created_at')

    def get_queryset(self):
        base = InterviewSlot.objects.select_related(
            'application',
            'application__job',
            'application__candidate__user',
        )
        if getattr(self, 'swagger_fake_view', False) or not self.request.user.is_authenticated:
            return base.none()
        user = self.request.user
        if user.is_recruiter:
            return base.filter(application__job__company__owner=user)
        if user.is_candidate:
            return base.filter(application__candidate__user=user)
        return base.none()

    def get_permissions(self):
        if self.action in ('create', 'update', 'partial_update', 'destroy'):
            return (IsAuthenticated(), IsRecruiter())
        if self.action == 'confirm':
            return (IsAuthenticated(), IsCandidate())
        return (IsAuthenticated(),)

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return InterviewSlotWriteSerializer
        return InterviewSlotReadSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.user.is_authenticated and self.request.user.is_recruiter:
            context['company'] = Company.objects.filter(owner=self.request.user).first()
        return context

    def create(self, request, *args, **kwargs):
        _get_recruiter_company(request.user)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        slot = serializer.save()
        return Response(InterviewSlotReadSerializer(slot).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        slot = serializer.save()
        return Response(InterviewSlotReadSerializer(slot).data)

    def destroy(self, request, *args, **kwargs):
        slot = self.get_object()
        slot.status = InterviewSlot.Status.CANCELLED
        slot.save(update_fields=['status'])
        return Response(InterviewSlotReadSerializer(slot).data, status=status.HTTP_200_OK)

    @extend_schema(
        request=None,
        responses={200: InterviewSlotReadSerializer},
        summary='Confirm attendance for an interview (Candidate only)',
    )
    @action(detail=True, methods=['post'], url_path='confirm')
    def confirm(self, request, pk=None):
        slot = self.get_object()
        if slot.status != InterviewSlot.Status.SCHEDULED:
            return Response(
                {'detail': 'Only scheduled interviews can be confirmed.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        slot.candidate_confirmed = True
        slot.save(update_fields=['candidate_confirmed'])
        return Response(InterviewSlotReadSerializer(slot).data)


class SavedJobViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """API endpoints for candidate saved jobs."""

    permission_classes = (IsAuthenticated, IsCandidate)

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False) or not self.request.user.is_authenticated:
            return SavedJob.objects.none()
        return SavedJob.objects.filter(candidate__user=self.request.user).select_related(
            'job',
            'job__company',
        )

    def get_serializer_class(self):
        if self.action == 'create':
            return SavedJobWriteSerializer
        return SavedJobReadSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.user.is_authenticated and self.request.user.is_candidate:
            context['profile'] = _get_candidate_profile(self.request.user)
        return context

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        saved = serializer.save()
        return Response(SavedJobReadSerializer(saved).data, status=status.HTTP_201_CREATED)


class ResumeViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """API endpoints for uploading, listing, deleting, and downloading PDF resumes."""

    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False) or not self.request.user.is_authenticated:
            return Resume.objects.none()
        return (
            Resume.objects.filter(profile__user=self.request.user)
            .select_related('profile')
            .defer('data')
        )

    def get_permissions(self):
        if self.action == 'download':
            return (IsAuthenticated(),)
        return (IsAuthenticated(), IsCandidate())

    def get_serializer_class(self):
        if self.action == 'create':
            return ResumeUploadSerializer
        return ResumeReadSerializer

    @extend_schema(
        request={'multipart/form-data': ResumeUploadSerializer},
        responses={201: ResumeReadSerializer},
        summary='Upload a PDF resume (max 2 MB)',
    )
    def create(self, request, *args, **kwargs):
        profile = _get_candidate_profile(request.user)
        serializer = ResumeUploadSerializer(data=request.data, context={'profile': profile})
        serializer.is_valid(raise_exception=True)
        resume = serializer.save()
        return Response(ResumeReadSerializer(resume).data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        resume = self.get_object()
        try:
            resume.delete()
        except ProtectedError:
            return Response(
                {'detail': 'Cannot delete a resume attached to an existing application.'},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        responses={(200, 'application/pdf'): OpenApiTypes.BINARY},
        summary='Download PDF resume bytes (owner, hiring recruiter, or admin)',
    )
    @action(detail=True, methods=['get'], url_path='download')
    def download(self, request, pk=None):
        resume = Resume.objects.select_related('profile__user').filter(pk=pk).first()
        if resume is None:
            raise Http404('Resume not found.')

        user = request.user
        allowed = (
            user.is_platform_admin
            or resume.profile.user_id == user.pk
            or (
                user.is_recruiter
                and Application.objects.filter(
                    resume=resume,
                    job__company__owner=user,
                ).exists()
            )
        )
        if not allowed:
            raise Http404('Resume not found.')

        response = HttpResponse(bytes(resume.data), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{resume.filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class CandidateProfileAPIView(APIView):
    """Retrieve or update the authenticated candidate's career profile."""

    permission_classes = (IsAuthenticated, IsCandidate)

    @extend_schema(responses={200: CandidateProfileSerializer}, summary='Get candidate profile')
    def get(self, request):
        profile = _get_candidate_profile(request.user)
        return Response(CandidateProfileSerializer(profile).data)

    @extend_schema(
        request=CandidateProfileSerializer,
        responses={200: CandidateProfileSerializer},
        summary='Replace candidate profile',
    )
    def put(self, request):
        profile = _get_candidate_profile(request.user)
        serializer = CandidateProfileSerializer(profile, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(
        request=CandidateProfileSerializer,
        responses={200: CandidateProfileSerializer},
        summary='Update candidate profile',
    )
    def patch(self, request):
        profile = _get_candidate_profile(request.user)
        serializer = CandidateProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class RecruiterDashboardStatsAPIView(APIView):
    """Return recruiter company job, pipeline, interview, and 30-day trend metrics."""

    permission_classes = (IsAuthenticated, IsRecruiter)

    @extend_schema(
        responses={
            200: inline_serializer(
                name='RecruiterStatsResponse',
                fields={
                    'total_jobs': serializers.IntegerField(),
                    'open_jobs': serializers.IntegerField(),
                    'draft_jobs': serializers.IntegerField(),
                    'closed_jobs': serializers.IntegerField(),
                    'total_applications': serializers.IntegerField(),
                    'upcoming_interviews': serializers.IntegerField(),
                    'applications_by_status': serializers.DictField(
                        child=serializers.IntegerField()
                    ),
                    'jobs_by_status': serializers.DictField(child=serializers.IntegerField()),
                    'applications_last_30_days': serializers.ListField(
                        child=serializers.DictField()
                    ),
                    'top_jobs': serializers.ListField(child=serializers.DictField()),
                },
            )
        },
        summary='Get recruiter dashboard statistics',
    )
    def get(self, request):
        company = _get_recruiter_company(request.user)
        return Response(get_recruiter_stats(company))
