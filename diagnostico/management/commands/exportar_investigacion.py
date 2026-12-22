"""
Exporta respuestas en CSV SOLO de quienes dieron su consentimiento de investigación.
Sin nombre, usuario ni correo: cada persona se reemplaza por un seudónimo irreversible sin la SECRET_KEY.
Las respuestas 'No he tenido oportunidad' salen con la columna 'valor' vacía.
"""
import csv
import hashlib
import hmac

from django.conf import settings
from django.core.management.base import BaseCommand

from diagnostico.audit import record_audit
from diagnostico.models import AssessmentResponse, AuditLog


def pseudonym(user_id):
    return hmac.new(settings.SECRET_KEY.encode(), str(user_id).encode(), hashlib.sha256).hexdigest()[:12]


class Command(BaseCommand):
    help = "Exporta respuestas anonimizadas de participantes con consentimiento de investigación."

    def add_arguments(self, parser):
        parser.add_argument("--salida", help="Archivo CSV de salida (por defecto, pantalla).")

    def handle(self, *args, **options):
        qs = (AssessmentResponse.objects
              .filter(assessment__user__consent__research_consent=True)
              .select_related("assessment", "question__intelligence")
              .order_by("assessment_id", "question__intelligence__order", "question__order"))
        out = open(options["salida"], "w", newline="", encoding="utf-8") if options["salida"] else self.stdout
        exported_rows = 0
        participants = set()
        try:
            w = csv.writer(out)
            w.writerow(["participante", "evaluacion", "version", "fecha", "inteligencia", "pregunta", "valor"])
            for r in qs.iterator():
                a = r.assessment
                pid = pseudonym(a.user_id)
                participants.add(pid)
                exported_rows += 1
                w.writerow([pid, a.pk, a.instrument_version, a.created_at.date().isoformat(),
                            r.question.intelligence.code, r.question.order, "" if r.value is None else r.value])
        finally:
            if options["salida"]:
                out.close()
        record_audit(
            AuditLog.Action.EXPORT,
            actor_username="cli:exportar_investigacion",
            target_model="diagnostico.AssessmentResponse",
            details=f"Filas exportadas: {exported_rows}; participantes anonimizados: {len(participants)}.",
        )
