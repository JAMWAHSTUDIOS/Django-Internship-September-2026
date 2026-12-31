from django.urls import path

from accounts import views

app_name = 'accounts'

urlpatterns = [
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.HireTrackLoginView.as_view(), name='login'),
    path('logout/', views.HireTrackLogoutView.as_view(), name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path(
        'password-change/',
        views.HireTrackPasswordChangeView.as_view(),
        name='password_change',
    ),
    path(
        'password-change/done/',
        views.HireTrackPasswordChangeDoneView.as_view(),
        name='password_change_done',
    ),
    path(
        'password-reset/',
        views.HireTrackPasswordResetView.as_view(),
        name='password_reset',
    ),
    path(
        'password-reset/done/',
        views.HireTrackPasswordResetDoneView.as_view(),
        name='password_reset_done',
    ),
    path(
        'password-reset/<uidb64>/<token>/',
        views.HireTrackPasswordResetConfirmView.as_view(),
        name='password_reset_confirm',
    ),
    path(
        'password-reset/complete/',
        views.HireTrackPasswordResetCompleteView.as_view(),
        name='password_reset_complete',
    ),
]
