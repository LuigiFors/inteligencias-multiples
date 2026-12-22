from django.urls import path

from . import views

app_name = "actividades"

urlpatterns = [
    path("", views.activity_list, name="list"),
    path("<slug:slug>/", views.activity_detail, name="detail"),
    path("<slug:slug>/intento/<int:pk>/", views.attempt_detail, name="attempt"),
]
