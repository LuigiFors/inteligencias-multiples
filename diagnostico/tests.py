import csv
import io
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import (
    QUESTIONS_PER_INTELLIGENCE, Assessment, AssessmentResponse, Intelligence, IntelligenceScore,
    Question, UserConsent,
)

NA = "na"


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_diagnostico", verbosity=0)
        # Si el seed trae menos de 10 preguntas por área, se completan solo para la prueba.
        for i in Intelligence.objects.all():
            for k in range(i.questions.count() + 1, QUESTIONS_PER_INTELLIGENCE + 1):
                Question.objects.create(intelligence=i, order=k, text=f"Pregunta de prueba {k}")
        cls.user = User.objects.create_user("ana", "ana@x.com", "Passw0rd!xyz", first_name="Ana")
        cls.other = User.objects.create_user("beto", "beto@x.com", "Passw0rd!xyz")

    def payload(self, value=3, **overrides):
        data = {f"q_{q.pk}": value for q in Question.objects.all()}
        data.update(overrides)
        return data

    def area_questions(self, code):
        return list(Question.objects.filter(intelligence__code=code).order_by("order"))


class IntegrityTests(Base):
    def test_ocho_inteligencias_con_diez_preguntas(self):
        self.assertEqual(Intelligence.objects.count(), 8)
        for i in Intelligence.objects.all():
            self.assertEqual(i.questions.filter(active=True).count(), 10)
        self.assertEqual(services.instrument_problems(), [])
        call_command("check_instrumento", verbosity=0)

    def test_seed_repara_preguntas_faltantes(self):
        Question.objects.filter(intelligence=Intelligence.objects.first(), order__gt=5).delete()

        call_command("seed_diagnostico", verbosity=0)

        self.assertEqual(services.instrument_problems(), [])

    def test_si_falta_una_pregunta_no_se_puede_responder(self):
        q = Question.objects.first()
        q.active = False
        q.save()
        self.assertTrue(services.instrument_problems())
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("diagnostico:start")).status_code, 503)
        self.assertEqual(self.client.post(reverse("diagnostico:start"), self.payload(3)).status_code, 503)
        self.assertEqual(Assessment.objects.count(), 0)

    def test_pregunta_extra_tambien_invalida(self):
        Question.objects.create(intelligence=Intelligence.objects.first(), order=11, text="extra")
        self.assertTrue(services.instrument_problems())


class AuthTests(Base):
    REG = {"username": "nuevo", "first_name": "Nuevo", "email": "n@x.com",
           "password1": "Cl4ve-segura-99", "password2": "Cl4ve-segura-99"}

    def test_rutas_protegidas_redirigen_a_login(self):
        for name in ["diagnostico:intro", "diagnostico:start", "diagnostico:latest_result", "diagnostico:history"]:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn("/cuenta/entrar/", r["Location"])

    def test_registro_con_consentimiento(self):
        r = self.client.post(reverse("register"), {**self.REG, "accept_privacy": "on", "research_consent": "on"})
        self.assertRedirects(r, reverse("diagnostico:intro"))
        u = User.objects.get(username="nuevo")
        self.assertTrue(u.groups.filter(name="Estudiante").exists())
        self.assertTrue(u.consent.research_consent)

    def test_investigacion_es_opcional(self):
        self.client.post(reverse("register"), {**self.REG, "accept_privacy": "on"})
        self.assertFalse(User.objects.get(username="nuevo").consent.research_consent)

    def test_sin_aceptar_privacidad_no_hay_cuenta(self):
        r = self.client.post(reverse("register"), self.REG)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="nuevo").exists())

    def test_registro_rechaza_correo_repetido(self):
        r = self.client.post(reverse("register"), {**self.REG, "email": "ANA@x.com", "accept_privacy": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="nuevo").exists())

    def test_login(self):
        r = self.client.post(reverse("login"), {"username": "ana", "password": "Passw0rd!xyz"})
        self.assertRedirects(r, reverse("diagnostico:intro"))

    def test_aviso_de_privacidad_es_publico(self):
        self.assertEqual(self.client.get(reverse("diagnostico:privacy")).status_code, 200)


class ScoringTests(Base):
    def scores(self, answers):
        qs = services.active_questions()
        return {i.code: s for i, s in services.calculate_scores(answers, qs).items()}

    def test_extremos(self):
        qs = services.active_questions()
        self.assertTrue(all(s.pct == 0 for s in self.scores({q.pk: 1 for q in qs}).values()))
        high = self.scores({q.pk: 5 for q in qs})
        self.assertTrue(all(s.pct == 100 and s.answered == 10 for s in high.values()))

    def test_promedio_e_indice(self):
        qs = services.active_questions()
        for s in self.scores({q.pk: 4 for q in qs}).values():
            self.assertEqual(s.raw / s.answered, 4)
            self.assertEqual(s.pct, Decimal("75.00"))

    def test_NA_se_excluye_y_no_cuenta_como_cero(self):
        qs = services.active_questions()
        answers = {q.pk: 5 for q in qs}
        for q in self.area_questions("musical")[:5]:   # 5 de 10 en "No he tenido oportunidad"
            answers[q.pk] = None
        s = self.scores(answers)["musical"]
        self.assertEqual((s.answered, s.total), (5, 10))
        self.assertEqual(s.pct, Decimal("100.00"))     # si N/A valiera 0, saldría 50

    def test_pocas_respuestas_validas_da_datos_insuficientes_no_cero(self):
        qs = services.active_questions()
        answers = {q.pk: 5 for q in qs}
        for q in self.area_questions("musical")[:6]:   # quedan 4 válidas (< 5)
            answers[q.pk] = None
        self.assertIsNone(self.scores(answers)["musical"].pct)

    def test_todo_NA_no_divide_entre_cero(self):
        qs = services.active_questions()
        self.assertTrue(all(s.pct is None and s.answered == 0 for s in self.scores({q.pk: None for q in qs}).values()))


class FlowTests(Base):
    def setUp(self):
        self.client.force_login(self.user)

    def test_flujo_completo(self):
        r = self.client.post(reverse("diagnostico:start"), self.payload(4))
        a = Assessment.objects.get(user=self.user)
        self.assertRedirects(r, reverse("diagnostico:result", args=[a.pk]))
        self.assertEqual(a.responses.count(), 80)
        self.assertEqual(a.scores.count(), 8)
        self.assertEqual(a.instrument_version, 2)
        self.assertContains(self.client.get(r["Location"]), "Tus resultados")

    def test_guarda_NA_como_nulo_y_copia_del_texto(self):
        q = Question.objects.first()
        self.client.post(reverse("diagnostico:start"), self.payload(3, **{f"q_{q.pk}": NA}))
        resp = AssessmentResponse.objects.get(question=q)
        self.assertIsNone(resp.value)
        self.assertEqual(resp.question_text, q.text)

    def test_editar_pregunta_no_altera_resultados_anteriores(self):
        q = Question.objects.first()
        self.client.post(reverse("diagnostico:start"), self.payload(3))
        original = q.text
        q.text = "Texto nuevo"
        q.save()
        self.assertEqual(AssessmentResponse.objects.get(question=q).question_text, original)

    def test_todo_NA_se_guarda_y_la_pagina_de_resultados_funciona(self):
        r = self.client.post(reverse("diagnostico:start"), self.payload(NA))
        page = self.client.get(r["Location"])
        self.assertContains(page, "Datos insuficientes")
        self.assertTrue(all(s.percentage is None for s in IntelligenceScore.objects.all()))

    def test_pocas_areas_evaluables_no_se_comparan(self):
        data = self.payload(4)
        for code in ["musical", "espacial", "naturalista", "intrapersonal", "interpersonal"]:
            for q in self.area_questions(code):
                data[f"q_{q.pk}"] = NA
        page = self.client.get(self.client.post(reverse("diagnostico:start"), data)["Location"])
        self.assertContains(page, "no se comparan entre sí")
        self.assertNotContains(page, "Áreas para explorar con actividades</h2>")

    def test_resultado_muestra_etiquetas_descriptivas(self):
        data = self.payload(3)
        for q in self.area_questions("musical"):
            data[f"q_{q.pk}"] = 5
        page = self.client.get(self.client.post(reverse("diagnostico:start"), data)["Location"])
        self.assertContains(page, "Mayor puntuación relativa")
        self.assertContains(page, "Para explorar con actividades")

    def test_SEG01_valor_fuera_de_rango(self):
        q = Question.objects.first()
        for bad in ("99", "0", "-1", "6"):
            r = self.client.post(reverse("diagnostico:start"), self.payload(3, **{f"q_{q.pk}": bad}))
            self.assertEqual(r.status_code, 200)
        self.assertEqual(Assessment.objects.count(), 0)

    def test_SEG04_faltan_respuestas(self):
        data = self.payload(3)
        data.pop(f"q_{Question.objects.first().pk}")
        data[f"q_{Question.objects.last().pk}"] = "abc"
        self.assertContains(self.client.post(reverse("diagnostico:start"), data), "Faltan")
        self.assertEqual(Assessment.objects.count(), 0)

    def test_SEG02_no_se_ve_resultado_ajeno(self):
        self.client.post(reverse("diagnostico:start"), self.payload(3))
        a = Assessment.objects.get(user=self.user)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("diagnostico:result", args=[a.pk])).status_code, 404)

    def test_SEG05_csrf_activo(self):
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.user)
        self.assertEqual(c.post(reverse("diagnostico:start"), self.payload(3)).status_code, 403)

    def test_DAT01_bd_acepta_nulo_pero_rechaza_fuera_de_rango(self):
        a = Assessment.objects.create(user=self.user)
        q1, q2 = Question.objects.all()[:2]
        AssessmentResponse.objects.create(assessment=a, question=q1, value=None)      # N/A permitido
        with self.assertRaises(IntegrityError), transaction.atomic():
            AssessmentResponse.objects.create(assessment=a, question=q2, value=9)

    def test_DAT01b_bd_rechaza_respuesta_duplicada(self):
        a = Assessment.objects.create(user=self.user)
        q = Question.objects.first()
        AssessmentResponse.objects.create(assessment=a, question=q, value=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AssessmentResponse.objects.create(assessment=a, question=q, value=3)

    def test_DAT02_transaccion_revierte_si_falla(self):
        qs = services.active_questions()
        answers = {q.pk: 3 for q in qs}
        answers[qs[0].pk] = 99  # viola el CHECK a nivel BD
        with self.assertRaises(IntegrityError):
            services.save_assessment(self.user, answers, qs)
        self.assertEqual(Assessment.objects.count(), 0)


class PrivacyTests(Base):
    def test_staff_no_superusuario_no_ve_resultados_en_admin(self):
        staff = User.objects.create_user("staff", "s@x.com", "Passw0rd!xyz", is_staff=True)
        c = Client()
        c.force_login(staff)
        self.assertEqual(c.get("/admin/diagnostico/assessment/").status_code, 403)
        self.assertEqual(c.get("/admin/diagnostico/userconsent/").status_code, 403)

    def test_superusuario_si_ve_resultados(self):
        su = User.objects.create_superuser("root", "r@x.com", "Passw0rd!xyz")
        c = Client()
        c.force_login(su)
        self.assertEqual(c.get("/admin/diagnostico/assessment/").status_code, 200)

    def test_exportacion_solo_con_consentimiento_y_sin_datos_personales(self):
        now = timezone.now()
        UserConsent.objects.create(user=self.user, privacy_accepted_at=now, research_consent=True)
        UserConsent.objects.create(user=self.other, privacy_accepted_at=now, research_consent=False)
        qs = services.active_questions()
        answers = {q.pk: 3 for q in qs}
        answers[qs[0].pk] = None
        services.save_assessment(self.user, answers, qs)
        services.save_assessment(self.other, {q.pk: 5 for q in qs}, qs)
        out = io.StringIO()
        call_command("exportar_investigacion", stdout=out)
        text = out.getvalue()
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(rows), 80)                              # solo la persona con consentimiento
        self.assertEqual(len({r["participante"] for r in rows}), 1)
        for personal in ("ana", "beto", "x.com", "Ana"):
            self.assertNotIn(personal, text.replace("participante", ""))
        self.assertEqual([r["valor"] for r in rows].count(""), 1)    # el N/A sale vacío, no 0
