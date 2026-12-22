"""Carga 8 quizzes demostrativos (uno por inteligencia, 4 preguntas c/u). Seguro de repetir."""
from django.core.management.base import BaseCommand
from django.db import transaction

from diagnostico.models import Activity, ActivityChoice, ActivityQuestion, Intelligence

# (código de inteligencia, slug, título, instrucciones, [(pregunta, correcta, [3 incorrectas])])
DATA = [
    ("linguistica", "palabras-y-significados", "Palabras y significados",
     "Elige la opción correcta en cada pregunta sobre lenguaje.", [
        ("¿Cuál es un sinónimo de «efímero»?", "Pasajero", ["Duradero", "Enorme", "Antiguo"]),
        ("¿Cuál es un antónimo de «escaso»?", "Abundante", ["Limitado", "Raro", "Breve"]),
        ("Una metáfora es…", "una comparación implícita entre dos cosas, sin usar «como»",
         ["una comparación que usa la palabra «como»", "una exageración evidente",
          "la repetición de una palabra al inicio de varios versos"]),
        ("En «Los estudiantes entregaron el proyecto», ¿cuál es el sujeto?", "Los estudiantes",
         ["el proyecto", "entregaron", "entregaron el proyecto"]),
     ]),
    ("logico-matematica", "patrones-y-razonamiento", "Patrones y razonamiento",
     "Resuelve cada problema de lógica y patrones.", [
        ("Continúa la serie: 2, 4, 8, 16, …", "32", ["24", "30", "20"]),
        ("Todos los gatos son animales y Michi es un gato. Entonces…", "Michi es un animal",
         ["Michi no es un animal", "todos los animales son gatos", "Michi es el único gato"]),
        ("¿Cuánto es el 25 % de 80?", "20", ["25", "16", "32"]),
        ("Continúa la serie: 1, 1, 2, 3, 5, 8, …", "13", ["11", "12", "10"]),
     ]),
    ("musical", "ritmo-y-sonido", "Ritmo y sonido",
     "Responde preguntas básicas de teoría musical.", [
        ("¿Cuántas notas diferentes tiene la escala do-re-mi-fa-sol-la-si?", "7", ["5", "9", "12"]),
        ("El violín pertenece a la familia de…", "cuerdas", ["viento madera", "percusión", "viento metal"]),
        ("En música, «allegro» indica un tempo…", "rápido y animado", ["lento", "muy suave", "muy fuerte"]),
        ("En un compás de 4/4, ¿cuántos tiempos tiene cada compás?", "4", ["2", "3", "6"]),
     ]),
    ("corporal-cinestesica", "cuerpo-y-movimiento", "Cuerpo y movimiento",
     "Preguntas sobre el cuerpo, el movimiento y la actividad física.", [
        ("¿Qué músculo se contrae principalmente para doblar el codo?", "Bíceps", ["Tríceps", "Deltoides", "Cuádriceps"]),
        ("Antes de un ejercicio intenso conviene…", "calentar con movimientos suaves",
         ["empezar directamente al máximo esfuerzo", "quedarse completamente quieto",
          "comer una comida abundante justo antes"]),
        ("La coordinación ojo-mano se usa especialmente al…", "atrapar una pelota",
         ["dormir", "escuchar música sentado", "leer en voz baja"]),
        ("Durante el ejercicio aeróbico, la frecuencia cardiaca normalmente…", "aumenta",
         ["disminuye", "se detiene", "se mantiene igual siempre"]),
     ]),
    ("espacial", "mapas-y-formas", "Mapas y formas",
     "Imagina, gira y ubica: preguntas de orientación y geometría.", [
        ("¿Cuántas caras tiene un cubo?", "6", ["4", "8", "12"]),
        ("En un mapa, la rosa de los vientos sirve para…", "indicar la orientación (puntos cardinales)",
         ["indicar la escala", "indicar la altura del terreno", "indicar el tipo de clima"]),
        ("Si miras al norte y giras 90° a la derecha, ¿hacia dónde miras?", "Este", ["Oeste", "Sur", "Noroeste"]),
        ("¿Qué sólido se forma al girar un rectángulo alrededor de uno de sus lados?", "Cilindro",
         ["Cono", "Esfera", "Prisma"]),
     ]),
    ("interpersonal", "colaboracion-y-comunicacion", "Colaboración y comunicación",
     "Elige la opción que mejor describa una buena práctica con otras personas.", [
        ("Dos compañeros de equipo no están de acuerdo. ¿Qué ayuda más?",
         "Escuchar a cada uno y buscar un punto en común",
         ["Decidir sin preguntarles", "Ignorar el desacuerdo", "Elegir lo que diga el más popular"]),
        ("La escucha activa consiste en…", "prestar atención y confirmar lo que entendiste",
         ["interrumpir para dar tu opinión", "pensar tu respuesta mientras la otra persona habla",
          "revisar el celular mientras te hablan"]),
        ("Una retroalimentación constructiva…", "se enfoca en conductas concretas y propone mejoras",
         ["señala los defectos de la persona", "solo contiene elogios", "se da frente a todo el grupo para corregir"]),
        ("La empatía es…", "entender y reconocer lo que otra persona siente",
         ["estar de acuerdo con todo lo que dice", "dar consejos sin escuchar", "evitar hablar de emociones"]),
     ]),
    ("intrapersonal", "conocerme-mejor", "Conocerme mejor",
     "Preguntas sobre autoconocimiento y estrategias de aprendizaje.", [
        ("Una meta SMART es una meta…", "específica, medible y con fecha límite",
         ["vaga y sin fecha", "que depende solo de la suerte", "que solo se piensa y nunca se escribe"]),
        ("La metacognición es…", "pensar sobre cómo piensas y aprendes",
         ["memorizar sin comprender", "evaluar el trabajo de otras personas", "hacer varias tareas a la vez"]),
        ("Después de cometer un error en un examen, lo más útil para aprender es…",
         "analizar qué lo causó y qué cambiar",
         ["evitar pensar en ello", "culpar siempre a factores externos", "abandonar la materia"]),
        ("Reconocer que sientes ansiedad antes de una exposición sirve para…", "elegir una estrategia para manejarla",
         ["ocultarla a toda costa", "ignorarla hasta que desaparezca", "evitar presentar"]),
     ]),
    ("naturalista", "seres-vivos-y-entorno", "Seres vivos y entorno",
     "Preguntas sobre naturaleza, ecosistemas y medio ambiente.", [
        ("¿Cómo se llama el proceso con el que las plantas producen su alimento usando luz?", "Fotosíntesis",
         ["Respiración celular", "Digestión", "Fermentación"]),
        ("¿Cuál de estos animales es un mamífero?", "Delfín", ["Tiburón", "Atún", "Pulpo"]),
        ("Los descomponedores (hongos y bacterias) en un ecosistema…",
         "descomponen materia muerta y devuelven nutrientes al suelo",
         ["producen su alimento con luz solar", "cazan a otros animales", "polinizan las flores"]),
        ("¿Cuál es una fuente de energía renovable?", "Solar", ["Carbón", "Petróleo", "Gas natural"]),
     ]),
]


class Command(BaseCommand):
    help = "Carga quizzes demostrativos (8 actividades)."

    @transaction.atomic
    def handle(self, *args, **options):
        n_act = n_q = 0
        for code, slug, title, instructions, questions in DATA:
            intel = Intelligence.objects.get(code=code)  # requiere haber corrido seed_diagnostico
            activity, _ = Activity.objects.update_or_create(
                slug=slug, defaults={"title": title, "instructions": instructions, "intelligence": intel})
            n_act += 1
            for order, (text, correct, wrong) in enumerate(questions, start=1):
                q, _ = ActivityQuestion.objects.update_or_create(activity=activity, order=order, defaults={"text": text})
                options = list(wrong)
                options.insert(order % 4, correct)   # la correcta no siempre queda en la misma posición
                existing = {c.order: c for c in q.choices.all()}
                for i, t in enumerate(options, start=1):
                    is_correct = (t == correct)
                    if i in existing:
                        choice = existing[i]
                        if choice.text != t or choice.is_correct != is_correct:
                            choice.text = t
                            choice.is_correct = is_correct
                            choice.save(update_fields=["text", "is_correct"])
                    else:
                        ActivityChoice.objects.create(question=q, text=t, is_correct=is_correct, order=i)
                for extra_order, choice in existing.items():
                    if extra_order > len(options) and not choice.activityattemptanswer_set.exists():
                        choice.delete()
                n_q += 1
        self.stdout.write(self.style.SUCCESS(f"Listo: {n_act} actividades, {n_q} preguntas."))
