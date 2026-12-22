from django.conf import settings
from django.db import models

# Escala de respuesta: 1 = Nada de acuerdo ... 5 = Totalmente de acuerdo.
# Además existe la respuesta NO APLICABLE ("No he tenido oportunidad"), guardada como NULL:
# no se cuenta como cero, se excluye del cálculo.
SCALE_MIN, SCALE_MAX = 1, 5
SCALE_LABELS = {
    1: "Nada de acuerdo",
    2: "Poco de acuerdo",
    3: "Neutral",
    4: "De acuerdo",
    5: "Totalmente de acuerdo",
}
NA_VALUE = "na"                      # valor que envía el formulario
NA_LABEL = "No he tenido oportunidad"
INSTRUMENT_VERSION = 2               # v2: 10 preguntas por inteligencia + respuesta "no aplicable"
QUESTIONS_PER_INTELLIGENCE = 10      # cada inteligencia debe tener EXACTAMENTE 10 preguntas activas
MIN_ANSWERED = 5                     # mínimo de respuestas válidas (no N/A) para calcular un área
NOTICE_VERSION = 1                   # versión del aviso de privacidad


class Intelligence(models.Model):
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=60)
    description = models.TextField()
    order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order"]
        verbose_name = "inteligencia"
        verbose_name_plural = "inteligencias"

    def __str__(self):
        return self.name


class Question(models.Model):
    intelligence = models.ForeignKey(Intelligence, on_delete=models.PROTECT, related_name="questions")
    text = models.CharField(max_length=250)
    order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)
    version = models.PositiveSmallIntegerField(default=INSTRUMENT_VERSION)

    class Meta:
        ordering = ["intelligence__order", "order"]
        verbose_name = "pregunta"
        verbose_name_plural = "preguntas"

    def __str__(self):
        return self.text


class Assessment(models.Model):
    """Una evaluación completa de un usuario. Solo se guarda si está completa."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assessments")
    instrument_version = models.PositiveSmallIntegerField(default=INSTRUMENT_VERSION)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"Evaluación {self.pk} de {self.user}"


class AssessmentResponse(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="responses")
    question = models.ForeignKey(Question, on_delete=models.PROTECT)
    # NULL = "No he tenido oportunidad" (no aplicable). Nunca se guarda como 0.
    value = models.PositiveSmallIntegerField(null=True, blank=True)
    # Copia del texto que la persona vio: si la pregunta se edita después, su resultado no cambia.
    question_text = models.CharField(max_length=250, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["assessment", "question"], name="una_respuesta_por_pregunta"),
            models.CheckConstraint(
                condition=models.Q(value__isnull=True) | models.Q(value__gte=SCALE_MIN, value__lte=SCALE_MAX),
                name="respuesta_nula_o_en_rango_1_5",
            ),
        ]


class IntelligenceScore(models.Model):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="scores")
    intelligence = models.ForeignKey(Intelligence, on_delete=models.PROTECT)
    raw_score = models.PositiveSmallIntegerField()          # suma de respuestas válidas
    max_score = models.PositiveSmallIntegerField()          # respuestas válidas x 5
    answered_count = models.PositiveSmallIntegerField(default=0)  # respuestas válidas (sin N/A)
    total_count = models.PositiveSmallIntegerField(default=0)     # preguntas del área
    # NULL = datos insuficientes (muy pocas respuestas válidas). No se rellena con 0.
    percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    @property
    def average(self):
        """Promedio de respuestas válidas del área (entre 1 y 5)."""
        return self.raw_score / self.answered_count if self.answered_count else None

    class Meta:
        ordering = ["intelligence__order"]
        constraints = [
            models.UniqueConstraint(fields=["assessment", "intelligence"], name="un_puntaje_por_inteligencia"),
            models.CheckConstraint(
                condition=models.Q(percentage__isnull=True) | models.Q(percentage__gte=0, percentage__lte=100),
                name="porcentaje_entre_0_y_100",
            ),
        ]


class UserConsent(models.Model):
    """Aceptación del aviso de privacidad y consentimiento OPCIONAL para investigación."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consent")
    privacy_accepted_at = models.DateTimeField()
    notice_version = models.PositiveSmallIntegerField(default=NOTICE_VERSION)
    research_consent = models.BooleanField(default=False)

    def __str__(self):
        return f"Consentimiento de {self.user}"


# ---------------------------------------------------------------- Actividades (quizzes)
class Activity(models.Model):
    class Kind(models.TextChoices):
        QUIZ = "quiz", "Quiz"

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.QUIZ)
    intelligence = models.ForeignKey(Intelligence, on_delete=models.PROTECT, related_name="activities")
    instructions = models.TextField()
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["intelligence__order", "title"]
        verbose_name = "actividad"
        verbose_name_plural = "actividades"

    def __str__(self):
        return self.title


class ActivityQuestion(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="questions")
    text = models.CharField(max_length=250)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["activity", "order"], name="orden_unico_por_actividad")]

    def __str__(self):
        return self.text


class ActivityChoice(models.Model):
    question = models.ForeignKey(ActivityQuestion, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=200)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.text


class ActivityAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts")
    activity = models.ForeignKey(Activity, on_delete=models.PROTECT, related_name="attempts")
    correct_count = models.PositiveSmallIntegerField()
    total_count = models.PositiveSmallIntegerField()
    score = models.DecimalField(max_digits=5, decimal_places=2)       # 0-100
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)  # medida en el servidor
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"]), models.Index(fields=["activity"])]
        constraints = [
            models.CheckConstraint(condition=models.Q(score__gte=0, score__lte=100), name="intento_puntaje_0_100"),
            models.CheckConstraint(condition=models.Q(correct_count__lte=models.F("total_count")),
                                   name="intento_aciertos_no_exceden_total"),
        ]


class ActivityAttemptAnswer(models.Model):
    attempt = models.ForeignKey(ActivityAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(ActivityQuestion, on_delete=models.PROTECT)
    choice = models.ForeignKey(ActivityChoice, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["attempt", "question"], name="una_respuesta_por_pregunta_intento")]


# ---------------------------------------------------------------- Auditoría (RF-08)
class AuditLog(models.Model):
    """Registro de eventos administrativos y de seguridad. Nunca guarda contraseñas ni secretos."""
    class Action(models.TextChoices):
        CREATE = "create", "Creación"
        UPDATE = "update", "Modificación"
        DELETE = "delete", "Eliminación"
        ROLE_CHANGE = "role_change", "Cambio de roles"
        LOGIN_FAILED = "login_failed", "Inicio de sesión fallido"
        LOGIN_LOCKED = "login_locked", "Acceso bloqueado por intentos"
        PASSWORD_RESET = "password_reset", "Solicitud de recuperación de contraseña"
        EXPORT = "export", "Exportación de investigación"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs",
    )
    actor_username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=40, choices=Action.choices)
    target_model = models.CharField(max_length=80, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    target_repr = models.CharField(max_length=200, blank=True)
    details = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"
        indexes = [
            models.Index(fields=["action", "-created_at"]),
            models.Index(fields=["target_model", "-created_at"]),
        ]

    def __str__(self):
        who = self.actor_username or "sistema"
        return f"[{self.get_action_display()}] {who} -> {self.target_model or '-'}:{self.target_id or '-'}"

