# Devlog #1: ECO (tráiler vertical con tu voz)

Tráiler de 29 s del prototipo de **Eco** (el nivel invisible que se revela con la voz).
El juego va a pantalla completa, con cortes secos, tipografía sobria (Montserrat + Press Start 2P,
la misma del juego) y sonido sincronizado con lo que pasa: cada onda del sonar suena con ecos,
las criaturas gruñen, el título entra con un golpe y la música crece hasta ahí.

Esta versión todavía **no tiene voz**: los subtítulos van con tiempos estimados. Cuando grabes el
guion, los cortes se acomodan solos a tu voz (cada toma está anclada a una palabra).

## Guion para grabar

Leelo de corrido, tranquilo y cerca del celular, con una pausa entre frases.
Si te trabás, repetí la frase entera: se queda con la última toma.

1. Este nivel es invisible.
2. Solo lo ves cuando gritás.
3. Tu voz manda una onda, como un sonar, y las paredes se prenden un segundo.
4. Pero ojo: ahí adentro hay cosas que también te escuchan.
5. Se llama Eco.
6. Lo estoy haciendo en público, y ya lo podés probar.
7. Seguime para ver cómo sigue.

Guardalo como `grabaciones/dl01.m4a` y corré `python hacer_video.py dl01`.

## Qué palabra manda cada corte

| Frase | Se ve | Anclado a |
|---|---|---|
| 1 | Pantalla negra, el texto solo | (una onda anticipa el corte) |
| 2 | La primera onda revela el laberinto | "gritás" |
| 3 | La onda más grande recorre todo el nivel | "onda" |
| 4 | Las criaturas coral se despiertan | "cosas" |
| 5 | El nombre ECO con dos ondas de sonar | "Eco" |
| 6 | El jugador avanza hacia la salida | "público" |
| 7 | Llega a la salida y entra la tarjeta final | "ver" |

## Supuestos para revisar

- "Probalo gratis · link en la bio": supone que Eco va a estar publicado con link en tu perfil.
- "Devlog #01" y la frase "lo estoy haciendo en público": el tono de la serie.

## Cómo se genera

```bash
python hacer_video.py dl01                     # con tu grabación
VOZ_MAQUETA=1 python hacer_video.py dl01       # sin voz, para ver el montaje
cd src && python devlog.py dl01 --previa 3 12  # cuadros sueltos
```

## Texto para publicar (borrador)

> Hice un nivel que no se ve. Solo aparece cuando gritás. 🔊 Devlog #1 de Eco, un juego que se juega con la voz.
> #gamedev #indiedev #devlog #videojuegos
