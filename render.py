"""Render del vídeo Reox Lab «resortera-fisica» (1080×1920, 30 fps, 45 s).

Dibuja con PIL la simulación de fisica.py: gancho, ley de Hooke,
tres ángulos a igual energía, código + energía, arrastre contra vacío,
impacto contra la torre de cuerpos rígidos propios y tarjeta final.
Audio: ACE-Step 1.5 normalizado a −14 LUFS (ver audio/).
Uso: python3 render.py [--muestra 1,5,12,...] [--salida ruta.mp4]
"""
import argparse
import json
import math
import random
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

import fisica as f

ANCHO, ALTO, FPS, DURACION = 1080, 1920, 30, 45.0
VINO = (128, 0, 30)
VINO_OSCURO = (74, 0, 20)
DORADO = (204, 167, 87)
CARBON = (19, 19, 21)
CREMA = (245, 238, 225)
GRIS = (170, 172, 178)
COLORES_ANGULO = {30: (120, 200, 255), 45: DORADO, 60: (255, 130, 160)}
COLORES_BLOQUE = [(200, 155, 106), (166, 58, 80), (204, 167, 87), (138, 141, 147)]
RAIZ = Path(__file__).resolve().parent
FUENTE = "/home/rixuko/.fonts/Montserrat-Variable.ttf"
FUENTE_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

DATOS = f.resumen()
TRAY = {ang: f.simular_trayectoria(ang, con_arrastre=True) for ang in (30, 45, 60)}
TRAY_SIN = f.simular_trayectoria(45, con_arrastre=False)
TRAY_27 = f.simular_trayectoria(27, con_arrastre=True)
TORRE = f.simular_torre(angulo_grados=27.0, duracion_s=6.0)
IMPACTO = TORRE["impacto"]

_fuentes = {}


def fuente(tamano, peso="Bold", mono=False):
    """Devuelve una fuente Montserrat (o mono para código) cacheada."""
    clave = (tamano, peso, mono)
    if clave not in _fuentes:
        ruta = FUENTE_MONO if mono else FUENTE
        font = ImageFont.truetype(ruta, tamano)
        if not mono:
            try:
                font.set_variation_by_name(peso)
            except Exception:
                pass
        _fuentes[clave] = font
    return _fuentes[clave]


def fmt(valor, decimales=1):
    """Formatea un número con coma decimal, como manda la marca."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def interpolar(a, b, u):
    """Interpolación lineal entre a y b con u en [0, 1]."""
    u = max(0.0, min(1.0, u))
    return a + (b - a) * u


def suavizar(u):
    """Curva suave (smoothstep) para movimientos de cámara y tirón."""
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def punto_en_trayectoria(tray, t_sim):
    """Posición y velocidad de una trayectoria en el instante t_sim.

    Devuelve (x, y, vx, vy, aterrizado). Fuera de rango se sujeta a los
    extremos; aterrizado indica que ya tocó el suelo.
    """
    puntos = tray["puntos"]
    if t_sim <= 0:
        p = puntos[0]
        return p[1], p[2], p[3], p[4], False
    if t_sim >= tray["tiempo_s"]:
        return tray["alcance_m"], 0.14, 0.0, 0.0, True
    # Búsqueda binaria sobre el tiempo.
    lo, hi = 0, len(puntos) - 1
    while lo < hi - 1:
        mid = (lo + hi) // 2
        if puntos[mid][0] <= t_sim:
            lo = mid
        else:
            hi = mid
    p, q = puntos[lo], puntos[hi]
    u = (t_sim - p[0]) / max(1e-9, q[0] - p[0])
    return (interpolar(p[1], q[1], u), interpolar(p[2], q[2], u),
            interpolar(p[3], q[3], u), interpolar(p[4], q[4], u), False)


def estado_torre(t_sim):
    """Estado interpolado de la torre en t_sim: (bloques, proyectil)."""
    fotogramas = TORRE["fotogramas"]
    if t_sim <= 0:
        primero = fotogramas[0]
        return primero["bloques"], primero["proyectil"]
    if t_sim >= fotogramas[-1]["t"]:
        ultimo = fotogramas[-1]
        return ultimo["bloques"], ultimo["proyectil"]
    idx = int(t_sim * 120)
    a = fotogramas[min(idx, len(fotogramas) - 1)]
    b = fotogramas[min(idx + 1, len(fotogramas) - 1)]
    u = (t_sim - a["t"]) / max(1e-9, b["t"] - a["t"])
    bloques = []
    for ba, bb in zip(a["bloques"], b["bloques"]):
        bloques.append((interpolar(ba[0], bb[0], u), interpolar(ba[1], bb[1], u),
                        interpolar(ba[2], bb[2], u), ba[3], ba[4], ba[5]))
    pa, pb = a["proyectil"], b["proyectil"]
    proyectil = (interpolar(pa[0], pb[0], u), interpolar(pa[1], pb[1], u))
    return bloques, proyectil


class Camara:
    """Cámara 2D: escala en px/m y centro del mundo en m."""

    def __init__(self, escala, cx, cy, oy=1060):
        """Guarda escala, centro del mundo y y de pantalla del centro."""
        self.escala, self.cx, self.cy, self.oy = escala, cx, cy, oy

    def p(self, x, y):
        """Proyecta un punto del mundo (m) a pantalla (px)."""
        return (ANCHO / 2 + (x - self.cx) * self.escala,
                self.oy - (y - self.cy) * self.escala)


_fondo_cache = None


def fondo(t):
    """Fondo degradado carbón→vino con estrellas; cacheado, copia por uso."""
    global _fondo_cache
    if _fondo_cache is not None:
        return _fondo_cache.copy()
    img = Image.new("RGB", (ANCHO, ALTO), CARBON)
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(0, ALTO, 4):
        u = y / ALTO
        color = tuple(int(interpolar(CARBON[i], (46, 8, 22)[i], u ** 1.4)) for i in range(3))
        d.rectangle([0, y, ANCHO, y + 4], fill=color)
    rng = random.Random(20270214)
    for _ in range(140):
        x, y = rng.uniform(0, ANCHO), rng.uniform(0, 1250)
        r = rng.uniform(0.8, 2.4)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(245, 238, 225, rng.randint(40, 150)))
    # Resplandor dorado tras la acción.
    resplandor = Image.new("RGBA", (ANCHO, ALTO), (0, 0, 0, 0))
    rd = ImageDraw.Draw(resplandor)
    rd.ellipse([ANCHO / 2 - 520, 620, ANCHO / 2 + 520, 1560], fill=(204, 167, 87, 34))
    img = Image.alpha_composite(img.convert("RGBA"),
                                resplandor.filter(ImageFilter.GaussianBlur(120)))
    _fondo_cache = img
    return img.copy()


def dibujar_suelo(d, cam, x_min=-6, x_max=56):
    """Suelo con franja, marcas cada 5 m y colinas lejanas con paralaje."""
    y_suelo = cam.p(0, 0)[1]
    # Colinas: siluetas senoidales pegadas al horizonte de la cámara.
    for capa, (amp, base, color) in enumerate([
            (55, y_suelo - 30, (44, 12, 26, 255)), (80, y_suelo + 6, (56, 14, 30, 255))]):
        pts = []
        for px in range(-40, ANCHO + 41, 40):
            mundo_x = cam.cx + (px - ANCHO / 2) / cam.escala
            y = base - amp * (0.55 + 0.45 * math.sin(mundo_x * (0.11 + capa * 0.05) + capa * 2.1))
            pts.append((px, y))
        d.polygon(pts + [(ANCHO + 40, ALTO), (-40, ALTO)], fill=color)
    y0 = cam.p(0, 0)[1]
    if y0 < ALTO:
        d.rectangle([0, y0, ANCHO, ALTO], fill=(38, 26, 24, 255))
        d.rectangle([0, y0, ANCHO, y0 + 7], fill=DORADO + (255,))
        # Estratos y piedras del terreno, fijos en el mundo.
        for i, dy in enumerate((90, 190, 320)):
            if y0 + dy < ALTO:
                d.line([0, y0 + dy, ANCHO, y0 + dy], fill=(0, 0, 0, 26), width=4)
        rng = random.Random(99)
        for _ in range(90):
            wx = rng.uniform(x_min, x_max)
            px, _ = cam.p(wx, 0)
            py = y0 + rng.uniform(26, 420)
            if -30 < px < ANCHO + 30 and py < ALTO - 10:
                r = rng.uniform(4, 13)
                d.ellipse([px - r, py - r * 0.55, px + r, py + r * 0.55],
                          fill=(86, 64, 52, 170))
        # Marcas de distancia cada 5 m.
        x = math.floor(x_min / 5) * 5
        while x <= x_max:
            px, _ = cam.p(x, 0)
            if -60 < px < ANCHO + 60 and cam.escala > 14:
                d.line([px, y0 + 8, px, y0 + 34], fill=(204, 167, 87, 160), width=4)
                texto_centrado(d, px, y0 + 44, f"{x} m", fuente(30, "SemiBold"),
                               (204, 167, 87, 200))
            x += 5


def texto_centrado(d, x, y, texto, font, color=CREMA + (255,), sombra=True):
    """Dibuja texto centrado en (x, y) con sombra suave opcional."""
    if sombra:
        d.text((x + 3, y + 3), texto, font=font, fill=(0, 0, 0, 170), anchor="mm")
    d.text((x, y), texto, font=font, fill=color, anchor="mm")


def texto_ajustado(d, x, y, texto, font, max_ancho, color=CREMA + (255,), interlineado=1.12):
    """Dibuja texto centrado partiendo en líneas que caben en max_ancho."""
    palabras = texto.split()
    lineas, actual = [], ""
    for palabra in palabras:
        prueba = f"{actual} {palabra}".strip()
        if d.textlength(prueba, font=font) <= max_ancho or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    alto_linea = font.size * interlineado
    for i, linea in enumerate(lineas):
        texto_centrado(d, x, y + i * alto_linea, linea, font, color)
    return len(lineas) * alto_linea


def pastilla(d, x, y, texto, font, fondo_color=(19, 19, 21, 205), borde=DORADO):
    """Pastilla redondeada con texto centrado en (x, y)."""
    ancho = d.textlength(texto, font=font) + 52
    alto = font.size + 30
    d.rounded_rectangle([x - ancho / 2, y - alto / 2, x + ancho / 2, y + alto / 2],
                        radius=alto / 2, fill=fondo_color, outline=borde + (255,), width=3)
    texto_centrado(d, x, y, texto, font, CREMA + (255,), sombra=False)


_logo = None


def logo(tamano):
    """Logo v2 dorado recortado en círculo, cacheado por tamaño."""
    global _logo
    if _logo is None:
        _logo = Image.open(RAIZ / "assets" / "logo-v2.png").convert("RGB")
    lado = _logo.size[0]
    margen = int(lado * 0.19)
    recorte = _logo.crop((margen, margen, lado - margen, lado - margen))
    img = recorte.resize((tamano, tamano), Image.LANCZOS).convert("RGBA")
    mascara = Image.new("L", (tamano, tamano), 0)
    ImageDraw.Draw(mascara).ellipse([2, 2, tamano - 2, tamano - 2], fill=255)
    img.putalpha(mascara)
    return img


def cabecera(img, d):
    """Cabecera fija: logo v2 + REOX LAB + crédito de herramienta."""
    img.alpha_composite(logo(104), (44, 40))
    d.ellipse([44, 40, 148, 144], outline=DORADO + (255,), width=4)
    d.text((172, 92), "REOX LAB", font=fuente(58, "ExtraBold"),
           fill=CREMA + (255,), anchor="lm")
    pastilla(d, ANCHO / 2, 208, "Simulado con Python", fuente(36, "SemiBold"))


def titular(d, titulo, figura=None, sub=None):
    """Titular del plano con una sola cifra protagonista opcional."""
    y = 330
    alto = texto_ajustado(d, ANCHO / 2, y, titulo, fuente(66, "ExtraBold"), 960)
    y += alto + 58
    if figura:
        texto_centrado(d, ANCHO / 2, y, figura, fuente(104, "Black"), DORADO + (255,))
        y += 92
    if sub:
        texto_ajustado(d, ANCHO / 2, y, sub, fuente(42, "SemiBold"), 920,
                       (230, 222, 205, 255))


def dibujar_resortera(d, cam, angulo_grados, estiramiento, proyectil_en_bolsa=True):
    """Horquilla de madera, ligas y bolsa según ángulo y estiramiento.

    Devuelve la posición de la bolsa en coordenadas del mundo (m).
    """
    th = math.radians(angulo_grados)
    dirx, diry = math.cos(th), math.sin(th)
    perpx, perpy = -diry, dirx
    horquilla = (0.0, f.ALTURA_SALIDA_M)
    bolsa = (horquilla[0] - dirx * estiramiento, horquilla[1] - diry * estiramiento)
    puntas = [(horquilla[0] + s * 0.32, horquilla[1] + 0.14) for s in (-1, 1)]
    madera = (122, 79, 48, 255)
    madera_clara = (166, 112, 66, 255)
    ancho_tronco = max(8, int(0.16 * cam.escala))
    # Tronco y brazos.
    d.line([cam.p(-0.06, 0), cam.p(*horquilla)], fill=madera, width=ancho_tronco)
    for punta in puntas:
        d.line([cam.p(*horquilla), cam.p(*punta)], fill=madera_clara,
               width=max(6, int(0.11 * cam.escala)))
        px, py = cam.p(*punta)
        r = max(7, 0.07 * cam.escala)
        d.ellipse([px - r, py - r, px + r, py + r], fill=DORADO + (255,))
    # Base en el suelo.
    bx, by = cam.p(0, 0)
    d.ellipse([bx - 0.55 * cam.escala, by - 12, bx + 0.55 * cam.escala, by + 16],
              fill=(52, 34, 26, 255))
    # Ligas: dos bandas de cada punta a la bolsa.
    ancho_liga = max(5, int(0.045 * cam.escala))
    for punta in puntas:
        d.line([cam.p(*punta), cam.p(*bolsa)], fill=VINO + (255,), width=ancho_liga + 5)
        d.line([cam.p(*punta), cam.p(*bolsa)], fill=(196, 30, 58, 255), width=ancho_liga)
    # Bolsa de cuero.
    bx, by = cam.p(*bolsa)
    r = max(16, 0.17 * cam.escala)
    d.ellipse([bx - r, by - r * 0.72, bx + r, by + r * 0.72],
              fill=(92, 54, 34, 255), outline=DORADO + (255,), width=4)
    if proyectil_en_bolsa:
        dibujar_proyectil(d, cam, bolsa[0], bolsa[1])
    return bolsa


def dibujar_proyectil(d, cam, x, y, color=DORADO, fantasma=False):
    """Esfera del proyectil con brillo y contorno; fantasma = solo borde."""
    px, py = cam.p(x, y)
    r = max(13, f.RADIO_PROYECTIL_M * cam.escala)
    if fantasma:
        d.ellipse([px - r, py - r, px + r, py + r], outline=color + (230,), width=6)
        return
    d.ellipse([px - r, py - r, px + r, py + r], fill=color + (255,),
              outline=(60, 40, 10, 255), width=4)
    d.ellipse([px - r * 0.55, py - r * 0.62, px - r * 0.08, py - r * 0.15],
              fill=(255, 250, 235, 220))


def dibujar_estela(d, cam, tray, t_sim, color, ancho=7):
    """Estela de la trayectoria hasta t_sim con desvanecido por tramos."""
    puntos = [p for p in tray["puntos"] if p[0] <= t_sim and int(p[0] * 60) % 2 == 0]
    if len(puntos) < 2:
        return
    for i in range(1, len(puntos)):
        u = i / len(puntos)
        d.line([cam.p(puntos[i - 1][1], puntos[i - 1][2]),
                cam.p(puntos[i][1], puntos[i][2])],
               fill=color + (int(50 + 190 * u),), width=max(3, int(ancho * u)))


def flecha(d, p0, p1, color, ancho=9):
    """Flecha vectorial de p0 a p1 en pantalla."""
    d.line([p0, p1], fill=color + (255,), width=ancho)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for s in (-0.42, 0.42):
        d.line([p1, (p1[0] - 34 * math.cos(ang + s), p1[1] - 34 * math.sin(ang + s))],
               fill=color + (255,), width=ancho)


def dibujar_torre(d, cam, bloques):
    """Bloques de la torre con veta y contorno."""
    for x, y, angulo, ancho, alto, color in bloques:
        ca, sa = math.cos(angulo), math.sin(angulo)
        esquinas = []
        for dx, dy in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            lx, ly = dx * ancho, dy * alto
            esquinas.append(cam.p(x + lx * ca - ly * sa, y + lx * sa + ly * ca))
        d.polygon(esquinas, fill=COLORES_BLOQUE[color % len(COLORES_BLOQUE)] + (255,),
                  outline=(30, 20, 16, 255), width=4)
        # Veta central a lo largo del bloque.
        p0 = cam.p(x - 0.36 * ancho * ca, y - 0.36 * ancho * sa)
        p1 = cam.p(x + 0.36 * ancho * ca, y + 0.36 * ancho * sa)
        d.line([p0, p1], fill=(0, 0, 0, 70), width=4)


def marcador_alcance(d, cam, x, texto, color, nivel=0):
    """Bandera y etiqueta en el punto de aterrizaje."""
    px, py = cam.p(x, 0)
    alto = 74 + nivel * 92
    d.line([px, py, px, py - alto], fill=color + (255,), width=6)
    d.polygon([(px, py - alto), (px + 46, py - alto + 16), (px, py - alto + 32)],
              fill=color + (255,))
    pastilla(d, max(155, min(925, px)), py - alto - 54, texto, fuente(38, "ExtraBold"),
             fondo_color=(19, 19, 21, 220), borde=color)


def panel_grafica_hooke(d, estiramiento):
    """Gráfica F contra x con el área = energía elástica (sin ticks)."""
    x0, y0, x1, y1 = 120, 1380, 960, 1760
    d.rounded_rectangle([x0, y0, x1, y1], radius=36, fill=(19, 19, 21, 218),
                        outline=DORADO + (255,), width=3)
    gx0, gy0, gx1, gy1 = x0 + 110, y0 + 70, x1 - 70, y1 - 80
    d.line([gx0, gy1, gx1, gy1], fill=GRIS + (255,), width=4)
    d.line([gx0, gy1, gx0, gy0], fill=GRIS + (255,), width=4)
    texto_centrado(d, gx0 - 48, gy0 + 10, "F", fuente(44, "ExtraBold"), DORADO + (255,))
    texto_centrado(d, gx1 - 6, gy1 + 44, "x", fuente(44, "ExtraBold"), DORADO + (255,))
    # Recta de Hooke completa y área bajo la curva hasta el estiramiento.
    px = gx0 + (gx1 - gx0) * (estiramiento / f.ESTIRAMIENTO_M)
    py = gy1 - (gy1 - gy0) * (estiramiento / f.ESTIRAMIENTO_M)
    d.polygon([(gx0, gy1), (px, gy1), (px, py)], fill=(204, 167, 87, 110))
    d.line([gx0, gy1, gx1, gy0], fill=(255, 130, 160, 255), width=7)
    d.ellipse([px - 14, py - 14, px + 14, py + 14], fill=CREMA + (255,),
              outline=VINO + (255,), width=5)
    texto_centrado(d, (x0 + x1) / 2, y0 + 40, "el área bajo la recta es la energía",
                   fuente(36, "SemiBold"), CREMA + (255,))


def panel_energia(d, ec, ep):
    """Barras de energía cinética y potencial (suma constante sin arrastre)."""
    x0, y0, x1, y1 = 575, 1330, 1015, 1740
    d.rounded_rectangle([x0, y0, x1, y1], radius=36, fill=(19, 19, 21, 218),
                        outline=DORADO + (255,), width=3)
    total = max(1.0, ec + ep)
    for i, (etiqueta, valor, color) in enumerate(
            [("cinética", ec, DORADO), ("potencial", ep, (120, 200, 255))]):
        bx = x0 + 55 + i * 195
        alto_max = 240
        alto = alto_max * valor / total
        d.rounded_rectangle([bx, y1 - 110 - alto, bx + 110, y1 - 110], radius=16,
                            fill=color + (255,))
        texto_centrado(d, bx + 55, y1 - 62, etiqueta, fuente(34, "SemiBold"))
    texto_centrado(d, (x0 + x1) / 2, y0 + 42, "energía", fuente(38, "ExtraBold"),
                   DORADO + (255,))


def panel_codigo(d):
    """Fragmento breve de código del modelo, a mitad del vídeo."""
    lineas = ["F = k * x", "E = 0.5 * k * x**2", "v0 = sqrt(2*E/m)",
              "a = -g - c*|v|*v"]
    x0, y0 = 70, 1330
    d.rounded_rectangle([x0, y0, 540, y0 + 410], radius=36,
                        fill=(10, 10, 12, 228), outline=DORADO + (255,), width=3)
    for i, linea in enumerate(lineas):
        d.text((x0 + 36, y0 + 62 + i * 86), linea, font=fuente(36, mono=True),
               fill=(245, 238, 225, 255), anchor="lm")
    d.text((x0 + 42, y0 + 62 + 4 * 86 - 18), "# Python, RK4",
           font=fuente(34, mono=True), fill=(204, 167, 87, 255), anchor="lm")


def polvo_impacto(d, cam, t_desde_impacto):
    """Nube de polvo determinista tras el impacto contra la torre."""
    if t_desde_impacto < 0 or t_desde_impacto > 1.9:
        return
    rng = random.Random(27)
    for _ in range(34):
        ang = rng.uniform(0, 2 * math.pi)
        vel = rng.uniform(0.6, 3.4)
        x = IMPACTO["x_m"] + math.cos(ang) * vel * t_desde_impacto
        y = max(0.15, IMPACTO["y_m"] + math.sin(ang) * vel * t_desde_impacto
                - 1.1 * t_desde_impacto ** 2)
        px, py = cam.p(x, y)
        r = (4 + 11 * t_desde_impacto) * rng.uniform(0.5, 1.1)
        alfa = int(58 * max(0.0, 1.0 - t_desde_impacto / 1.9))
        d.ellipse([px - r, py - r * 0.7, px + r, py + r * 0.7],
                  fill=(198, 172, 140, alfa))


def escena_gancho(img, d, t):
    """0–3 s: liga tensa que se suelta y el proyectil sale disparado."""
    if t < 0.7:
        temblor = 0.012 * math.sin(t * 55)
        cam = Camara(385, -0.1, 1.5, oy=1045)
        dibujar_suelo(d, cam)
        dibujar_resortera(d, cam, 27, f.ESTIRAMIENTO_M + temblor)
        titular(d, "¿Cuánta energía guarda una liga?", sub="al final, el número exacto")
    else:
        t_sim = (t - 0.7) * 1.05
        x, y, vx, vy, _ = punto_en_trayectoria(
            TRAY_27, t_sim)
        escala = interpolar(385, 158, suavizar((t - 0.7) / 1.4))
        cam = Camara(escala, x + 1.6, max(2.6, y), oy=1130)
        dibujar_suelo(d, cam)
        dibujar_resortera(d, cam, 27, 0.03, proyectil_en_bolsa=False)
        dibujar_estela(d, cam, TRAY_27, t_sim, DORADO, 9)
        dibujar_proyectil(d, cam, x, y)
        flecha(d, cam.p(x, y), cam.p(x + vx * 0.11, y + vy * 0.11), (120, 200, 255))
        titular(d, "¿Cuánta energía guarda una liga?", sub="al final, el número exacto")


def escena_hooke(img, d, t):
    """3–9 s: estirar la liga, fuerza de Hooke y energía elástica."""
    u = suavizar((t - 3.2) / 2.2)
    estiramiento = f.ESTIRAMIENTO_M * u
    cam = Camara(435, -0.15, 1.35, oy=955)
    dibujar_suelo(d, cam)
    # Flecha de la fuerza sobre la bolsa, en dirección del lanzamiento.
    bolsa = dibujar_resortera(d, cam, 45, estiramiento)
    if estiramiento > 0.05:
        th = math.radians(45)
        largo = 0.25 + 0.75 * u
        flecha(d, cam.p(*bolsa),
               cam.p(bolsa[0] + math.cos(th) * largo, bolsa[1] + math.sin(th) * largo),
               (255, 130, 160), 11)
    if t >= 5.4:
        panel_grafica_hooke(d, estiramiento)
    if t < 5.0:
        titular(d, "Estiramos la liga", f"{fmt(f.ESTIRAMIENTO_M, 2)} m")
    elif t < 7.0:
        titular(d, "Ley de Hooke: F = k·x", f"{fmt(DATOS['fuerza_n'], 0)} N",
                "la fuerza crece con el estiramiento")
    else:
        titular(d, "Energía guardada: ½·k·x²", f"{fmt(DATOS['energia_j'])} J",
                "lista para salir disparada")


def escena_angulos(img, d, t):
    """9–18,5 s: 30°/45°/60° a igual energía, alcance y altura medidos."""
    t_sim = max(0.0, (t - 9.6) * 0.75)
    if t < 14.6:
        escala = interpolar(58, 44, suavizar((t - 9.0) / 4.5))
        cx = interpolar(3.0, 15.5, suavizar((t - 9.0) / 5.0))
        cam = Camara(escala, cx, 6.1, oy=1195)
    else:
        u = suavizar((t - 14.6) / 1.6)
        cam = Camara(interpolar(44, 30, u), interpolar(15.5, 17.0, u),
                     interpolar(6.1, 4.8, u), oy=1195)
    dibujar_suelo(d, cam)
    dibujar_resortera(d, cam, 45, 0.03, proyectil_en_bolsa=False)
    for ang in (30, 45, 60):
        color = COLORES_ANGULO[ang]
        dibujar_estela(d, cam, TRAY[ang], t_sim, color, 8)
        x, y, vx, vy, aterrizado = punto_en_trayectoria(TRAY[ang], t_sim)
        if t >= 9.6:
            dibujar_proyectil(d, cam, x, y, color)
            if not aterrizado:
                flecha(d, cam.p(x, y), cam.p(x + vx * 0.09, y + vy * 0.09), color, 7)
            if not aterrizado:
                px, py = cam.p(x, y)
                texto_centrado(d, min(px + 64, 945), py - 58, f"{ang}°",
                               fuente(46, "ExtraBold"), color + (255,))
        if aterrizado:
            marcador_alcance(d, cam, TRAY[ang]["alcance_m"],
                             f"{fmt(TRAY[ang]['alcance_m'])} m", color,
                             nivel={30: 0, 45: 1, 60: 2}[ang])
    if t < 12.6:
        titular(d, "Misma energía, tres ángulos", sub="¿cuál llega más lejos?")
    elif t < 14.6:
        titular(d, "45° gana en alcance", f"{fmt(DATOS['alcance_45_m'])} m")
    elif t < 16.6:
        titular(d, "60° gana en altura", f"{fmt(DATOS['altura_60_m'])} m")
    else:
        titular(d, "30°: rápido y bajo", f"{fmt(DATOS['alcance_30_m'])} m",
                "de alcance, con arrastre")


def escena_codigo(img, d, t):
    """18,5–22,5 s: código breve, vector velocidad y barras de energía."""
    t_sim = max(0.0, (t - 18.8) * 1.0)
    x, y, vx, vy, _ = punto_en_trayectoria(TRAY[45], t_sim)
    cam = Camara(80, x + 1.2, max(3.4, y), oy=1095)
    dibujar_suelo(d, cam)
    dibujar_resortera(d, cam, 45, 0.03, proyectil_en_bolsa=False)
    dibujar_estela(d, cam, TRAY[45], t_sim, DORADO, 9)
    dibujar_proyectil(d, cam, x, y)
    flecha(d, cam.p(x, y), cam.p(x + vx * 0.12, y + vy * 0.12), (120, 200, 255), 10)
    px, py = cam.p(x + vx * 0.12, y + vy * 0.12)
    texto_centrado(d, px + 30, py - 44, "v", fuente(52, "ExtraBold"), (120, 200, 255, 255))
    ec = 0.5 * f.MASA_KG * (vx * vx + vy * vy)
    ep = f.MASA_KG * f.GRAVEDAD * max(0.0, y - f.ALTURA_SALIDA_M)
    panel_energia(d, ec, ep)
    if t >= 19.4:
        panel_codigo(d)
    if t < 20.6:
        titular(d, "Sale a toda velocidad", f"{fmt(DATOS['v0_kmh'])} km/h",
                "toda la energía de la liga, en movimiento")
    else:
        titular(d, "Cinética y potencial", sub="se intercambian en el vuelo")


def escena_arrastre(img, d, t):
    """22,5–29 s: con arrastre contra sin arrastre, mismo lanzamiento."""
    t_sim = max(0.0, (t - 23.0) * 0.85)
    x, y, vx, vy, aterrizado = punto_en_trayectoria(TRAY[45], t_sim)
    xs, ys, _, _, aterrizado_sin = punto_en_trayectoria(TRAY_SIN, t_sim)
    if t < 26.4:
        cam = Camara(52, max(6.0, x), max(5.6, y), oy=1195)
    else:
        u = suavizar((t - 26.4) / 1.4)
        cam = Camara(interpolar(52, 23.5, u), interpolar(max(6.0, x), 23.5, u),
                     interpolar(5.6, 4.6, u), oy=1195)
    dibujar_suelo(d, cam)
    dibujar_resortera(d, cam, 45, 0.03, proyectil_en_bolsa=False)
    dibujar_estela(d, cam, TRAY_SIN, t_sim, GRIS, 6)
    dibujar_estela(d, cam, TRAY[45], t_sim, DORADO, 9)
    if t >= 23.0:
        dibujar_proyectil(d, cam, xs, ys, GRIS, fantasma=True)
        px, py = cam.p(xs, ys)
        texto_centrado(d, max(120, min(960, px)), py - 86, "sin aire", fuente(40, "ExtraBold"), GRIS + (255,))
        dibujar_proyectil(d, cam, x, y)
        px, py = cam.p(x, y)
        texto_centrado(d, max(120, min(960, px)), py + 92, "con aire", fuente(40, "ExtraBold"), DORADO + (255,))
    if aterrizado:
        marcador_alcance(d, cam, TRAY[45]["alcance_m"],
                         f"{fmt(TRAY[45]['alcance_m'])} m", DORADO)
    if aterrizado_sin:
        marcador_alcance(d, cam, TRAY_SIN["alcance_m"],
                         f"{fmt(TRAY_SIN['alcance_m'])} m", GRIS, nivel=1)
    diferencia = TRAY_SIN["alcance_m"] - TRAY[45]["alcance_m"]
    if t < 24.6:
        titular(d, "¿Y si el aire frena?", sub="mismo disparo, dos mundos")
    elif t < 26.6:
        titular(d, "El fantasma va sin arrastre", sub="el dorado, con aire real")
    else:
        titular(d, "El aire le roba", f"{fmt(diferencia)} m", "de alcance a 45°")


def tiempo_sim_torre(t):
    """Mapea el tiempo del vídeo al de la simulación de la torre.

    Vuelo a velocidad real hasta el impacto y derrumbe en cámara lenta.
    """
    if t < 30.4:
        return 0.0
    t_vuelo = IMPACTO["t_s"]
    if t < 30.4 + t_vuelo:
        return t - 30.4
    return t_vuelo + (t - 30.4 - t_vuelo) * 0.38


def escena_torre(img, d, t):
    """29–39 s: apunte, vuelo con cámara que sigue, impacto y derrumbe."""
    t_sim = tiempo_sim_torre(t)
    bloques, proyectil = estado_torre(t_sim)
    if t < 30.4:
        u = suavizar((t - 29.0) / 1.1)
        estiramiento = f.ESTIRAMIENTO_M * u
        cam = Camara(335, 0.4, 1.9, oy=975)
        dibujar_suelo(d, cam)
        dibujar_resortera(d, cam, 27, estiramiento)
        # Línea de mira punteada hacia la torre.
        th = math.radians(27)
        for i in range(1, 9):
            px, py = cam.p(math.cos(th) * i * 0.55, f.ALTURA_SALIDA_M + math.sin(th) * i * 0.55)
            d.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(120, 200, 255, 200))
        titular(d, "Apuntamos a la torre", "27°", "misma liga, misma energía")
        return
    px_m, py_m = proyectil
    if t_sim < IMPACTO["t_s"]:
        escala = interpolar(335, 122, suavizar((t - 30.4) / 0.9))
        cam = Camara(escala, px_m + 1.3, max(2.6, py_m), oy=1140)
    elif t < 36.5:
        u = suavizar((t - (30.4 + IMPACTO["t_s"])) / 1.2)
        cam = Camara(interpolar(122, 192, u), interpolar(px_m + 1.3, 27.0, u),
                     interpolar(max(2.6, py_m), 2.7, u), oy=1080)
    else:
        u = suavizar((t - 36.5) / 1.8)
        cam = Camara(interpolar(192, 118, u), 27.0, interpolar(2.7, 2.3, u), oy=1120)
    dibujar_suelo(d, cam)
    dibujar_resortera(d, cam, 27, 0.03, proyectil_en_bolsa=False)
    dibujar_torre(d, cam, bloques)
    polvo_impacto(d, cam, (t_sim - IMPACTO["t_s"]) if t_sim > IMPACTO["t_s"] else -1)
    dibujar_proyectil(d, cam, px_m, py_m)
    if t < 30.4 + IMPACTO["t_s"]:
        titular(d, "¡Sale!", sub="cámara siguiendo al proyectil")
    elif t < 34.6:
        titular(d, "Impacto a", f"{fmt(IMPACTO['rapidez_ms'])} m/s",
                "contra la parte alta de la torre")
    elif t < 37.2:
        titular(d, "La torre se derrumba",
                f"{TORRE['bloques_caidos']} de {TORRE['bloques_total']} bloques",
                "caen por la física, sin guion")
    else:
        titular(d, "Energía que se vuelve escombros", sub="cuerpos rígidos propios en Python")


def escena_veredicto(img, d, t):
    """39–42 s: veredicto sobre los escombros y la resortera."""
    bloques, proyectil = estado_torre(tiempo_sim_torre(39.0) + (t - 39.0) * 0.2)
    cam = Camara(138, 26.8, 2.4, oy=1185)
    dibujar_suelo(d, cam)
    dibujar_resortera(d, cam, 27, 0.03, proyectil_en_bolsa=False)
    dibujar_torre(d, cam, bloques)
    dibujar_proyectil(d, cam, proyectil[0], proyectil[1])
    if t < 40.6:
        titular(d, f"{fmt(DATOS['energia_j'])} J bastan para tumbarla",
                sub="eso guardaba la liga estirada")
    else:
        titular(d, "Y 45° sigue siendo el rey", f"{fmt(DATOS['alcance_45_m'])} m",
                "de alcance con la misma energía")


def tarjeta_final(img, d, t):
    """42–45 s: tarjeta de suscripción sobre fondo vino."""
    d.rectangle([0, 0, ANCHO, ALTO], fill=VINO + (255,))
    for y in range(ALTO):
        u = y / ALTO
        d.line([0, y, ANCHO, y],
               fill=tuple(int(interpolar(VINO[i], VINO_OSCURO[i], u)) for i in range(3)) + (255,))
    img.alpha_composite(logo(340), (ANCHO // 2 - 170, 430))
    d.ellipse([ANCHO / 2 - 170, 430, ANCHO / 2 + 170, 770],
              outline=DORADO + (255,), width=6)
    texto_centrado(d, ANCHO / 2, 930, "¡Suscríbete!", fuente(112, "Black"),
                   DORADO + (255,))
    texto_centrado(d, ANCHO / 2, 1064, "Ciencia y tecnología sin humo",
                   fuente(54, "SemiBold"), CREMA + (255,))
    texto_centrado(d, ANCHO / 2, 1190, "@reoxlab", fuente(72, "ExtraBold"),
                   DORADO + (255,))
    texto_centrado(d, ANCHO / 2, 1620, "Simulado con Python · música con ACE-Step 1.5",
                   fuente(34, "SemiBold"), (235, 220, 205, 255))


def dibujar_fotograma(t):
    """Dibuja el fotograma completo en el instante t del vídeo (s)."""
    img = fondo(t)
    d = ImageDraw.Draw(img, "RGBA")
    if t < 3.0:
        escena_gancho(img, d, t)
    elif t < 9.0:
        escena_hooke(img, d, t)
    elif t < 18.5:
        escena_angulos(img, d, t)
    elif t < 22.5:
        escena_codigo(img, d, t)
    elif t < 29.0:
        escena_arrastre(img, d, t)
    elif t < 39.0:
        escena_torre(img, d, t)
    elif t < 42.0:
        escena_veredicto(img, d, t)
    else:
        tarjeta_final(img, d, t)
        return img.convert("RGB")
    cabecera(img, d)
    return img.convert("RGB")


def medir_loudnorm(ruta_audio):
    """Mide loudness con ffmpeg loudnorm y devuelve el dict JSON."""
    cmd = ["ffmpeg", "-i", str(ruta_audio), "-af",
           "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
           "-f", "null", "-"]
    salida = subprocess.run(cmd, capture_output=True, text=True).stderr
    inicio = salida.rfind("{")
    fin = salida.rfind("}") + 1
    return json.loads(salida[inicio:fin])


def renderizar(salida, ruta_audio):
    """Renderiza los 1 350 fotogramas y muxa con audio a −14 LUFS."""
    medida = medir_loudnorm(ruta_audio)
    filtro_audio = (
        # I=-14,35 compensa el fundido de salida: el máster queda en -14,0 LUFS.
        f"loudnorm=I=-14.35:TP=-2.2:LRA=11:measured_I={medida['input_i']}"
        f":measured_TP={medida['input_tp']}:measured_LRA={medida['input_lra']}"
        f":measured_thresh={medida['input_thresh']}"
        f":offset={medida['target_offset']}:linear=true,"
        "aresample=48000,atrim=0:45,apad=whole_dur=45,"
        "afade=t=out:st=44.2:d=0.8")
    cmd = ["ffmpeg", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ANCHO}x{ALTO}",
           "-r", str(FPS), "-i", "-",
           "-i", str(ruta_audio),
           "-filter_complex", f"[1:a]{filtro_audio}[a]",
           "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "17",
           "-pix_fmt", "yuv420p", "-r", str(FPS), "-frames:v", str(int(DURACION * FPS)),
           "-c:a", "aac", "-b:a", "192k", "-t", str(DURACION),
           "-movflags", "+faststart", str(salida)]
    proceso = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    total = int(DURACION * FPS)
    for i in range(total):
        fotograma = dibujar_fotograma(i / FPS)
        proceso.stdin.write(fotograma.tobytes())
        if i % 150 == 0:
            print(f"fotograma {i}/{total}", flush=True)
    proceso.stdin.close()
    proceso.wait()
    if proceso.returncode != 0:
        raise SystemExit(f"ffmpeg falló con código {proceso.returncode}")
    print(f"listo: {salida}")


def main():
    """Punto de entrada: muestra de fotogramas o render completo."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--muestra", help="tiempos separados por comas, guarda PNG")
    parser.add_argument("--salida", default=str(RAIZ / "resortera-fisica-9x16-v100.mp4"))
    parser.add_argument("--audio", default=str(RAIZ / "audio" / "ace-step-resortera.wav"))
    args = parser.parse_args()
    print("cifras:", {k: round(v, 3) for k, v in DATOS.items()})
    print("impacto:", IMPACTO, "bloques caídos:",
          TORRE["bloques_caidos"], "/", TORRE["bloques_total"])
    if args.muestra:
        for texto in args.muestra.split(","):
            t = float(texto)
            ruta = RAIZ / f"muestra-t{t:05.1f}.png"
            dibujar_fotograma(t).save(ruta)
            print(ruta)
        return
    renderizar(Path(args.salida), Path(args.audio))


if __name__ == "__main__":
    main()
