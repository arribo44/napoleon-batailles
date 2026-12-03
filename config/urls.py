from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("batailles.urls")),
]
# En développement, Django sert les portraits locaux ; en production, le proxy sert media/ (voir DEPLOY.md)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
