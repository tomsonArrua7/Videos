"""Formato devlog: tráiler vertical de un juego, narrado con tu voz.

Nada de dibujitos ni píldoras: el juego a pantalla completa, cortes secos, tipografía sobria
y el sonido sincronizado con lo que pasa en pantalla. Cada devlog vive en src/episodios/dlNN.py
y solo declara datos (guion, tomas, paleta y momentos de sonido de cada clip).

    python hacer_video.py dl01                          # voz (tu grabación) + audio + video
    cd src && python devlog.py dl01 --previa 1 4.5 12   # cuadros sueltos en build/dl01/previa

Tipos de bloque ("tipo"):
  negro    pantalla negra con el texto grande al centro (para el gancho).
  toma     un clip a pantalla completa. "toma": {"clip", "en", "palabra"}: el segundo `en` del clip
           cae justo cuando decís `palabra` (así el corte queda sincronizado con tu voz).
  titulo   la toma se oscurece y entra el nombre del juego cuando decís "titulo_palabra".
  cierre   la toma y, en el segundo "tarjeta_desde" del clip, la tarjeta final.
"""
import os
import subprocess
import sys
from functools import lru_cache
from multiprocessing import Pool

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import sonido as S
from episodio import BUILD, EP, RAIZ, SALIDA_PORTADA, SALIDA_VIDEO, argumentos
from tiempos import Linea, _norm

W, H, FPS, SR = 1080, 1920, 30, 44100
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
PAL = {"fondo": (8, 8, 24), "texto": (245, 246, 255), **getattr(EP, "PALETA", {})}
ACENTO = PAL.get("acento", (0, 245, 212))
L = Linea()
POR_ID = {b["id"]: b for b in L.bloques}
DATOS = {b["id"]: b for b in EP.BLOQUES}


# ================================================================== tipografía
@lru_cache(None)
def fuente(peso, tam):
    if peso == "pixel":
        return ImageFont.truetype(os.path.join(RAIZ, "assets", "fonts", "PressStart2P-Regular.ttf"), tam)
    f = ImageFont.truetype(os.path.join(RAIZ, "assets", "fonts", "Montserrat-Variable.ttf"), tam)
    f.set_variation_by_name(peso)
    return f


def ancho(txt, f, tracking=0):
    return f.getlength(txt) + tracking * max(0, len(txt) - 1)


def escribir(d, xy, txt, f, color, tracking=0):
    """Texto con espaciado entre letras (tracking), desde la esquina de arriba a la izquierda."""
    x, y = xy
    for ch in txt:
        d.text((x, y), ch, font=f, fill=color)
        x += f.getlength(ch) + tracking


def con_brillo(im, radio, color, fuerza=1.0):
    """Le suma un halo (glow) a una capa RGBA."""
    halo = Image.new("RGBA", im.size, color + (0,))
    halo.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(radio))
                  .point(lambda v: min(255, int(v * 1.6 * fuerza))))
    halo.alpha_composite(im)
    return halo


# ================================================================== clips
class Clip:
    """Todos los cuadros del clip a 1080x1920 en JPG (y una copia chica desenfocada)."""

    def __init__(self, ruta):
        self.ruta = os.path.join(RAIZ, ruta)
        if not os.path.exists(self.ruta):
            sys.exit(f"No encuentro el clip '{ruta}'.")
        clave = f"{os.path.splitext(os.path.basename(ruta))[0]}_{int(os.path.getmtime(self.ruta))}"
        self.carpeta = os.path.join(BUILD, "clips", clave)

    def extraer(self):
        listo = os.path.join(self.carpeta, "listo")
        if not os.path.exists(listo):
            os.makedirs(self.carpeta, exist_ok=True)
            filtro = (f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                      f"split=2[a][b];[b]scale={W // 4}:{H // 4},boxblur=6:2[c]")
            subprocess.run([FFMPEG, "-y", "-v", "error", "-i", self.ruta, "-filter_complex", filtro,
                            "-map", "[a]", "-q:v", "2", os.path.join(self.carpeta, "m_%05d.jpg"),
                            "-map", "[c]", "-q:v", "3", os.path.join(self.carpeta, "b_%05d.jpg")], check=True)
            open(listo, "w").close()
        self.n = len([f for f in os.listdir(self.carpeta) if f.startswith("m_")])
        return self

    def _i(self, tc):
        return min(self.n, max(1, int(round(tc * FPS)) + 1))

    def cuadro(self, tc):
        return Image.open(os.path.join(self.carpeta, f"m_{self._i(tc):05d}.jpg")).convert("RGB")

    def borroso(self, tc):
        return Image.open(os.path.join(self.carpeta, f"b_{self._i(tc):05d}.jpg")).convert("RGB").resize(
            (W, H), Image.BILINEAR)


CLIPS = {}


def clip(nombre):
    if nombre not in CLIPS:
        CLIPS[nombre] = Clip(EP.CLIPS[nombre]).extraer()
    return CLIPS[nombre]


def palabra_abs(bid, palabra):
    b = POR_ID[bid]
    for w in b["palabras"]:
        if _norm(w["w"]) == _norm(palabra):
            return b["inicio"] + w["t"]
    raise KeyError(f"'{palabra}' no aparece en el bloque '{bid}'")


def desfase(bid):
    """Segundo del video en que empezaría el clip de la toma (segundo del clip = t - desfase)."""
    toma = DATOS[bid].get("toma")
    if not toma:
        return None
    ancla = palabra_abs(bid, toma["palabra"]) if toma.get("palabra") else POR_ID[bid]["escena_ini"]
    return ancla - toma["en"]


DESFASE = {b["id"]: desfase(b["id"]) for b in L.bloques}


def t_titulo():
    b = next(b for b in L.bloques if DATOS[b["id"]].get("tipo") == "titulo")
    return b["id"], palabra_abs(b["id"], DATOS[b["id"]].get("titulo_palabra", EP.JUEGO))


# ================================================================== tratamiento de imagen
@lru_cache(None)
def viñeta():
    y, x = np.mgrid[0:H, 0:W]
    r = np.sqrt(((x - W / 2) / (W * 0.62)) ** 2 + ((y - H / 2) / (H * 0.62)) ** 2)
    a = np.clip((r - 0.55) / 0.6, 0, 1) ** 1.6 * 200
    a = np.maximum(a, np.clip((y - H * 0.66) / (H * 0.34), 0, 1) * 170)   # más oscuro abajo, para los textos
    im = np.zeros((H, W, 4), np.uint8)
    im[..., :3] = PAL["fondo"]
    im[..., 3] = a.astype(np.uint8)
    return Image.fromarray(im, "RGBA")


@lru_cache(None)
def grano(k):
    g = np.random.default_rng(k).normal(0, 5, (H // 2, W // 2)).astype(np.int16)
    return np.repeat(np.repeat(g, 2, axis=0), 2, axis=1)


def tratar(im, t, empuje):
    """Empuje de cámara lento, viñeta y grano de película."""
    if empuje > 1.001:
        w, h = int(W * empuje), int(H * empuje)
        x0, y0 = (w - W) // 2, (h - H) // 2
        im = im.resize((w, h), Image.BILINEAR).crop((x0, y0, x0 + W, y0 + H))
    im = im.convert("RGBA")
    im.alpha_composite(viñeta())
    a = np.asarray(im.convert("RGB"), np.int16) + grano(int(t * 12) % 6)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def corte(im, dt):
    """Golpe en los primeros cuadros después de un corte: canales corridos y un destello."""
    if dt < 0 or dt > 0.12:
        return im
    k = 1 - dt / 0.12
    a = np.asarray(im.convert("RGB")).copy()
    s = int(14 * k)
    if s:
        a[:, s:, 0] = a[:, :-s, 0].copy()
        a[:, :-s, 2] = a[:, s:, 2].copy()
    return Image.fromarray(np.clip(a.astype(np.int16) + int(22 * k), 0, 255).astype(np.uint8))


def suave(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


# ================================================================== subtítulos
def _lineas(palabras, f, ancho_max=920):
    esp = f.getlength(" ")
    lineas, act, w = [], [], 0
    for p in palabras:
        a = f.getlength(p["w"])
        if act and w + esp + a > ancho_max:
            lineas.append(act)
            act, w = [], 0
        w += (esp if act else 0) + a
        act.append(p)
    if act:
        lineas.append(act)
    return lineas


def subtitulo(fr, t, bid, y_centro=1560, tam=60, peso="ExtraBold"):
    """La frase del bloque: cada palabra sube y se enciende cuando la decís."""
    b = POR_ID[bid]
    resaltar = {_norm(x): tuple(col) for x, col in DATOS[bid].get("resaltar", {}).items()}
    fin = b["escena_fin"] - 0.05
    if t >= fin or not b["palabras"]:
        return
    salida = 1 - suave((t - (fin - 0.2)) / 0.2)
    f = fuente(peso, tam)
    lineas = _lineas([{**w, "t": b["inicio"] + w["t"], "w": w["w"].upper()} for w in b["palabras"]], f)
    alto = tam * 1.28
    capa = Image.new("RGBA", (W, int(alto * len(lineas) + 80)), (0, 0, 0, 0))
    sombra = Image.new("RGBA", capa.size, (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(capa), ImageDraw.Draw(sombra)
    esp = f.getlength(" ")
    for i, linea in enumerate(lineas):
        x = (W - sum(f.getlength(p["w"]) for p in linea) - esp * (len(linea) - 1)) / 2
        for p in linea:
            u = suave((t - p["t"] + 0.04) / 0.16)
            if u > 0:
                a = int(255 * u * salida)
                yy = 40 + i * alto + 14 * (1 - u) ** 2
                d.text((x, yy), p["w"], font=f, fill=resaltar.get(_norm(p["w"]), PAL["texto"]) + (a,))
                ds.text((x, yy + 4), p["w"], font=f, fill=(0, 0, 0, int(a * 0.8)))
            x += f.getlength(p["w"]) + esp
    sombra = sombra.filter(ImageFilter.GaussianBlur(10))
    sombra.alpha_composite(capa)
    fr.alpha_composite(sombra, (0, int(y_centro - sombra.height / 2)))


# ================================================================== piezas
@lru_cache(None)
def titulo_juego(tam):
    f = fuente("pixel", tam)
    m = int(tam * 0.9)    # margen amplio para que el halo no se corte en un rectángulo
    im = Image.new("RGBA", (int(ancho(EP.JUEGO, f, tam * 0.12)) + 2 * m, tam + 2 * m), (0, 0, 0, 0))
    escribir(ImageDraw.Draw(im), (m, m), EP.JUEGO, f, ACENTO, tam * 0.12)
    return con_brillo(im, tam * 0.22, ACENTO, 0.9)


@lru_cache(None)
def etiqueta(txt, tam=28, color=None, peso="SemiBold", tracking=7):
    f = fuente(peso, tam)
    im = Image.new("RGBA", (int(ancho(txt, f, tracking)) + 8, int(tam * 1.5)), (0, 0, 0, 0))
    escribir(ImageDraw.Draw(im), (4, 2), txt, f, tuple(color or PAL["texto"]) + (255,), tracking)
    return im


def pegar(fr, im, cx, cy, alpha=1.0, escala=1.0):
    if alpha <= 0.01:
        return
    if abs(escala - 1) > 1e-3:
        im = im.resize((max(1, int(im.width * escala)), max(1, int(im.height * escala))), Image.BICUBIC)
    if alpha < 0.999:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    fr.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def anillo(fr, cx, cy, u, color, rmax=900, grosor=6):
    """Onda de sonar que se expande (u de 0 a 1)."""
    if not 0 <= u < 1:
        return
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    r = 40 + rmax * (1 - (1 - u) ** 3)
    ImageDraw.Draw(capa).ellipse([cx - r, cy - r, cx + r, cy + r], outline=tuple(color) + (int(230 * (1 - u) ** 1.5),),
                                 width=grosor)
    fr.alpha_composite(capa)


# ================================================================== escenas
def escena_negro(bid, t):
    fr = Image.new("RGBA", (W, H), PAL["fondo"] + (255,))
    subtitulo(fr, t, bid, y_centro=H / 2, tam=84, peso="Black")
    fin = POR_ID[bid]["escena_fin"]
    anillo(fr, W / 2, H / 2, (t - (fin - 0.55)) / 0.7, ACENTO, rmax=1300, grosor=4)
    return fr


def base_toma(bid, t, oscuro=0.0, borroso=False):
    c = clip(DATOS[bid]["toma"]["clip"])
    tc = t - DESFASE[bid]
    ini, fin = POR_ID[bid]["escena_ini"], POR_ID[bid]["escena_fin"]
    im = c.borroso(tc) if borroso else c.cuadro(tc)
    if oscuro:
        im = Image.blend(im, Image.new("RGB", (W, H), PAL["fondo"]), min(1.0, oscuro))
    im = corte(tratar(im, t, 1.0 + 0.05 * suave((t - ini) / max(0.1, fin - ini))), t - ini)
    return im.convert("RGBA")


def escena_toma(bid, t):
    fr = base_toma(bid, t)
    subtitulo(fr, t, bid)
    return fr


def escena_titulo(bid, t):
    d = DATOS[bid]
    golpe = t - t_titulo()[1]
    fr = base_toma(bid, t, oscuro=0.6 * suave(golpe / 0.3), borroso=golpe > 0.15)
    if golpe >= 0:
        pegar(fr, titulo_juego(200), W / 2, 820, alpha=suave(golpe / 0.08), escala=1.25 - 0.25 * suave(golpe / 0.25))
        anillo(fr, W / 2, 820, golpe / 1.4, ACENTO, rmax=1100)
        anillo(fr, W / 2, 820, (golpe - 0.35) / 1.4, ACENTO, rmax=1100, grosor=3)
        if d.get("titulo_sub"):
            pegar(fr, etiqueta(d["titulo_sub"], 28, tracking=8), W / 2, 1010, alpha=suave((golpe - 0.4) / 0.4))
        if golpe < 0.12:
            fr = corte(fr, golpe).convert("RGBA")
    subtitulo(fr, t, bid)
    return fr


def escena_cierre(bid, t):
    d = DATOS[bid]
    tarjeta = t - (DESFASE[bid] + d["tarjeta_desde"])
    fr = base_toma(bid, t, oscuro=0.8 * suave(tarjeta / 0.6), borroso=tarjeta > 0.3)
    if tarjeta >= 0:
        pegar(fr, titulo_juego(120), W / 2, 700, alpha=suave(tarjeta / 0.6))
        for i, linea in enumerate(d.get("tarjeta", [])):
            txt, col = (linea, None) if isinstance(linea, str) else linea
            pegar(fr, etiqueta(txt, 30, color=col), W / 2, 860 + i * 64, alpha=suave((tarjeta - 0.25 - 0.15 * i) / 0.4))
    subtitulo(fr, t, bid)
    return fr


ESCENAS = {"negro": escena_negro, "toma": escena_toma, "titulo": escena_titulo, "cierre": escena_cierre}


def cuadro(t):
    b = L.escena_en(t)
    fr = ESCENAS[DATOS[b["id"]].get("tipo", "toma")](b["id"], t)
    for a in (1 - t / 0.25, (t - (L.duracion - 0.4)) / 0.4):   # entra desde negro y sale a negro
        if a > 0:
            fr.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * min(1, a)))))
    return fr.convert("RGB")


# ================================================================== sonido (todo sintetizado)
def ping(f=1450):
    """Sonar: un tono limpio con ecos que se alejan, más un golpe grave."""
    n = int(2.4 * SR)
    t = np.arange(n) / SR
    tono = np.sin(2 * np.pi * f * t) * np.exp(-t * 9) + 0.4 * np.sin(2 * np.pi * f * 1.5 * t) * np.exp(-t * 14)
    y = tono.copy()
    for k, (dt, g) in enumerate([(0.28, 0.45), (0.56, 0.25), (0.84, 0.13), (1.12, 0.07)]):
        i = int(dt * SR)
        y[i:] += g * S.filtro(tono[: n - i], "lowpass", 3000 - 500 * k)
    grave = np.sin(2 * np.pi * np.cumsum(90 * np.exp(-t * 6) + 40) / SR) * np.exp(-t * 5)
    return S.reverb(0.5 * y + 0.6 * grave, dur=2.0, caida=0.6, mezcla=0.35)


def gruñido(dur=1.4):
    t = np.arange(int(dur * SR)) / SR
    ruido = S.filtro(np.random.default_rng(5).standard_normal(len(t)), "bandpass", [70, 400])
    return np.tanh(2 * ruido * (0.6 + 0.4 * np.sin(2 * np.pi * 13 * t))) * np.sin(np.pi * t / dur) * 0.6


def subida(dur=1.8):
    """Ruido que se abre y crece hasta el golpe del título."""
    t = np.arange(int(dur * SR)) / SR
    ruido = np.random.default_rng(9).standard_normal(len(t))
    graves = S.filtro(ruido, "bandpass", [200, 800])
    agudos = S.filtro(ruido, "bandpass", [2000, 7000])
    u = t / dur
    return (graves * (1 - u) + agudos * u) * u ** 2


def impacto():
    t = np.arange(int(2.5 * SR)) / SR
    sub = np.sin(2 * np.pi * np.cumsum(30 + 80 * np.exp(-t * 8)) / SR) * np.exp(-t * 1.6)
    cuerpo = S.filtro(np.random.default_rng(2).standard_normal(len(t)), "lowpass", 900) * np.exp(-t * 6)
    return S.reverb(np.tanh(1.5 * (sub + 0.5 * cuerpo)), dur=2.5, caida=0.9, mezcla=0.3)


def acorde_salida():
    t = np.arange(int(2.5 * SR)) / SR
    y = sum(np.sin(2 * np.pi * S.hz(m) * t) for m in (69, 73, 76, 81)) * np.exp(-t * 1.8)
    return S.reverb(y * 0.25, mezcla=0.4)


def _sierra(f, dur):
    t = np.arange(int(dur * SR)) / SR
    return S.filtro(2 * ((f * t) % 1) - 1, "lowpass", 900) * np.exp(-t * 4) * 0.5


def musica(dur, tt):
    """Drone oscuro que crece hasta el título; desde ahí entra el pulso de bajo y batería."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    base = 55.0
    drone = sum(np.sin(2 * np.pi * base * r * t + 0.3 * np.sin(2 * np.pi * 0.1 * t * r)) / (k + 1)
                for k, r in enumerate((1, 1.5, 2, 3)))
    drone = S.filtro(np.tanh(drone), "lowpass", 600) * (0.35 + 0.35 * np.clip(t / tt, 0, 1))
    pulso = np.zeros(n)
    beat = 60 / 120
    k, i = tt, 0
    while k < dur - 1:
        f = base * (1 if (i // 8) % 2 == 0 else 1.189)
        S.pegar(pulso, _sierra(f, beat / 2 * 0.9), k)
        if i % 2 == 0:
            S.pegar(pulso, S.bombo(0.4), k, 0.8)
        S.pegar(pulso, S.hihat(), k + beat / 4, 0.25)
        k, i = k + beat / 2, i + 1
    mezcla = drone + 0.5 * S.filtro(pulso, "lowpass", 2500)
    f_out = int(1.0 * SR)
    mezcla[-f_out:] *= np.linspace(1, 0, f_out) ** 2
    return mezcla


def audio():
    dur = L.duracion
    n = int(dur * SR)
    voz = np.zeros(n)
    for b in L.bloques:
        S.pegar(voz, S.leer_mp3(b["audio"]), b["inicio"])
    if np.max(np.abs(voz)) > 1e-4:
        voz = S.procesar_voz(voz)

    tt = t_titulo()[1]
    mus = musica(dur, tt)
    fx = np.zeros(n)
    S.pegar(fx, subida(), tt - 1.8, 0.35)
    S.pegar(fx, impacto(), tt, 0.9)
    sonidos = {"pings": (ping, 0.5), "criaturas": (gruñido, 0.35), "salida": (acorde_salida, 0.5)}
    for b in L.bloques:
        d = DATOS[b["id"]]
        if b["escena_ini"] > 0.1:
            S.pegar(fx, S.whoosh(0.35, 200, 3000), b["escena_ini"] - 0.3, 0.12)
        if not d.get("toma"):
            continue
        for nombre, tiempos in getattr(EP, "SONIDOS", {}).get(d["toma"]["clip"], {}).items():
            hacer, gan = sonidos[nombre]
            for tc in tiempos:
                tv = tc + DESFASE[b["id"]]
                if b["escena_ini"] - 0.05 <= tv < b["escena_fin"] - 0.1:
                    S.pegar(fx, hacer(), tv, gan)

    ventana = int(0.12 * SR)
    env = np.convolve(np.abs(voz), np.ones(ventana) / ventana, mode="same")
    if np.any(env > 1e-4):
        env = np.clip(env / (np.percentile(env[env > 1e-4], 90) + 1e-9), 0, 1)
    duck = np.convolve(1 - 0.5 * env, np.ones(ventana) / ventana, mode="same")
    final = 0.95 * voz + 0.30 * mus / (np.max(np.abs(mus)) + 1e-9) * duck + fx * np.sqrt(duck)
    final = final / (np.max(np.abs(final)) + 1e-9) * 0.89
    crudo = os.path.join(BUILD, "audio_mezcla.wav")
    S.guardar(crudo, np.stack([final, final], axis=1))
    S.normalizar(crudo, os.path.join(BUILD, "audio_final.wav"))
    print("audio listo")


# ================================================================== exportación
def _render(i):
    return cuadro(i / FPS).tobytes()


def exportar():
    n = int(round(L.duracion * FPS))
    os.makedirs(os.path.dirname(SALIDA_VIDEO), exist_ok=True)
    cmd = [FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", os.path.join(BUILD, "audio_final.wav"), "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", SALIDA_VIDEO]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(os.cpu_count() or 2) as pool:
        for i, datos in enumerate(pool.imap(_render, range(n), chunksize=4)):
            proc.stdin.write(datos)
            if i % 90 == 0:
                print(f"  cuadro {i}/{n}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        sys.exit("ffmpeg falló al codificar el video")
    print("video listo:", SALIDA_VIDEO)


def portada():
    bid, tt = t_titulo()
    ESCENAS["titulo"](bid, tt + 0.9).convert("RGB").save(SALIDA_PORTADA)
    print("portada lista:", SALIDA_PORTADA)


for _nombre in EP.CLIPS:
    clip(_nombre)

if __name__ == "__main__":
    args = argumentos()
    if args and args[0] == "--previa":
        carpeta = os.path.join(BUILD, "previa")
        os.makedirs(carpeta, exist_ok=True)
        for x in args[1:]:
            ruta = os.path.join(carpeta, f"t{float(x):05.2f}.png")
            cuadro(float(x)).save(ruta)
            print(ruta)
    else:
        audio()
        exportar()
        portada()
