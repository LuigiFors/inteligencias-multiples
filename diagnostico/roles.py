"""Definición e inicialización idempotente de roles y permisos (RF-01)."""
from django.contrib.auth.models import Group, Permission

ROLE_STUDENT = "Estudiante"
ROLE_CONTENT_ADMIN = "Administrador de contenido"
ROLE_SYSTEM_ADMIN = "Administrador del sistema"

CONTENT_ADMIN_PERMISSIONS = [
    ("diagnostico", "view_intelligence"),
    ("diagnostico", "add_intelligence"),
    ("diagnostico", "change_intelligence"),
    ("diagnostico", "delete_intelligence"),
    ("diagnostico", "view_question"),
    ("diagnostico", "add_question"),
    ("diagnostico", "change_question"),
    ("diagnostico", "delete_question"),
    ("diagnostico", "view_activity"),
    ("diagnostico", "add_activity"),
    ("diagnostico", "change_activity"),
    ("diagnostico", "delete_activity"),
    ("diagnostico", "view_activityquestion"),
    ("diagnostico", "add_activityquestion"),
    ("diagnostico", "change_activityquestion"),
    ("diagnostico", "delete_activityquestion"),
    ("diagnostico", "view_activitychoice"),
    ("diagnostico", "add_activitychoice"),
    ("diagnostico", "change_activitychoice"),
    ("diagnostico", "delete_activitychoice"),
]

SYSTEM_ADMIN_PERMISSIONS = [
    ("auth", "view_user"),
    ("auth", "add_user"),
    ("auth", "change_user"),
    ("auth", "view_group"),
    ("auth", "add_group"),
    ("auth", "change_group"),
    ("auth", "view_permission"),
    ("diagnostico", "view_auditlog"),
]


def _resolve_permissions(spec):
    perms = []
    for app_label, codename in spec:
        perm = Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()
        if perm is not None:
            perms.append(perm)
    return perms


def ensure_roles():
    """Crea o sincroniza los 3 roles del sistema y sus permisos exactos. Seguro de repetir."""
    student, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
    student.permissions.clear()

    content_admin, _ = Group.objects.get_or_create(name=ROLE_CONTENT_ADMIN)
    content_admin.permissions.set(_resolve_permissions(CONTENT_ADMIN_PERMISSIONS))

    system_admin, _ = Group.objects.get_or_create(name=ROLE_SYSTEM_ADMIN)
    system_admin.permissions.set(_resolve_permissions(SYSTEM_ADMIN_PERMISSIONS))

    return {
        ROLE_STUDENT: student,
        ROLE_CONTENT_ADMIN: content_admin,
        ROLE_SYSTEM_ADMIN: system_admin,
    }
