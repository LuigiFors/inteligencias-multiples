
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

from diagnostico.models import Intelligence, Question


DATA = [
    (
        "linguistica",
        "Lingüística",
        "Uso y comprensión del lenguaje oral y escrito.",
        [
            "Cuando leo un texto, puedo identificar sus ideas principales y explicarlas con mis propias palabras.",
            "Puedo expresar una idea compleja de manera que otras personas la entiendan.",
            "Cuando escribo, organizo mis ideas para que tengan una secuencia clara.",
            "Recuerdo expresiones, frases o información que escucho en conversaciones.",
            "Puedo encontrar diferentes maneras de explicar algo cuando alguien no me comprende.",
            "Al leer, suelo relacionar la información con otros temas que conozco.",
            "Puedo argumentar mi opinión utilizando razones y ejemplos.",
            "Cuando cuento una experiencia, suelo incluir detalles para que los demás la comprendan.",
            "Identifico con facilidad errores de redacción, ortografía o uso de palabras.",
            "Puedo resumir una conversación, lectura o explicación sin perder sus puntos importantes.",
        ],
    ),
    (
        "logico-matematica",
        "Lógico-matemática",
        "Razonamiento lógico, identificación de patrones y resolución de problemas.",
        [
            "Cuando enfrento un problema, lo divido en pasos para encontrar una solución.",
            "Puedo identificar patrones en secuencias de números, figuras o acontecimientos.",
            "Antes de aceptar una afirmación, busco razones o evidencias que la respalden.",
            "Puedo comparar diferentes soluciones y elegir la que considero más conveniente.",
            "Cuando algo no funciona, pruebo distintas explicaciones para encontrar la causa.",
            "Me resulta posible interpretar información presentada en tablas o gráficas.",
            "Puedo detectar contradicciones o errores en un razonamiento.",
            "Utilizo operaciones matemáticas para resolver situaciones de la vida cotidiana.",
            "Cuando aprendo un procedimiento, intento comprender por qué funciona y no solo memorizarlo.",
            "Puedo establecer relaciones de causa y consecuencia entre diferentes hechos.",
        ],
    ),
    (
        "musical",
        "Musical",
        "Percepción, reconocimiento y organización de sonidos, ritmos y melodías.",
        [
            "Puedo reconocer una canción después de escuchar solamente una parte breve.",
            "Distingo cuando una canción cambia de ritmo o velocidad.",
            "Puedo reproducir con mi voz o con un instrumento una melodía que acabo de escuchar.",
            "Identifico diferencias entre sonidos de distintos instrumentos musicales.",
            "Puedo mantener el ritmo de una canción al aplaudir, golpear o moverme.",
            "Noto cuando una nota o un sonido no coincide con el resto de una melodía.",
            "Recuerdo melodías y puedo tararearlas después de un tiempo sin escucharlas.",
            "Puedo identificar cambios de intensidad, tono o ritmo en una pieza musical.",
            "Cuando escucho música, reconozco estructuras como repeticiones o cambios entre partes.",
            "He logrado aprender o reproducir ritmos y melodías mediante la práctica y la escucha.",
        ],
    ),
    (
        "corporal-cinestesica",
        "Corporal-cinestésica",
        "Coordinación, control del movimiento y aprendizaje mediante la acción física.",
        [
            "Puedo aprender una actividad física nueva practicando sus movimientos.",
            "Coordino mis movimientos para realizar actividades que requieren precisión.",
            "Puedo manipular herramientas u objetos pequeños con cuidado y control.",
            "Cuando realizo una tarea manual, ajusto mis movimientos según el resultado que obtengo.",
            "Puedo reproducir una secuencia de movimientos después de observarla.",
            "Tengo facilidad para realizar actividades que requieren coordinación entre manos y vista.",
            "Puedo utilizar movimientos o gestos para representar una idea o explicar algo.",
            "Adapto mis movimientos cuando una actividad física requiere mayor precisión o velocidad.",
            "Puedo mantener el control de mi cuerpo al realizar actividades que requieren equilibrio.",
            "Aprendo mejor ciertos procedimientos cuando puedo practicarlos directamente.",
        ],
    ),
    (
        "espacial",
        "Espacial",
        "Visualización, interpretación y transformación mental de imágenes y espacios.",
        [
            "Puedo imaginar cómo se verá un objeto si lo giro o cambio de posición.",
            "Puedo interpretar mapas, planos o diagramas para localizar lugares u objetos.",
            "Cuando observo un objeto, puedo identificar cómo se relacionan sus diferentes partes.",
            "Puedo imaginar cómo quedaría un espacio después de cambiar la ubicación de sus elementos.",
            "Recuerdo con facilidad la distribución de lugares que he visitado.",
            "Puedo reproducir un dibujo, diseño o figura después de observarlo.",
            "Comprendo instrucciones con mayor facilidad cuando incluyen diagramas o representaciones visuales.",
            "Puedo identificar diferencias de forma, tamaño o posición entre figuras similares.",
            "Al armar objetos o modelos, puedo anticipar cómo encajarán sus piezas.",
            "Puedo representar visualmente una idea mediante dibujos, esquemas o diagramas.",
        ],
    ),
    (
        "interpersonal",
        "Interpersonal",
        "Comprensión de otras personas, comunicación y colaboración.",
        [
            "Puedo reconocer cambios en el estado de ánimo de otras personas por su expresión o comportamiento.",
            "Escucho las opiniones de otras personas antes de responder durante una conversación.",
            "Puedo adaptar mi manera de comunicarme dependiendo de con quién estoy hablando.",
            "Cuando trabajo en equipo, identifico qué tareas puede realizar mejor cada integrante.",
            "Puedo colaborar con personas que tienen opiniones diferentes a las mías.",
            "Cuando surge un desacuerdo, intento comprender las razones de las partes involucradas.",
            "Puedo explicar una idea teniendo en cuenta lo que la otra persona necesita comprender.",
            "Suelo identificar cuándo alguien necesita apoyo, aunque no lo pida directamente.",
            "Puedo coordinarme con otras personas para alcanzar un objetivo compartido.",
            "Cuando alguien me cuenta un problema, intento comprender su perspectiva antes de aconsejarlo.",
        ],
    ),
    (
        "intrapersonal",
        "Intrapersonal",
        "Autoconocimiento, reconocimiento emocional y regulación personal.",
        [
            "Puedo identificar qué emociones estoy experimentando en diferentes situaciones.",
            "Reconozco las situaciones que suelen motivarme o desanimarme.",
            "Puedo identificar mis fortalezas y las habilidades que necesito mejorar.",
            "Cuando cometo un error, reflexiono sobre sus causas y lo que puedo aprender.",
            "Establezco objetivos personales y reviso si estoy avanzando hacia ellos.",
            "Puedo reconocer cuándo necesito descansar o cambiar mi forma de trabajar.",
            "Identifico cómo mis emociones influyen en algunas de mis decisiones.",
            "Puedo explicar las razones detrás de mis propias opiniones o decisiones.",
            "Cuando enfrento una dificultad, identifico qué recursos personales puedo utilizar para resolverla.",
            "Puedo reconocer qué condiciones me ayudan a concentrarme y trabajar mejor.",
        ],
    ),
    (
        "naturalista",
        "Naturalista",
        "Observación, clasificación y comprensión de los seres vivos y el entorno natural.",
        [
            "Puedo identificar diferencias entre especies de plantas o animales que observo.",
            "Reconozco características del entorno natural, como cambios en el clima o la vegetación.",
            "Puedo clasificar elementos naturales según sus características.",
            "Me doy cuenta cuando cambia el comportamiento de un animal o el estado de una planta.",
            "Puedo relacionar las condiciones del ambiente con la presencia de ciertos seres vivos.",
            "Identifico semejanzas y diferencias entre distintos ecosistemas.",
            "Cuando observo la naturaleza, suelo notar detalles que me ayudan a comprender lo que ocurre.",
            "Puedo reconocer algunas relaciones entre los seres vivos de un ecosistema.",
            "Identifico prácticas cotidianas que pueden afectar positiva o negativamente al medio ambiente.",
            "Investigo o busco información para comprender fenómenos relacionados con los seres vivos y la naturaleza.",
        ],
    ),
]


class Command(BaseCommand):
    help = "Carga 8 inteligencias, 80 preguntas y el grupo Estudiante."

    @transaction.atomic
    def handle(self, *args, **options):
        total_inteligencias = 0
        total_preguntas = 0

        for order, (code, name, desc, questions) in enumerate(DATA, start=1):

            intelligence, _ = Intelligence.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "description": desc,
                    "order": order,
                },
            )

            total_inteligencias += 1

            for question_order, question_text in enumerate(questions, start=1):
                Question.objects.update_or_create(
                    intelligence=intelligence,
                    order=question_order,
                    defaults={
                        "text": question_text,
                    },
                )

                total_preguntas += 1

        Group.objects.get_or_create(name="Estudiante")

        self.stdout.write(
            self.style.SUCCESS(
                f"Carga completada: {total_inteligencias} inteligencias "
                f"y {total_preguntas} preguntas procesadas."
            )
        )
