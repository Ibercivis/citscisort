"""
URL configuration for CitSciSort project.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.authentication.admin_sign_in_link import admin_sign_in
from apps.authentication.ibercivis_account import IbercivisAccountLogoutView, admin_logout
from apps.classifications.well_known import stats_json

urlpatterns = [
    # Ahead of the admin, whose catch-all would answer it otherwise.
    path('admin/sign-in/<str:uidb64>/<str:token>/', admin_sign_in, name='admin-sign-in-link'),
    # In place of the admin's own sign-out, which it extends; see the view.
    path('admin/logout/', admin.site.admin_view(admin_logout), name='admin-logout'),
    path('admin/', admin.site.urls),

    # Public, unauthenticated project stats snapshot (cross-project standard v1.0)
    path('.well-known/stats.json', stats_json, name='well-known-stats'),

    # RQ dashboard (admin-only via Django admin auth)
    path('django-rq/', include('django_rq.urls')),
    
    # API Documentation
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    
    # API Authentication endpoints
    # Ahead of dj-rest-auth's own sign-out, which it extends; see the view.
    path('api/auth/logout/', IbercivisAccountLogoutView.as_view()),
    path('api/auth/', include('dj_rest_auth.urls')),
    path('api/auth/', include('apps.authentication.urls')),  # Custom auth endpoints
    path('api/auth/registration/', include('dj_rest_auth.registration.urls')),
    
    # API endpoints
    path('api/', include('apps.abstracts.urls')),
    path('api/', include('apps.classifications.urls')),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
