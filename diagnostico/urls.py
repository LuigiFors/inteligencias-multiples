from django.urls import path

from . import views

app_name = "diagnostico"

urlpatterns = [
    path("", views.intro, name="intro"),
    path("iniciar/", views.start, name="start"),
    path("resultado/", views.result, name="latest_result"),
    path("resultado/<int:pk>/", views.result, name="result"),
    path("historial/", views.history, name="history"),
    path("privacidad/", views.privacy, name="privacy"),
]
