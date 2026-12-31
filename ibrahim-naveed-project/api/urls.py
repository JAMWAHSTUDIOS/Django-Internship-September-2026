from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework.permissions import AllowAny
from rest_framework.routers import DefaultRouter

from api import views

app_name = 'api'

router = DefaultRouter()
router.register('companies', views.CompanyViewSet, basename='company')
router.register('jobs', views.JobViewSet, basename='job')
router.register('applications', views.ApplicationViewSet, basename='application')
router.register('interviews', views.InterviewSlotViewSet, basename='interview')
router.register('saved-jobs', views.SavedJobViewSet, basename='saved-job')
router.register('resumes', views.ResumeViewSet, basename='resume')

urlpatterns = [
    path(
        'schema/',
        SpectacularAPIView.as_view(permission_classes=[AllowAny]),
        name='schema',
    ),
    path(
        'docs/',
        SpectacularSwaggerView.as_view(url_name='api:schema', permission_classes=[AllowAny]),
        name='swagger-ui',
    ),
    path(
        'redoc/',
        SpectacularRedocView.as_view(url_name='api:schema', permission_classes=[AllowAny]),
        name='redoc',
    ),
    path('auth/register/', views.RegisterAPIView.as_view(), name='register'),
    path('auth/token/', views.HireTrackTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', views.HireTrackTokenRefreshView.as_view(), name='token_refresh'),
    path('auth/token/verify/', views.HireTrackTokenVerifyView.as_view(), name='token_verify'),
    path('auth/me/', views.MeAPIView.as_view(), name='auth_me'),
    path('profile/', views.CandidateProfileAPIView.as_view(), name='candidate_profile'),
    path(
        'dashboard/stats/',
        views.RecruiterDashboardStatsAPIView.as_view(),
        name='recruiter_stats',
    ),
    path('', include(router.urls)),
]
