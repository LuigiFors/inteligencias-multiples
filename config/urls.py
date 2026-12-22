from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

from diagnostico.views import api_progress, progress, register

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="diagnostico:intro", permanent=False)),
    path("admin/", admin.site.urls),
    path("cuenta/entrar/", auth_views.LoginView.as_view(), name="login"),
    path("cuenta/salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("cuenta/registro/", register, name="register"),
    path("diagnostico/", include("diagnostico.urls")),
    path("actividades/", include("diagnostico.urls_actividades")),
    path("progreso/", progress, name="progress"),
    path("api/v1/progreso/", api_progress, name="api_progress"),
]
