"""Verifica la integridad del cuestionario: 10 preguntas activas por inteligencia."""
from django.core.management.base import BaseCommand, CommandError

from diagnostico import services


class Command(BaseCommand):
    help = "Verifica que cada inteligencia tenga exactamente 10 preguntas activas."

    def handle(self, *args, **options):
        problems = services.instrument_problems()
        if problems:
            raise CommandError("Cuestionario inválido:\n- " + "\n- ".join(problems))
        self.stdout.write(self.style.SUCCESS("Cuestionario íntegro: 10 preguntas activas por inteligencia."))
