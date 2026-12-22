import time

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from . import services
from .forms import RegisterForm
from .models import (
    MIN_ANSWERED, NA_LABEL, NA_VALUE, NOTICE_VERSION, SCALE_LABELS, Activity, Intelligence, UserConsent,
)

STUDENT_GROUP = "Estudiante"


def register(request):
    if request.user.is_authenticated:
        return redirect("diagnostico:intro")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        group, _ = Group.objects.get_or_create(name=STUDENT_GROUP)
        user.groups.add(group)
        UserConsent.objects.create(
            user=user, privacy_accepted_at=timezone.now(), notice_version=NOTICE_VERSION,
            research_consent=form.cleaned_data["research_consent"])
        login(request, user)
        messages.success(request, "Cuenta creada. Ya puedes hacer el diagnóstico.")
        return redirect("diagnostico:intro")
    return render(request, "registration/register.html", {"form": form})


@login_required
def intro(request):
    last = request.user.assessments.first()
    return render(request, "diagnostico/intro.html", {"last": last, "total": len(services.active_questions())})


@login_required
@require_http_methods(["GET", "POST"])
def start(request):
    problems = services.instrument_problems()
    if problems:  # integridad: sin 10 preguntas activas por inteligencia no se puede responder
        return render(request, "diagnostico/unavailable.html",
                      {"problems": problems if request.user.is_staff else None}, status=503)
    questions = services.active_questions()
    groups = {}
    for q in questions:
        groups.setdefault(q.intelligence, []).append(q)

    error, previous = None, {}
    if request.method == "POST":
        previous = {k: v for k, v in request.POST.items() if k.startswith("q_")}
        try:
            answers = services.parse_answers(request.POST, questions)
        except services.InvalidAnswers as exc:
            error = str(exc)
        else:
            assessment = services.save_assessment(request.user, answers, questions)
            return redirect("diagnostico:result", pk=assessment.pk)

    return render(request, "diagnostico/test.html", {
        "groups": groups, "scale": SCALE_LABELS.items(), "error": error, "previous": previous,
        "na_value": NA_VALUE, "na_label": NA_LABEL,
    })


@login_required
def result(request, pk=None):
    # Solo se buscan evaluaciones del usuario autenticado: un id ajeno da 404.
    qs = request.user.assessments
    assessment = get_object_or_404(qs, pk=pk) if pk else qs.first()
    if assessment is None:
        messages.info(request, "Todavía no tienes resultados. Haz el diagnóstico primero.")
        return redirect("diagnostico:intro")

    profile = services.build_profile(assessment)
    scores = profile["scores"]
    chart = {
        "labels": [s.intelligence.name for s in scores],
        "values": [float(s.percentage) if s.percentage is not None else None for s in scores],
    }
    return render(request, "diagnostico/result.html", {
        "assessment": assessment, "scores": scores, "can_compare": profile["can_compare"],
        "weakest": profile["low"], "strongest": profile["high"], "chart": chart,
        "per_area": scores[0].total_count if scores else 0,
        "na_total": sum(s.total_count - s.answered_count for s in scores),
        "min_answered": MIN_ANSWERED,
        "recommendations": services.recommend_activities(request.user, profile),
    })


@login_required
def history(request):
    return render(request, "diagnostico/history.html", {"assessments": request.user.assessments.all()})


def privacy(request):
    return render(request, "diagnostico/privacy.html", {"notice_version": NOTICE_VERSION})


# ---------------------------------------------------------------- Actividades
@login_required
def activity_list(request):
    activities = Activity.objects.filter(active=True).select_related("intelligence")
    tried = set(request.user.attempts.values_list("activity_id", flat=True))
    groups = {}
    for a in activities:
        a.tried = a.pk in tried
        groups.setdefault(a.intelligence, []).append(a)
    return render(request, "diagnostico/activity_list.html", {"groups": groups})


@login_required
@require_http_methods(["GET", "POST"])
def activity_detail(request, slug):
    activity = get_object_or_404(Activity.objects.select_related("intelligence"), slug=slug, active=True)
    if services.activity_problems(activity):
        return render(request, "diagnostico/unavailable.html", {"problems": None}, status=503)
    questions = list(activity.questions.prefetch_related("choices"))
    session_key = f"act_started_{activity.pk}"

    error, previous = None, {}
    if request.method == "POST":
        previous = {k: v for k, v in request.POST.items() if k.startswith("a_")}
        try:
            answers = services.parse_quiz_answers(request.POST, questions)
        except services.InvalidAnswers as exc:
            error = str(exc)
        else:
            started = request.session.pop(session_key, None)  # la duración la mide el servidor
            duration = int(time.time() - started) if started else None
            attempt = services.save_attempt(request.user, activity, questions, answers, duration)
            return redirect("actividades:attempt", slug=activity.slug, pk=attempt.pk)
    else:
        request.session[session_key] = time.time()

    return render(request, "diagnostico/activity_detail.html", {
        "activity": activity, "questions": questions, "error": error, "selected": set(previous.values()),
    })


@login_required
def attempt_detail(request, slug, pk):
    attempt = get_object_or_404(
        request.user.attempts.select_related("activity__intelligence"), pk=pk, activity__slug=slug)
    answers = {a.question_id: a.choice for a in attempt.answers.select_related("choice")}
    review = []
    for q in attempt.activity.questions.prefetch_related("choices"):
        correct = next((c for c in q.choices.all() if c.is_correct), None)
        review.append({"question": q, "chosen": answers.get(q.pk), "correct": correct})
    return render(request, "diagnostico/attempt.html", {"attempt": attempt, "review": review})


# ---------------------------------------------------------------- Progreso
@login_required
def progress(request):
    return render(request, "diagnostico/progress.html")


@require_GET
def api_progress(request):
    """Datos agregados SOLO del usuario autenticado, para las gráficas."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "No autenticado."}, status=401)
    try:
        limit = int(request.GET.get("limite", "20"))
    except ValueError:
        return JsonResponse({"error": "El parámetro 'limite' debe ser un número entero."}, status=400)
    if not 1 <= limit <= 50:
        return JsonResponse({"error": "El parámetro 'limite' debe estar entre 1 y 50."}, status=400)

    assessments = list(request.user.assessments.prefetch_related("scores__intelligence")[:limit])[::-1]
    attempts = list(request.user.attempts.select_related("activity__intelligence")[:limit])[::-1]
    return JsonResponse({
        "intelligences": [{"code": i.code, "name": i.name} for i in Intelligence.objects.filter(active=True)],
        "assessments": [{
            "id": a.pk,
            "date": timezone.localtime(a.created_at).strftime("%Y-%m-%d %H:%M"),
            "scores": {s.intelligence.code: (float(s.percentage) if s.percentage is not None else None)
                       for s in a.scores.all()},
        } for a in assessments],
        "attempts": [{
            "date": timezone.localtime(t.created_at).strftime("%Y-%m-%d %H:%M"),
            "activity": t.activity.title, "intelligence": t.activity.intelligence.code,
            "score": float(t.score), "duration_seconds": t.duration_seconds,
        } for t in attempts],
    })
