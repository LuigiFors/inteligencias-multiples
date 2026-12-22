"""Lógica de negocio: integridad del instrumento, validación, cálculo y guardado."""
from collections import defaultdict, namedtuple
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from .models import (
    INSTRUMENT_VERSION, MIN_ANSWERED, NA_VALUE, QUESTIONS_PER_INTELLIGENCE, SCALE_MAX, SCALE_MIN,
    Activity, ActivityAttempt, ActivityAttemptAnswer, Assessment, AssessmentResponse, Intelligence,
    IntelligenceScore, Question,
)

Score = namedtuple("Score", "raw answered total pct")


class InvalidAnswers(Exception):
    """Respuestas incompletas o fuera de rango."""


def active_questions():
    return list(Question.objects.filter(active=True, intelligence__active=True).select_related("intelligence"))


def instrument_problems():
    """Cada inteligencia activa debe tener exactamente QUESTIONS_PER_INTELLIGENCE preguntas activas."""
    intelligences = list(Intelligence.objects.filter(active=True))
    if not intelligences:
        return ["No hay inteligencias activas. Ejecuta: python manage.py seed_diagnostico"]
    problems = []
    for i in intelligences:
        n = i.questions.filter(active=True).count()
        if n != QUESTIONS_PER_INTELLIGENCE:
            problems.append(f"{i.name}: tiene {n} preguntas activas y deben ser {QUESTIONS_PER_INTELLIGENCE}.")
    return problems


def parse_answers(post, questions):
    """
    Convierte request.POST (campos q_<id>) en {question_id: valor | None}.
    None = "No he tenido oportunidad". Valida todo en el servidor.
    """
    answers, missing = {}, []
    for q in questions:
        raw = post.get(f"q_{q.pk}")
        if raw == NA_VALUE:
            answers[q.pk] = None
            continue
        try:
            value = int(raw)
        except (TypeError, ValueError):
            missing.append(q.pk)
            continue
        if not SCALE_MIN <= value <= SCALE_MAX:
            raise InvalidAnswers("Hay una respuesta fuera de la escala permitida.")
        answers[q.pk] = value
    if missing:
        raise InvalidAnswers(f"Faltan {len(missing)} pregunta(s) por responder.")
    return answers


def calculate_scores(answers, questions):
    """
    Por inteligencia, SOLO con respuestas válidas (las N/A se excluyen, no valen cero):
      promedio P = suma / respuestas_válidas        (entre 1 y 5)
      índice   S = (P - 1) / 4 * 100                (entre 0 y 100)
    Si hay menos de MIN_ANSWERED respuestas válidas, S = None (datos insuficientes).
    Devuelve {intelligence: Score(raw, answered, total, pct)}.
    """
    valid, totals = defaultdict(list), defaultdict(int)
    for q in questions:
        totals[q.intelligence] += 1
        value = answers[q.pk]
        if value is not None:
            valid[q.intelligence].append(value)
    result = {}
    for intel, total in totals.items():
        values = valid[intel]
        pct = None
        if len(values) >= MIN_ANSWERED:
            n = len(values)
            pct = (Decimal(sum(values) - n * SCALE_MIN) / Decimal(n * (SCALE_MAX - SCALE_MIN)) * 100)
            pct = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        result[intel] = Score(sum(values), len(values), total, pct)
    return result


@transaction.atomic
def save_assessment(user, answers, questions):
    """Guarda evaluación + respuestas + puntajes en una sola transacción (todo o nada)."""
    assessment = Assessment.objects.create(user=user, instrument_version=INSTRUMENT_VERSION)
    AssessmentResponse.objects.bulk_create([
        AssessmentResponse(assessment=assessment, question=q, value=answers[q.pk], question_text=q.text)
        for q in questions
    ])
    IntelligenceScore.objects.bulk_create([
        IntelligenceScore(
            assessment=assessment, intelligence=intel, raw_score=s.raw, max_score=s.answered * SCALE_MAX,
            answered_count=s.answered, total_count=s.total, percentage=s.pct)
        for intel, s in calculate_scores(answers, questions).items()
    ])
    return assessment


# ---------------------------------------------------------------- Perfil y recomendaciones
def build_profile(assessment):
    """
    Prepara los puntajes de una evaluación para mostrarlos. Reglas:
    - Solo se comparan áreas entre sí si al menos 4 tienen datos suficientes.
    - Entonces: 2 áreas con mayor puntuación relativa, 2 "para explorar", el resto intermedias.
    """
    scores = list(assessment.scores.select_related("intelligence"))
    valid = [s for s in scores if s.percentage is not None]
    ranked = sorted(valid, key=lambda s: (s.percentage, s.intelligence.order))
    can_compare = len(valid) >= 4
    low = ranked[:2] if can_compare else []
    high = ranked[-2:] if can_compare else []
    for s in scores:
        if s.percentage is None:
            s.band = "Datos insuficientes"
        elif not can_compare:
            s.band = "Perfil parcial"
        elif s in high:
            s.band = "Mayor puntuación relativa"
        elif s in low:
            s.band = "Para explorar con actividades"
        else:
            s.band = "Puntuación intermedia"
    return {
        "scores": scores, "can_compare": can_compare, "low": low, "high": high[::-1],
        "insufficient": [s for s in scores if s.percentage is None],
    }


def recommend_activities(user, profile, limit=4):
    """
    Reglas de recomendación (RF-04):
      1. Áreas "para explorar" (las 2 de menor puntuación relativa).
      2. Áreas con datos insuficientes (p. ej. marcó "No he tenido oportunidad"): conviene explorarlas.
    De esas áreas se sugieren actividades activas; primero las que el usuario aún no ha intentado.
    Devuelve [(actividad, motivo)].
    """
    reasons = {}
    for s in profile["low"]:
        reasons[s.intelligence_id] = "Es una de tus áreas con menor puntuación relativa."
    for s in profile["insufficient"]:
        reasons.setdefault(s.intelligence_id, "Aún no hay datos suficientes: es una buena forma de explorarla.")
    if not reasons:
        return []
    tried = set(ActivityAttempt.objects.filter(user=user).values_list("activity_id", flat=True))
    activities = list(Activity.objects.filter(active=True, intelligence_id__in=reasons).select_related("intelligence"))
    activities.sort(key=lambda a: (a.pk in tried, a.intelligence.order, a.title))
    return [(a, reasons[a.intelligence_id]) for a in activities[:limit]]


# ---------------------------------------------------------------- Intentos de actividad
MAX_DURATION_SECONDS = 3600


def activity_problems(activity):
    """Cada pregunta debe tener al menos 2 opciones y exactamente 1 correcta."""
    problems = []
    questions = list(activity.questions.prefetch_related("choices"))
    if not questions:
        return ["La actividad no tiene preguntas."]
    for q in questions:
        choices = list(q.choices.all())
        if len(choices) < 2 or sum(c.is_correct for c in choices) != 1:
            problems.append(f"Pregunta {q.order}: necesita 2+ opciones y exactamente 1 correcta.")
    return problems


def parse_quiz_answers(post, questions):
    """{pregunta_id: ActivityChoice}. Cada opción debe pertenecer a SU pregunta (no se confía en el navegador)."""
    answers, missing = {}, 0
    for q in questions:
        raw = post.get(f"a_{q.pk}")
        try:
            choice_id = int(raw)
        except (TypeError, ValueError):
            missing += 1
            continue
        choice = next((c for c in q.choices.all() if c.pk == choice_id), None)
        if choice is None:
            raise InvalidAnswers("Hay una opción que no corresponde a la pregunta.")
        answers[q.pk] = choice
    if missing:
        raise InvalidAnswers(f"Faltan {missing} pregunta(s) por responder.")
    return answers


@transaction.atomic
def save_attempt(user, activity, questions, answers, duration_seconds=None):
    total = len(questions)
    correct = sum(1 for q in questions if answers[q.pk].is_correct)
    score = (Decimal(correct) / Decimal(total) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if duration_seconds is not None:
        duration_seconds = max(0, min(int(duration_seconds), MAX_DURATION_SECONDS))
    attempt = ActivityAttempt.objects.create(
        user=user, activity=activity, correct_count=correct, total_count=total,
        score=score, duration_seconds=duration_seconds)
    ActivityAttemptAnswer.objects.bulk_create([
        ActivityAttemptAnswer(attempt=attempt, question=q, choice=answers[q.pk]) for q in questions])
    return attempt
