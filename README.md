# Plataforma de Inteligencias Múltiples

Aplicación web educativa en Django para el diagnóstico orientativo de inteligencias múltiples, actividades prácticas (quizzes), recomendaciones y seguimiento de progreso.

> El diagnóstico refleja la autopercepción del usuario y tiene carácter orientativo; no es una prueba psicológica ni afirma validez psicométrica.

## Arranque rápido (SQLite en local)
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_diagnostico   # 8 inteligencias, 80 preguntas y los 3 roles
python manage.py seed_actividades   # 8 quizzes demostrativos (32 preguntas)
python manage.py setup_roles        # sincroniza permisos de roles (idempotente)
python manage.py check_instrumento  # verifica 10 preguntas activas por inteligencia
python manage.py createsuperuser    # para entrar a /admin/
python manage.py runserver
```
Abre `http://127.0.0.1:8000/` → crea cuenta → responde el diagnóstico → consulta resultados, actividades y progreso.

## Con PostgreSQL
Crea la base de datos y define las variables indicadas en `.env.example` (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`).
- Si `DB_NAME` está definida, Django usa PostgreSQL; si no, usa SQLite.
- Para servicios en la nube (Neon/Supabase) agrega `DB_SSLMODE=require`.
- En producción (`DJANGO_DEBUG=0`) es obligatorio definir una `DJANGO_SECRET_KEY` aleatoria y segura.

## Roles y seguridad (RF-01, RF-08, RNF-01)
- **Estudiante**: asignado automáticamente al registrarse; solo accede a sus propios diagnósticos, intentos y progreso. Bloqueado en `/admin/`.
- **Administrador de contenido**: gestiona inteligencias, preguntas y actividades en `/admin/`, sin acceso a usuarios, auditoría ni datos personales.
- **Administrador del sistema**: gestiona cuentas y roles (sin escalación a superusuario) y consulta la bitácora de auditoría (`AuditLog`) en modo solo lectura.
- **Protección de acceso**: límite de intentos fallidos en `/cuenta/entrar/` (HTTP 429 con bloqueo temporal), recuperación de contraseña en `/cuenta/recuperar/`, CSRF, restricciones de base de datos y configuración endurecida para `python manage.py check --deploy`.

## Rutas principales
- `/cuenta/registro/`, `/cuenta/entrar/`, `/cuenta/recuperar/` — cuentas y acceso
- `/diagnostico/`, `/diagnostico/iniciar/`, `/diagnostico/resultado/`, `/diagnostico/historial/` — diagnóstico orientativo
- `/diagnostico/privacidad/` — aviso de privacidad
- `/actividades/`, `/actividades/<slug>/` — catálogo y quizzes demostrativos
- `/progreso/`, `/api/v1/progreso/` — gráficas de evolución y API JSON del usuario autenticado
- `/admin/` — administración según rol y bitácora `AuditLog`

## Comandos útiles
- `python manage.py check_instrumento` — valida 10 preguntas activas por inteligencia
- `python manage.py setup_roles` — crea/sincroniza los 3 grupos y sus permisos
- `python manage.py exportar_investigacion [--salida archivo.csv]` — exporta respuestas anonimizadas solo de usuarios con consentimiento de investigación y registra el evento en `AuditLog`

## Pruebas y verificación
```bash
python manage.py test
DJANGO_DEBUG=0 DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')" python manage.py check --deploy
```
Las pruebas cubren registro/login, roles y `SEG-03`, auditoría (`RF-08`), límite de intentos y recuperación de contraseña, cálculo e integridad del instrumento, quizzes, recomendaciones, API de progreso, `SEG-01`, `SEG-02`, `SEG-04`, `SEG-05`, `DAT-01`, `DAT-02` y privacidad.

## Cómo se calcula el diagnóstico
10 afirmaciones por inteligencia en escala 1–5 más «No he tenido oportunidad» (`NULL`, excluida del cálculo). Se requieren al menos 5 respuestas válidas por área:
`promedio P = suma / respuestas_válidas` y `índice S = (P − 1) / 4 × 100`.

## Estructura
- `config/settings.py`, `config/urls.py` — configuración por entorno, seguridad y rutas raíz
- `diagnostico/models.py` — modelos, restricciones (`CHECK`, `UNIQUE`, `FK`) y `AuditLog`
- `diagnostico/services.py` — validación, cálculo, recomendaciones e intentos
- `diagnostico/roles.py`, `diagnostico/audit.py` — roles/permisos y registro de auditoría
- `diagnostico/admin.py` — administración por rol con auditoría automática
- `diagnostico/views.py` — cuentas, diagnóstico, actividades, progreso y API
- `diagnostico/management/commands/` — semillas, verificación, roles y exportación anonimizada
