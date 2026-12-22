import re

from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse

from .models import AuditLog, Intelligence, UserConsent
from .roles import ROLE_CONTENT_ADMIN, ROLE_STUDENT, ROLE_SYSTEM_ADMIN
from .tests import Base


class RolesBase(Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        call_command("setup_roles", verbosity=0)
        cls.student_group = Group.objects.get(name=ROLE_STUDENT)
        cls.content_group = Group.objects.get(name=ROLE_CONTENT_ADMIN)
        cls.system_group = Group.objects.get(name=ROLE_SYSTEM_ADMIN)

        cls.user.groups.add(cls.student_group)

        cls.content_admin = User.objects.create_user(
            "editor", "editor@x.com", "Passw0rd!xyz", is_staff=True,
        )
        cls.content_admin.groups.add(cls.content_group)

        cls.system_admin = User.objects.create_user(
            "sysadmin", "sys@x.com", "Passw0rd!xyz", is_staff=True,
        )
        cls.system_admin.groups.add(cls.system_group)

        cls.superuser = User.objects.create_superuser("super", "super@x.com", "Passw0rd!xyz")


class RolesAndSEG03Tests(RolesBase):

    def test_setup_roles_crea_los_tres_grupos_y_es_idempotente(self):
        call_command("setup_roles", verbosity=0)
        self.assertTrue(Group.objects.filter(name=ROLE_STUDENT).exists())
        self.assertTrue(Group.objects.filter(name=ROLE_CONTENT_ADMIN).exists())
        self.assertTrue(Group.objects.filter(name=ROLE_SYSTEM_ADMIN).exists())
        self.assertEqual(self.student_group.permissions.count(), 0)
        self.assertTrue(self.content_admin.has_perm("diagnostico.change_question"))
        self.assertFalse(self.content_admin.has_perm("diagnostico.view_auditlog"))
        self.assertTrue(self.system_admin.has_perm("diagnostico.view_auditlog"))
        self.assertTrue(self.system_admin.has_perm("auth.change_user"))

    def test_SEG03_estudiante_no_entra_al_administrador(self):
        c = Client()
        c.force_login(self.user)
        admin_urls = [
            "/admin/",
            "/admin/diagnostico/question/",
            "/admin/diagnostico/activity/",
            "/admin/diagnostico/auditlog/",
            "/admin/auth/user/",
        ]
        for url in admin_urls:
            r = c.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/admin/login/", r["Location"])

    def test_admin_contenido_gestiona_contenido_sin_ver_usuarios_auditoria_ni_datos_personales(self):
        c = Client()
        c.force_login(self.content_admin)
        for allowed in ("/admin/diagnostico/intelligence/", "/admin/diagnostico/question/", "/admin/diagnostico/activity/"):
            self.assertEqual(c.get(allowed).status_code, 200, allowed)
        for forbidden in (
            "/admin/auth/user/",
            "/admin/auth/group/",
            "/admin/diagnostico/auditlog/",
            "/admin/diagnostico/assessment/",
            "/admin/diagnostico/userconsent/",
            "/admin/diagnostico/activityattempt/",
        ):
            self.assertEqual(c.get(forbidden).status_code, 403, forbidden)

    def test_admin_sistema_gestiona_usuarios_y_ve_auditoria_solo_lectura(self):
        c = Client()
        c.force_login(self.system_admin)
        for allowed in ("/admin/auth/user/", "/admin/auth/group/", "/admin/diagnostico/auditlog/"):
            self.assertEqual(c.get(allowed).status_code, 200, allowed)
        self.assertEqual(c.get("/admin/diagnostico/auditlog/add/").status_code, 403)
        for forbidden in (
            "/admin/diagnostico/assessment/",
            "/admin/diagnostico/userconsent/",
            "/admin/diagnostico/activityattempt/",
            "/admin/diagnostico/question/",
        ):
            self.assertEqual(c.get(forbidden).status_code, 403, forbidden)

    def test_admin_sistema_no_puede_editar_superusuario_ni_escalar_privilegios(self):
        c = Client()
        c.force_login(self.system_admin)
        # No puede abrir el cambio de un superusuario
        r_su = c.post(f"/admin/auth/user/{self.superuser.pk}/change/", {"username": "super"})
        self.assertEqual(r_su.status_code, 403)
        # Al editar un usuario normal, is_superuser se ignora (readonly)
        r_edit = c.post(f"/admin/auth/user/{self.other.pk}/change/", {
            "username": self.other.username,
            "first_name": "Beto",
            "last_name": "",
            "email": self.other.email,
            "is_active": "on",
            "is_staff": "on",
            "is_superuser": "on",
            "groups": [self.content_group.pk],
            "date_joined_0": "2026-01-01",
            "date_joined_1": "00:00:00",
        })
        self.assertEqual(r_edit.status_code, 302)
        self.other.refresh_from_db()
        self.assertFalse(self.other.is_superuser)
        self.assertTrue(self.other.groups.filter(name=ROLE_CONTENT_ADMIN).exists())


class AuditLogTests(RolesBase):
    def test_admin_creacion_y_edicion_de_pregunta_genera_auditoria(self):
        c = Client()
        c.force_login(self.content_admin)
        intel = Intelligence.objects.first()
        r = c.post("/admin/diagnostico/question/add/", {
            "intelligence": intel.pk,
            "text": "Pregunta auditada de prueba",
            "order": 99,
            "active": "",
            "version": 2,
        })
        self.assertEqual(r.status_code, 302)
        log = AuditLog.objects.filter(action=AuditLog.Action.CREATE, target_model="diagnostico.Question").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.content_admin)
        self.assertEqual(log.actor_username, "editor")

    def test_cambio_de_rol_en_admin_registra_role_change_sin_secretos(self):
        c = Client()
        c.force_login(self.system_admin)
        r = c.post(f"/admin/auth/user/{self.other.pk}/change/", {
            "username": self.other.username,
            "first_name": "Beto",
            "last_name": "",
            "email": self.other.email,
            "is_active": "on",
            "is_staff": "on",
            "groups": [self.content_group.pk],
            "date_joined_0": "2026-01-01",
            "date_joined_1": "00:00:00",
        })
        self.assertEqual(r.status_code, 302)
        log = AuditLog.objects.filter(action=AuditLog.Action.ROLE_CHANGE, target_model="auth.User").first()
        self.assertIsNotNone(log)
        self.assertEqual(log.actor, self.system_admin)
        self.assertEqual(log.target_id, str(self.other.pk))
        self.assertNotIn("Passw0rd!xyz", log.details)
        self.assertNotIn("pbkdf2_", log.details)

    def test_exportar_investigacion_registra_auditoria_sin_datos_personales(self):
        from django.utils import timezone
        UserConsent.objects.create(user=self.user, privacy_accepted_at=timezone.now(), research_consent=True)
        call_command("exportar_investigacion", verbosity=0)
        log = AuditLog.objects.filter(action=AuditLog.Action.EXPORT).first()
        self.assertIsNotNone(log)
        self.assertNotIn("ana@x.com", log.details)


class SecurityHardeningTests(Base):
    def setUp(self):
        super().setUp()
        cache.clear()

    def tearDown(self):
        cache.clear()
        super().tearDown()

    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_LOCKOUT_SECONDS=600)
    def test_limite_de_intentos_de_login_bloquea_con_429_y_registra_auditoria_sin_password(self):
        secret_attempt = "ClaveSuperSecretaErronea!99"
        url = reverse("login")
        for _ in range(3):
            r = self.client.post(url, {"username": "ana", "password": secret_attempt})
            self.assertEqual(r.status_code, 200)

        # Al cuarto intento, incluso con la clave correcta, responde 429
        blocked = self.client.post(url, {"username": "ana", "password": "Passw0rd!xyz"})
        self.assertEqual(blocked.status_code, 429)
        self.assertContains(blocked, "Demasiados intentos fallidos", status_code=429)

        # Se registraron fallos y bloqueo en AuditLog sin almacenar contraseñas
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.LOGIN_FAILED).count(), 3)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.LOGIN_LOCKED).count(), 1)
        for log in AuditLog.objects.all():
            self.assertNotIn(secret_attempt, log.details)
            self.assertNotIn("Passw0rd!xyz", log.details)

        # Otra cuenta desde otra IP no queda bloqueada
        other_client = Client(REMOTE_ADDR="198.51.100.7")
        ok = other_client.post(url, {"username": "beto", "password": "Passw0rd!xyz"})
        self.assertRedirects(ok, reverse("diagnostico:intro"))

    @override_settings(LOGIN_MAX_ATTEMPTS=3, LOGIN_LOCKOUT_SECONDS=600)
    def test_login_exitoso_reinicia_contador_de_fallos(self):
        url = reverse("login")
        for _ in range(2):
            self.client.post(url, {"username": "ana", "password": "mal"})
        ok = self.client.post(url, {"username": "ana", "password": "Passw0rd!xyz"})
        self.assertRedirects(ok, reverse("diagnostico:intro"))
        self.client.post(reverse("logout"))
        # Después de éxito vuelve a tener sus intentos completos
        r = self.client.post(url, {"username": "ana", "password": "mal"})
        self.assertEqual(r.status_code, 200)

    def test_flujo_completo_de_recuperacion_de_contrasena(self):
        r_form = self.client.get(reverse("password_reset"))
        self.assertEqual(r_form.status_code, 200)

        r_post = self.client.post(reverse("password_reset"), {"email": "ana@x.com"})
        self.assertRedirects(r_post, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Recuperación de contraseña", mail.outbox[0].subject)

        # Auditoría registrada sin exponer el correo ni el token
        log = AuditLog.objects.filter(action=AuditLog.Action.PASSWORD_RESET).first()
        self.assertIsNotNone(log)
        self.assertNotIn("ana@x.com", log.details)

        # Extraer enlace del correo y completar el restablecimiento
        match = re.search(r"(/cuenta/recuperar/[^\s]+)", mail.outbox[0].body)
        self.assertIsNotNone(match)
        reset_path = match.group(1)

        r_confirm_get = self.client.get(reset_path, follow=True)
        self.assertEqual(r_confirm_get.status_code, 200)
        confirm_url = r_confirm_get.redirect_chain[-1][0]

        r_confirm_post = self.client.post(confirm_url, {
            "new_password1": "Nu3vaClave!Segura2026",
            "new_password2": "Nu3vaClave!Segura2026",
        })
        self.assertRedirects(r_confirm_post, reverse("password_reset_complete"))

        # Ahora puede iniciar sesión con la contraseña nueva
        r_login = self.client.post(reverse("login"), {"username": "ana", "password": "Nu3vaClave!Segura2026"})
        self.assertRedirects(r_login, reverse("diagnostico:intro"))
