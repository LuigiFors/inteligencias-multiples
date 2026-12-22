from django import forms
from django.contrib import admin

from .models import (
    Activity, ActivityAttempt, ActivityChoice, ActivityQuestion, Assessment, Intelligence,
    IntelligenceScore, Question, UserConsent,
)


class SuperuserOnly(admin.ModelAdmin):
    """Datos personales (resultados, consentimientos, intentos): solo superusuarios."""
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Intelligence)
class IntelligenceAdmin(admin.ModelAdmin):
    list_display = ("name", "order", "active")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "intelligence", "active", "version")
    list_filter = ("intelligence", "active", "version")

    def get_readonly_fields(self, request, obj=None):
        # Una pregunta ya respondida no se reescribe: se desactiva y se crea una nueva.
        if obj and obj.assessmentresponse_set.exists():
            return ("text", "intelligence", "order", "version")
        return ()


class ScoreInline(admin.TabularInline):
    model = IntelligenceScore
    extra = 0
    can_delete = False
    readonly_fields = ("intelligence", "raw_score", "max_score", "answered_count", "total_count", "percentage")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Assessment)
class AssessmentAdmin(SuperuserOnly):
    list_display = ("id", "user", "instrument_version", "created_at")
    inlines = [ScoreInline]


@admin.register(UserConsent)
class UserConsentAdmin(SuperuserOnly):
    list_display = ("user", "privacy_accepted_at", "notice_version", "research_consent")


@admin.register(ActivityAttempt)
class ActivityAttemptAdmin(SuperuserOnly):
    list_display = ("id", "user", "activity", "score", "duration_seconds", "created_at")


# ---- Actividades: cada pregunta debe tener 2+ opciones y exactamente 1 correcta
class ChoiceFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        live = [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]
        if len(live) < 2:
            raise forms.ValidationError("Cada pregunta necesita al menos 2 opciones.")
        if sum(bool(f.cleaned_data.get("is_correct")) for f in live) != 1:
            raise forms.ValidationError("Marca exactamente 1 opción como correcta.")


class ChoiceInline(admin.TabularInline):
    model = ActivityChoice
    formset = ChoiceFormSet
    extra = 4


@admin.register(ActivityQuestion)
class ActivityQuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "activity", "order")
    list_filter = ("activity",)
    inlines = [ChoiceInline]


class ActivityQuestionInline(admin.TabularInline):
    model = ActivityQuestion
    extra = 0
    show_change_link = True


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("title", "intelligence", "kind", "active")
    list_filter = ("intelligence", "active")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ActivityQuestionInline]
