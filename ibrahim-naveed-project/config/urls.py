from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from accounts.views import dashboard_redirect_view

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('dashboard/', dashboard_redirect_view, name='dashboard'),
    path('api/', include('api.urls')),
    path('', include('core.urls')),
]

handler403 = 'core.views.error_403_view'
handler404 = 'core.views.error_404_view'
handler500 = 'core.views.error_500_view'
