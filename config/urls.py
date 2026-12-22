from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

from diagnostico.views import (
    AuditedPasswordResetView, RateLimitedLoginView, api_progress, progress, register,
)

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="diagnostico:intro", permanent=False)),
    path("admin/", admin.site.urls),
    path("cuenta/entrar/", RateLimitedLoginView.as_view(), name="login"),
    path("cuenta/salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("cuenta/registro/", register, name="register"),
    path("cuenta/recuperar/", AuditedPasswordResetView.as_view(), name="password_reset"),
    path("cuenta/recuperar/enviado/", auth_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path(
        "cuenta/recuperar/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path("cuenta/recuperar/listo/", auth_views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("diagnostico/", include("diagnostico.urls")),
    path("actividades/", include("diagnostico.urls_actividades")),
    path("progreso/", progress, name="progress"),
    path("api/v1/progreso/", api_progress, name="api_progress"),
]
