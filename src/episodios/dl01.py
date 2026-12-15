"""Devlog 1: ECO, el juego que se ve con la voz (prototipo web).

Tráiler vertical de ~30 s con el clip del prototipo. Todo el texto es lo que Tom dice:
se graba de corrido como grabaciones/dl01.m4a y los cortes se acomodan solos a su voz.
"""
SLUG = "eco"
DURACION = 29.0
GRABACION = "grabaciones/dl01"
VOZ = "es-AR-TomasNeural"           # solo si no hay grabación y hay internet
VOZ_PAUSA = 0.35
JUEGO = "ECO"
PALETA = {"fondo": (8, 8, 24), "acento": (0, 245, 212)}    # los colores del propio juego
TURQUESA, AMARILLO, CORAL = (0, 245, 212), (255, 214, 10), (255, 79, 109)

CLIPS = {"nivel3": "clips/eco/nivel3.mp4"}
# Segundos de cada clip donde pasa algo que suena (medidos en el clip: la onda arranca, despiertan, salida)
SONIDOS = {"nivel3": {"pings": [2.1, 5.7, 10.3, 12.7, 14.9, 17.5, 20.1], "criaturas": [6.0, 12.4],
                      "salida": [21.1]}}

BLOQUES = [
    {"id": "gancho", "tipo": "negro", "texto": "Este nivel es invisible.", "pausa_despues": 0.3,
     "resaltar": {"invisible": TURQUESA}},
    {"id": "grito", "texto": "Solo lo ves cuando gritás.",
     "toma": {"clip": "nivel3", "en": 2.1, "palabra": "gritás"}, "resaltar": {"gritás": AMARILLO}},
    {"id": "sonar", "texto": "Tu voz manda una onda, como un sonar, y las paredes se prenden un segundo.",
     "toma": {"clip": "nivel3", "en": 10.3, "palabra": "onda"}, "resaltar": {"sonar": TURQUESA}},
    {"id": "criaturas", "texto": "Pero ojo: ahí adentro hay cosas que también te escuchan.",
     "toma": {"clip": "nivel3", "en": 5.7, "palabra": "cosas"}, "resaltar": {"escuchan": CORAL}},
    {"id": "titulo", "tipo": "titulo", "texto": "Se llama Eco.", "titulo_palabra": "Eco",
     "titulo_sub": "UN JUEGO QUE SE JUEGA CON LA VOZ", "pausa_despues": 1.6, "toma": {"clip": "nivel3", "en": 14.9, "palabra": "Eco"}},
    {"id": "publico", "texto": "Lo estoy haciendo en público, y ya lo podés probar.",
     "toma": {"clip": "nivel3", "en": 15.6, "palabra": "público"}, "resaltar": {"probar": AMARILLO}},
    {"id": "cierre", "tipo": "cierre", "texto": "Seguime para ver cómo sigue.",
     "toma": {"clip": "nivel3", "en": 21.1, "palabra": "ver"}, "tarjeta_desde": 21.6,
     "tarjeta": ["DEVLOG #01", ("PROBALO GRATIS · LINK EN LA BIO", AMARILLO)]},
]
