"""Personaje narrador de los devlogs: un dibujo que habla con tu voz.

Por ahora el personaje es una sola imagen (PNG transparente). Se anima con la voz:
  · cuando hablás se estira y rebota un poco, más cuanto más fuerte hablás;
  · en silencio respira y se balancea;
  · entra a cuadro desde abajo con un salto y puede inclinarse hacia lo que señala.
Cuando estén las capas (bocas, ojos, expresiones) se suman en `Narrador.capas` y la boca
pasa a elegirse por el volumen de cada momento.

Prueba rápida (personaje + un tramo de una grabación tuya):
    cd src && python narrador.py ../grabaciones/ep09.m4a 0 9   # -> output/prueba_narrador.mp4
"""
import math
import os
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS, SR = 30, 44100


def envolvente_voz(x, sr=SR, fps=FPS):
    """Nivel de la voz (0 a 1) en cada cuadro, con ataque rápido y caída suave."""
    h = sr // fps
    n = len(x) // h
    rms = np.sqrt(np.mean(x[: n * h].reshape(n, h) ** 2, axis=1))
    ref = np.percentile(rms[rms > 1e-4], 95) if np.any(rms > 1e-4) else 1.0
    v = np.clip(rms / (ref + 1e-9), 0, 1)
    v = np.where(v < 0.12, 0, v)            # el ruido de fondo no mueve al personaje
    out, act = np.zeros(n), 0.0
    for i, x_ in enumerate(v):
        act = x_ if x_ > act else act * 0.72
        out[i] = act
    return out


class Narrador:
    def __init__(self, ruta, alto=900):
        im = Image.open(ruta).convert("RGBA")
        im = im.crop(im.getchannel("A").getbbox())
        k = alto / im.height
        self.im = im.resize((int(im.width * k), alto), Image.LANCZOS)
        a = self.im.getchannel("A").filter(ImageFilter.GaussianBlur(18))
        self.sombra = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        self.sombra.putalpha(a.point(lambda v: int(v * 0.55)))
        self.capas = {}

    def dibujar(self, fr, t, voz, x, y, entra=0.0, inclina=0.0):
        """Dibuja al personaje con los pies en (x, y). `voz` = nivel de 0 a 1 en este cuadro."""
        u = (t - entra) / 0.45
        if u <= 0:
            return
        salto = 0.0 if u >= 1 else (1 - u) ** 2 * 420 - math.sin(math.pi * min(1, u)) * 60
        respira = math.sin(t * 2.4) * 0.012
        estira = 1 + respira + 0.055 * voz
        ancho = 1 - 0.5 * (estira - 1)
        rebote = -18 * voz - 4 * math.sin(t * 2.4)
        rot = inclina + 2.2 * math.sin(t * 1.3) + 3.5 * voz * math.sin(t * 9)
        im = self.im.resize((int(self.im.width * ancho), int(self.im.height * estira)), Image.BICUBIC)
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True, center=(im.width / 2, im.height))
        cx, base = x, y + salto + rebote
        sombra = self.sombra.resize((int(self.sombra.width * 1.05), int(self.sombra.height * 0.18)))
        fr.alpha_composite(sombra, (int(x - sombra.width / 2), int(y - sombra.height / 2 + 8)))
        fr.alpha_composite(im, (int(cx - im.width / 2), int(base - im.height + 14)))


def prueba(ruta_audio, desde, dur):
    W, H = 1080, 1920
    raw = subprocess.run([FFMPEG, "-v", "error", "-ss", str(desde), "-t", str(dur), "-i", ruta_audio,
                          "-af", "highpass=f=80", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).astype(np.float64)
    env = envolvente_voz(x)
    nar = Narrador(os.path.join("/mnt/project-files/personaje/narrador_goblin_guerrero_v1.png")
                   if len(sys.argv) < 5 else sys.argv[4])
    fondo = Image.new("RGBA", (W, H), (14, 12, 10, 255))
    d = ImageDraw.Draw(fondo)
    for i in range(H):   # degradé cálido de taberna
        k = i / H
        d.line([(0, i), (W, i)], fill=(int(20 + 30 * k), int(16 + 18 * k), int(12 + 8 * k), 255))
    luz = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(luz).ellipse([140, 760, 940, 1560], fill=(255, 170, 70, 60))
    fondo.alpha_composite(luz.filter(ImageFilter.GaussianBlur(120)))
    wav = os.path.join(RAIZ, "build", "prueba_narrador.wav")
    os.makedirs(os.path.dirname(wav), exist_ok=True)
    from scipy.io import wavfile
    wavfile.write(wav, SR, (x / (np.max(np.abs(x)) + 1e-9) * 0.9).astype(np.float32))
    salida = os.path.join(RAIZ, "output", "prueba_narrador.mp4")
    proc = subprocess.Popen([FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-crf", "20",
                             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", salida],
                            stdin=subprocess.PIPE)
    for i in range(len(env)):
        fr = fondo.copy()
        nar.dibujar(fr, i / FPS, env[i], W / 2, 1500, entra=0.1)
        proc.stdin.write(fr.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()
    print("listo:", salida)


if __name__ == "__main__":
    prueba(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]))
