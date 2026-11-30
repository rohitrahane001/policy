from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include, path

admin.site.site_header = "ClaimGuard Administration"
admin.site.site_title = "ClaimGuard Admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Serve CSS/JS also when running with gunicorn (Render)
urlpatterns += staticfiles_urlpatterns()
