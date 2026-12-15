"""Disfraz de voz: tu grabación, pero con otro timbre (más agradable y que no se note que sos vos).

Usa el vocoder WORLD (pyworld): separa la voz en tono (f0), envolvente espectral (los formantes,
que es lo que hace reconocible a una persona) y aperiodicidad (el aire). Cambia el tono y corre los
formantes por separado, y vuelve a sintetizar. Lo que decís, el ritmo y la actuación siguen siendo tuyos.

    cd src && python disfraz_voz.py ../grabaciones/ep09.m4a narrador [--desde 0 --dur 12]
    -> build/voces/ep09_narrador.wav

Estilos: ver ESTILOS abajo (tono = semitonos, formantes = factor, expresion = cuánto se amplía la melodía).
"""
import argparse
import os

import numpy as np
import pyworld as pw
from scipy.io import wavfile
from scipy.signal import butter, sosfiltfilt

import grabacion

SR = 44100
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ESTILOS = {
    # voz grave y cálida de narrador de tráiler
    "narrador": {"tono": -3.0, "formantes": 0.90, "expresion": 1.15, "brillo": 0.0},
    # otra persona, natural: un poco más aguda y con otro timbre
    "locutor": {"tono": 1.5, "formantes": 1.07, "expresion": 1.2, "brillo": 0.05},
    # el goblin: chiquito, agudo y pícaro
    "goblin": {"tono": 4.5, "formantes": 1.17, "expresion": 1.3, "brillo": 0.08},
}


def correr_formantes(sp, factor):
    """Estira (factor > 1, voz más chica) o comprime (factor < 1, más grande) la envolvente en frecuencia."""
    n = sp.shape[1]
    origen = np.clip(np.arange(n) / factor, 0, n - 1)
    i0 = np.floor(origen).astype(int)
    i1 = np.minimum(i0 + 1, n - 1)
    w = origen - i0
    return np.maximum(sp[:, i0] * (1 - w) + sp[:, i1] * w, 1e-16)


def disfrazar(x, estilo):
    e = ESTILOS[estilo] if isinstance(estilo, str) else estilo
    x = np.ascontiguousarray(x, dtype=np.float64)
    f0, t = pw.harvest(x, SR, f0_floor=60, f0_ceil=500, frame_period=5.0)
    sp = pw.cheaptrick(x, f0, t, SR)
    ap = pw.d4c(x, f0, t, SR)
    sonoro = f0 > 0
    if sonoro.any():
        media = np.exp(np.mean(np.log(f0[sonoro])))
        lf = np.log(f0[sonoro])
        f0[sonoro] = np.exp(np.log(media) + (lf - np.log(media)) * e["expresion"]) * 2 ** (e["tono"] / 12)
    sp = np.ascontiguousarray(correr_formantes(sp, e["formantes"]))
    y = pw.synthesize(f0, sp, ap, SR, frame_period=5.0)
    if e.get("brillo"):
        y = y + e["brillo"] * sosfiltfilt(butter(2, [2500, 6000], btype="bandpass", fs=SR, output="sos"), y)
    return y / (np.max(np.abs(y)) + 1e-9) * 0.9


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("audio")
    ap_.add_argument("estilo", nargs="?", default="todos")
    ap_.add_argument("--desde", type=float, default=0.0)
    ap_.add_argument("--dur", type=float, default=None)
    a = ap_.parse_args()
    x = grabacion.leer(a.audio)
    x = x[int(a.desde * SR):int((a.desde + a.dur) * SR) if a.dur else None]
    x, _, _ = grabacion.limpiar(x)
    carpeta = os.path.join(RAIZ, "build", "voces")
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.splitext(os.path.basename(a.audio))[0]
    wavfile.write(os.path.join(carpeta, f"{base}_original.wav"), SR, x.astype(np.float32))
    for estilo in (ESTILOS if a.estilo == "todos" else [a.estilo]):
        ruta = os.path.join(carpeta, f"{base}_{estilo}.wav")
        wavfile.write(ruta, SR, disfrazar(x, estilo).astype(np.float32))
        print(ruta)


if __name__ == "__main__":
    main()
