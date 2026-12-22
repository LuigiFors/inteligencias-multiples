import json
import time
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse

from . import services
from .models import (
    Activity, ActivityAttempt, ActivityAttemptAnswer, ActivityChoice, ActivityQuestion, Assessment, Question,
)
from .tests import NA, Base


class ActBase(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        call_command("seed_actividades", verbosity=0)

    def setUp(self):
        self.client.force_login(self.user)

    def quiz_post(self, activity, correct=True, **overrides):
        data = {}
        for q in activity.questions.prefetch_related("choices"):
            choices = list(q.choices.all())
            pick = next(c for c in choices if c.is_correct == correct)
            data[f"a_{q.pk}"] = pick.pk
        data.update(overrides)
        return data

    def take_diagnostic(self, data):
        return self.client.post(reverse("diagnostico:start"), data)

    def area_payload(self, low_codes=(), value=4, low=1, na_codes=()):
        data = self.payload(value)
        for code in low_codes:
            for q in self.area_questions(code):
                data[f"q_{q.pk}"] = low
        for code in na_codes:
            for q in self.area_questions(code):
                data[f"q_{q.pk}"] = NA
        return data


class ContentTests(ActBase):
    def test_seed_8_actividades_4_preguntas_y_una_correcta(self):
        self.assertEqual(Activity.objects.count(), 8)
        for a in Activity.objects.all():
            self.assertEqual(a.questions.count(), 4)
            self.assertEqual(services.activity_problems(a), [], a.title)

    def test_seed_es_idempotente(self):
        call_command("seed_actividades", verbosity=0)
        self.assertEqual(ActivityQuestion.objects.count(), 32)
        self.assertEqual(ActivityChoice.objects.count(), 128)

    def test_seed_es_idempotente_con_intentos_previos(self):
        act = Activity.objects.first()
        self.client.post(reverse("actividades:detail", args=[act.slug]), self.quiz_post(act, True))
        self.assertEqual(ActivityAttempt.objects.count(), 1)
        call_command("seed_actividades", verbosity=0)
        self.assertEqual(ActivityQuestion.objects.count(), 32)
        self.assertEqual(ActivityChoice.objects.count(), 128)
        self.assertEqual(ActivityAttemptAnswer.objects.count(), 4)

    def test_actividad_mal_configurada_no_se_puede_abrir(self):
        a = Activity.objects.first()
        c = ActivityChoice.objects.filter(question__activity=a, is_correct=True).first()
        c.is_correct = False
        c.save()
        self.assertEqual(self.client.get(reverse("actividades:detail", args=[a.slug])).status_code, 503)


class AttemptTests(ActBase):
    def setUp(self):
        super().setUp()
        self.activity = Activity.objects.get(slug="palabras-y-significados")
        self.url = reverse("actividades:detail", args=[self.activity.slug])

    def test_intento_perfecto(self):
        self.client.get(self.url)
        r = self.client.post(self.url, self.quiz_post(self.activity, True))
        t = ActivityAttempt.objects.get()
        self.assertRedirects(r, reverse("actividades:attempt", args=[self.activity.slug, t.pk]))
        self.assertEqual((t.correct_count, t.total_count, t.score), (4, 4, Decimal("100.00")))
        self.assertEqual(t.answers.count(), 4)
        self.assertContains(self.client.get(r["Location"]), "4 de 4")

    def test_intento_todo_incorrecto_y_parcial(self):
        self.client.post(self.url, self.quiz_post(self.activity, False))
        self.assertEqual(ActivityAttempt.objects.get().score, Decimal("0.00"))
        data = self.quiz_post(self.activity, True)
        first = self.activity.questions.first()
        data[f"a_{first.pk}"] = first.choices.filter(is_correct=False).first().pk
        self.client.post(self.url, data)
        self.assertEqual(ActivityAttempt.objects.first().score, Decimal("75.00"))

    def test_RF05_duracion_la_mide_el_servidor(self):
        self.client.get(self.url)
        s = self.client.session
        s[f"act_started_{self.activity.pk}"] = time.time() - 42
        s.save()
        self.client.post(self.url, self.quiz_post(self.activity, True, duracion="1"))
        self.assertIn(ActivityAttempt.objects.get().duration_seconds, range(41, 46))  # ignora lo que mande el navegador

    def test_duracion_se_limita(self):
        qs = list(self.activity.questions.prefetch_related("choices"))
        answers = {q.pk: q.choices.first() for q in qs}
        t = services.save_attempt(self.user, self.activity, qs, answers, duration_seconds=10**9)
        self.assertEqual(t.duration_seconds, services.MAX_DURATION_SECONDS)

    def test_SEG04_faltan_respuestas(self):
        data = self.quiz_post(self.activity)
        data.pop(next(iter(data)))
        self.assertContains(self.client.post(self.url, data), "Faltan")
        self.assertEqual(ActivityAttempt.objects.count(), 0)

    def test_SEG01_opcion_de_otra_pregunta_se_rechaza(self):
        data = self.quiz_post(self.activity)
        q1, q2 = list(self.activity.questions.all())[:2]
        data[f"a_{q1.pk}"] = q2.choices.first().pk       # opción válida, pero de otra pregunta
        self.assertContains(self.client.post(self.url, data), "no corresponde")
        self.assertEqual(ActivityAttempt.objects.count(), 0)

    def test_SEG01_opcion_inexistente_o_basura(self):
        q = self.activity.questions.first()
        for bad in ("999999", "abc", "-1", ""):
            r = self.client.post(self.url, self.quiz_post(self.activity, **{f"a_{q.pk}": bad}))
            self.assertEqual(r.status_code, 200)
        self.assertEqual(ActivityAttempt.objects.count(), 0)

    def test_SEG02_no_se_ve_intento_ajeno(self):
        self.client.post(self.url, self.quiz_post(self.activity))
        t = ActivityAttempt.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("actividades:attempt", args=[self.activity.slug, t.pk])).status_code, 404)

    def test_SEG05_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.user)
        self.assertEqual(c.post(self.url, self.quiz_post(self.activity)).status_code, 403)

    def test_requiere_login(self):
        c = Client()
        for url in (reverse("actividades:list"), self.url, reverse("progress")):
            self.assertEqual(c.get(url).status_code, 302)

    def test_DAT_restricciones_de_bd(self):
        qs = list(self.activity.questions.all())
        with self.assertRaises(IntegrityError), transaction.atomic():      # puntaje fuera de rango
            ActivityAttempt.objects.create(user=self.user, activity=self.activity, correct_count=1, total_count=4, score=150)
        with self.assertRaises(IntegrityError), transaction.atomic():      # más aciertos que preguntas
            ActivityAttempt.objects.create(user=self.user, activity=self.activity, correct_count=5, total_count=4, score=100)
        t = ActivityAttempt.objects.create(user=self.user, activity=self.activity, correct_count=1, total_count=4, score=25)
        c = qs[0].choices.first()
        ActivityAttemptAnswer.objects.create(attempt=t, question=qs[0], choice=c)
        with self.assertRaises(IntegrityError), transaction.atomic():      # respuesta duplicada
            ActivityAttemptAnswer.objects.create(attempt=t, question=qs[0], choice=c)


class RecommendationTests(ActBase):
    def recs(self):
        a = Assessment.objects.filter(user=self.user).first()
        return services.recommend_activities(self.user, services.build_profile(a))

    def test_recomienda_las_dos_areas_con_menor_puntuacion(self):
        self.take_diagnostic(self.area_payload(low_codes=["musical", "espacial"]))
        slugs = {a.intelligence.code for a, _ in self.recs()}
        self.assertEqual(slugs, {"musical", "espacial"})

    def test_recomienda_areas_con_datos_insuficientes(self):
        self.take_diagnostic(self.area_payload(na_codes=["naturalista"]))
        reasons = {a.intelligence.code: r for a, r in self.recs()}
        self.assertIn("naturalista", reasons)
        self.assertIn("datos suficientes", reasons["naturalista"])

    def test_primero_las_no_intentadas(self):
        self.take_diagnostic(self.area_payload(low_codes=["musical", "espacial"]))
        done = Activity.objects.get(slug="ritmo-y-sonido")
        services.save_attempt(self.user, done, list(done.questions.prefetch_related("choices")),
                              {q.pk: q.choices.first() for q in done.questions.all()})
        self.assertEqual(self.recs()[-1][0].slug, "ritmo-y-sonido")

    def test_sin_actividades_activas_no_falla(self):
        Activity.objects.update(active=False)
        self.take_diagnostic(self.area_payload(low_codes=["musical"]))
        self.assertEqual(self.recs(), [])

    def test_aparecen_en_la_pagina_de_resultados(self):
        r = self.take_diagnostic(self.area_payload(low_codes=["musical", "espacial"]))
        page = self.client.get(r["Location"])
        self.assertContains(page, "Actividades recomendadas")
        self.assertContains(page, "Ritmo y sonido")


class ApiTests(ActBase):
    def get(self, query="", client=None):
        return (client or self.client).get(reverse("api_progress") + query)

    def test_requiere_autenticacion(self):
        r = self.get(client=Client())
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json(), {"error": "No autenticado."})

    def test_solo_post_get_permitido(self):
        self.assertEqual(self.client.post(reverse("api_progress")).status_code, 405)

    def test_devuelve_solo_datos_propios(self):
        self.take_diagnostic(self.payload(4))
        act = Activity.objects.first()
        self.client.post(reverse("actividades:detail", args=[act.slug]), self.quiz_post(act))
        self.client.force_login(self.other)
        self.take_diagnostic(self.payload(2))
        data = self.get().json()
        self.assertEqual(len(data["assessments"]), 1)
        self.assertEqual(data["attempts"], [])
        self.assertTrue(all(v == 25.0 for v in data["assessments"][0]["scores"].values()))

    def test_estructura_y_nulos_para_datos_insuficientes(self):
        self.take_diagnostic(self.area_payload(na_codes=["musical"]))
        data = self.get().json()
        self.assertEqual(len(data["intelligences"]), 8)
        self.assertIsNone(data["assessments"][0]["scores"]["musical"])

    def test_limite_validado(self):
        for bad in ("0", "51", "-3", "abc", "1.5"):
            self.assertEqual(self.get(f"?limite={bad}").status_code, 400, bad)
        self.assertEqual(self.get("?limite=1").status_code, 200)

    def test_limite_recorta_a_los_mas_recientes(self):
        for _ in range(3):
            self.take_diagnostic(self.payload(3))
        self.assertEqual(len(self.get("?limite=2").json()["assessments"]), 2)

    def test_pagina_de_progreso(self):
        self.assertContains(self.client.get(reverse("progress")), "Mi progreso")
