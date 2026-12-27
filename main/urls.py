"""
URL configuration for main project.

Route ordering matters: the API (backend.urls), admin, media and static routes
keep priority and are matched first; the frontend catch-all comes last so that
deep client-side routes (e.g. /quotes/5/) survive a page refresh instead of
404ing. Everything is served from the same origin on the same local port, so
there are no cross-origin concerns.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve as static_serve

from .api import api_health, api_not_found
from .frontend_views import serve_frontend

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', api_health, name='api_health'),
    path('', include('backend.urls')),  # all /api/... routes
    re_path(r'^api(?:/|$)', api_not_found),
    # User-uploaded media is always served (desktop app needs uploads visible).
    path('media/<path:path>', static_serve,
         {'document_root': settings.MEDIA_ROOT}),
]

# Collected static assets (admin CSS/JS + frontend bundles after collectstatic).
# In DEBUG the staticfiles finders-based dev view serves them without requiring
# a collectstatic run; otherwise they are served from STATIC_ROOT, which the
# frozen build populates at packaging time.
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL)
else:
    urlpatterns += [
        path('static/<path:path>', static_serve,
             {'document_root': settings.STATIC_ROOT}),
    ]

# Built React frontend — real files from the build dir, SPA fallback otherwise.
# Kept last so nothing above is shadowed.
urlpatterns += [
    path('', serve_frontend),
    path('<path:catch>', serve_frontend),
]
