"""Crea y sincroniza los grupos y permisos del sistema (RF-01). Seguro de repetir."""
from django.core.management.base import BaseCommand

from diagnostico.roles import ensure_roles


class Command(BaseCommand):
    help = "Crea o sincroniza los roles Estudiante, Administrador de contenido y Administrador del sistema."

    def handle(self, *args, **options):
        roles = ensure_roles()
        summary = ", ".join(f"{name} ({g.permissions.count()} permisos)" for name, g in roles.items())
        self.stdout.write(self.style.SUCCESS(f"Roles sincronizados: {summary}."))
