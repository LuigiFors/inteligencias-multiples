from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group, User

from .audit import record_audit, safe_field_list
from .models import (
    Activity, ActivityAttempt, ActivityChoice, ActivityQuestion, Assessment, AuditLog,
    Intelligence, IntelligenceScore, Question, UserConsent,
)


def _extract_changed_fields(message):
    """Extrae nombres de campos modificados del change_message de Django sin incluir valores."""
    fields = []
    if isinstance(message, list):
        for entry in message:
            if isinstance(entry, dict) and "changed" in entry:
                fields.extend(entry["changed"].get("fields", []))
    return fields


class AuditedAdminMixin:
    """Registra altas, modificaciones y bajas administrativas en AuditLog sin guardar secretos."""

    def construct_change_message(self, request, form, formsets, add=False):
        request._audit_changed_fields = list(form.changed_data)
        return super().construct_change_message(request, form, formsets, add=add)

    def log_addition(self, request, obj, message):
        res = super().log_addition(request, obj, message)
        record_audit(AuditLog.Action.CREATE, actor=request.user, target=obj, details="Creación desde admin.", request=request)
        return res

    def log_change(self, request, obj, message):
        res = super().log_change(request, obj, message)
        fields = getattr(request, "_audit_changed_fields", None) or _extract_changed_fields(message)
        role_fields = {"groups", "is_staff", "is_superuser", "user_permissions"}
        is_role_change = isinstance(obj, User) and bool(role_fields.intersection(fields))
        action = AuditLog.Action.ROLE_CHANGE if is_role_change else AuditLog.Action.UPDATE
        details = f"Campos modificados: {safe_field_list(fields)}." if fields else "Modificación desde admin."
        record_audit(action, actor=request.user, target=obj, details=details, request=request)
        return res

    def log_deletion(self, request, obj, object_repr):
        res = super().log_deletion(request, obj, object_repr)
        record_audit(
            AuditLog.Action.DELETE, actor=request.user, target=obj, target_repr=str(object_repr),
            details="Eliminación desde admin.", request=request,
        )
        return res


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
class IntelligenceAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "order", "active")


@admin.register(Question)
class QuestionAdmin(AuditedAdminMixin, admin.ModelAdmin):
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
class ActivityQuestionAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("text", "activity", "order")
    list_filter = ("activity",)
    inlines = [ChoiceInline]


class ActivityQuestionInline(admin.TabularInline):
    model = ActivityQuestion
    extra = 0
    show_change_link = True


@admin.register(Activity)
class ActivityAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("title", "intelligence", "kind", "active")
    list_filter = ("intelligence", "active")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [ActivityQuestionInline]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Bitácora de auditoría: solo lectura para Administrador del sistema y superusuarios."""
    list_display = ("created_at", "actor_username", "action", "target_model", "target_id", "target_repr", "ip_address")
    list_filter = ("action", "target_model")
    search_fields = ("actor_username", "target_repr", "details")
    readonly_fields = (
        "created_at", "actor", "actor_username", "action", "target_model",
        "target_id", "target_repr", "details", "ip_address",
    )

    def has_module_permission(self, request):
        return request.user.is_superuser or request.user.has_perm("diagnostico.view_auditlog")

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.has_perm("diagnostico.view_auditlog")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ---- Usuarios y grupos con auditoría y prevención de escalación de privilegios
class AuditedUserAdmin(AuditedAdminMixin, DjangoUserAdmin):
    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            for field in ("is_superuser", "user_permissions"):
                if field not in readonly:
                    readonly.append(field)
        return readonly

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return super().has_delete_permission(request, obj)


class AuditedGroupAdmin(AuditedAdminMixin, DjangoGroupAdmin):
    pass


admin.site.unregister(User)
admin.site.register(User, AuditedUserAdmin)
admin.site.unregister(Group)
admin.site.register(Group, AuditedGroupAdmin)
