# Inteligencias Múltiples — Entrega 1 (login + diagnóstico + resultados)

## Arranque rápido (sin instalar PostgreSQL)
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_diagnostico   # carga 8 inteligencias y 80 preguntas
python manage.py check_instrumento  # verifica 10 preguntas activas por inteligencia
python manage.py createsuperuser    # para entrar a /admin/
python manage.py runserver
```
Abre http://127.0.0.1:8000/ → crea cuenta → haz el diagnóstico → resultados.

## Con PostgreSQL (como pide el documento)
Crea la base y exporta las variables de `.env.example`
(`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`). Si `DB_NAME` está definida, Django usa PostgreSQL; si no, SQLite.
Para Neon/Supabase agrega `DB_SSLMODE=require`.

## Pruebas
```bash
python manage.py test
```
Cubren registro/login, rutas protegidas, cálculo, rango fuera de 1–5 (SEG-01), resultados ajenos (SEG-02),
CSRF (SEG-05), restricciones de BD (DAT-01) y rollback de transacción (DAT-02).

## Cómo se calcula
10 preguntas por inteligencia, con respuestas de 1 a 5 y un mínimo de 5 respuestas aplicables por área.
Las respuestas "No he tenido oportunidad" se excluyen del cálculo. Porcentaje =
(suma de respuestas aplicables − cantidad de respuestas aplicables) /
(cantidad de respuestas aplicables × 4) × 100.

## Estructura
- `diagnostico/models.py` modelos y restricciones (CHECK, UNIQUE, FK)
- `diagnostico/services.py` validación, cálculo y guardado atómico
- `diagnostico/views.py` registro, test, resultados, historial
- `diagnostico/management/commands/seed_diagnostico.py` preguntas
