"""Modelo físico propio de la resortera Reox Lab.

Integración RK4 para el proyectil (gravedad + arrastre cuadrático) y
cuerpos rígidos 2D propios (impulsos secuenciales con fricción) para la
torre de bloques. Sin pymunk: no está instalado en Magi, se declara.
Unidades SI en todo: m, kg, s, N, J.
"""
import math
from dataclasses import dataclass, field

# Parámetros propios declarados del modelo.
MASA_KG = 1.0            # masa del proyectil (esfera)
DIAMETRO_M = 0.20        # diámetro de la esfera
K_LIGA = 1500.0          # constante elástica equivalente de la liga, N/m
ESTIRAMIENTO_M = 0.55    # estiramiento máximo de la liga, m
GRAVEDAD = 9.81          # m/s^2
RHO_AIRE = 1.225         # kg/m^3
CD_ESFERA = 0.47         # coeficiente de arrastre de una esfera
ALTURA_SALIDA_M = 1.6    # altura de la horquilla sobre el suelo, m
RADIO_PROYECTIL_M = 0.14  # radio de contacto visual/físico del proyectil


def fuerza_liga(estiramiento_m):
    """Fuerza de Hooke F = k·x. Parámetro: estiramiento en m. Devuelve N."""
    return K_LIGA * estiramiento_m


def energia_elastica(estiramiento_m):
    """Energía elástica E = ½·k·x². Parámetro: estiramiento en m. Devuelve J."""
    return 0.5 * K_LIGA * estiramiento_m ** 2


def velocidad_inicial():
    """Velocidad de salida si toda la energía elástica pasa a cinética.

    Supuesto declarado: liga ideal sin pérdidas. Devuelve m/s.
    """
    return math.sqrt(2.0 * energia_elastica(ESTIRAMIENTO_M) / MASA_KG)


def coeficiente_arrastre():
    """Coeficiente c tal que a_arrastre = c·|v|·v. Devuelve 1/m."""
    area = math.pi * (DIAMETRO_M / 2.0) ** 2
    return 0.5 * RHO_AIRE * CD_ESFERA * area / MASA_KG


def alcance_analitico(angulo_grados, altura_m=0.0):
    """Alcance sin arrastre desde una altura dada. Devuelve m.

    Con altura 0 se reduce a v²·sen(2θ)/g, la fórmula de los tests.
    """
    v = velocidad_inicial()
    th = math.radians(angulo_grados)
    vx, vy = v * math.cos(th), v * math.sin(th)
    tiempo = (vy + math.sqrt(vy * vy + 2.0 * GRAVEDAD * altura_m)) / GRAVEDAD
    return vx * tiempo


def altura_analitica(angulo_grados, altura_m=0.0):
    """Altura máxima sin arrastre. Devuelve m sobre el suelo."""
    vy = velocidad_inicial() * math.sin(math.radians(angulo_grados))
    return altura_m + vy * vy / (2.0 * GRAVEDAD)


def simular_trayectoria(angulo_grados, con_arrastre=True, altura_m=ALTURA_SALIDA_M, dt=0.0005):
    """Integra el vuelo con RK4 hasta tocar el suelo.

    Parámetros: ángulo en grados, si incluye arrastre, altura de salida
    y paso temporal en s. Devuelve dict con puntos (t, x, y, vx, vy),
    alcance en m, altura máxima en m y tiempo de vuelo en s.
    """
    v = velocidad_inicial()
    th = math.radians(angulo_grados)
    estado = [0.0, altura_m, v * math.cos(th), v * math.sin(th)]
    c = coeficiente_arrastre() if con_arrastre else 0.0

    def derivada(s):
        """Derivada del estado [x, y, vx, vy] con arrastre cuadrático."""
        rapidez = math.hypot(s[2], s[3])
        return [s[2], s[3], -c * rapidez * s[2], -GRAVEDAD - c * rapidez * s[3]]

    puntos = [(0.0, estado[0], estado[1], estado[2], estado[3])]
    t = 0.0
    altura_max = altura_m
    while (estado[1] > 0.0 or t == 0.0) and t < 30.0:
        k1 = derivada(estado)
        k2 = derivada([estado[i] + 0.5 * dt * k1[i] for i in range(4)])
        k3 = derivada([estado[i] + 0.5 * dt * k2[i] for i in range(4)])
        k4 = derivada([estado[i] + dt * k3[i] for i in range(4)])
        estado = [estado[i] + dt * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6.0
                  for i in range(4)]
        t += dt
        altura_max = max(altura_max, estado[1])
        puntos.append((t, estado[0], estado[1], estado[2], estado[3]))
    # Interpola el cruce con el suelo entre los dos últimos puntos.
    t1, x1, y1 = puntos[-2][0], puntos[-2][1], puntos[-2][2]
    t2, x2, y2 = puntos[-1][0], puntos[-1][1], puntos[-1][2]
    frac = y1 / (y1 - y2) if y1 != y2 else 0.0
    alcance = x1 + frac * (x2 - x1)
    tiempo = t1 + frac * (t2 - t1)
    return {"puntos": puntos, "alcance_m": alcance,
            "altura_max_m": altura_max, "tiempo_s": tiempo}


# ---------------------------------------------------------------------------
# Cuerpos rígidos 2D propios: bloques rectangulares + proyectil circular.
# Impulsos secuenciales con fricción de Coulomb y corrección posicional.
# ---------------------------------------------------------------------------

@dataclass
class Bloque:
    """Bloque rectangular rígido. Posición del centro en m, ángulo en rad."""
    x: float
    y: float
    ancho: float
    alto: float
    masa: float
    vx: float = 0.0
    vy: float = 0.0
    angulo: float = 0.0
    omega: float = 0.0
    color: int = 0
    x0: float = field(default=0.0)
    y0: float = field(default=0.0)

    def __post_init__(self):
        """Guarda la posición inicial para medir el desplazamiento."""
        self.x0, self.y0 = self.x, self.y

    @property
    def inercia(self):
        """Momento de inercia de una placa rectangular, kg·m²."""
        return self.masa * (self.ancho ** 2 + self.alto ** 2) / 12.0

    def esquinas(self):
        """Devuelve las 4 esquinas en coordenadas del mundo, en m."""
        ca, sa = math.cos(self.angulo), math.sin(self.angulo)
        pts = []
        for dx, dy in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            lx, ly = dx * self.ancho, dy * self.alto
            pts.append((self.x + lx * ca - ly * sa, self.y + lx * sa + ly * ca))
        return pts

    def velocidad_en(self, px, py):
        """Velocidad del punto material (px, py) del bloque, en m/s."""
        rx, ry = px - self.x, py - self.y
        return (self.vx - self.omega * ry, self.vy + self.omega * rx)

    def aplicar_impulso(self, jx, jy, px, py):
        """Aplica un impulso (jx, jy) en N·s en el punto (px, py)."""
        self.vx += jx / self.masa
        self.vy += jy / self.masa
        rx, ry = px - self.x, py - self.y
        self.omega += (rx * jy - ry * jx) / self.inercia


@dataclass
class Proyectil:
    """Esfera rígida que golpea la torre. Posición en m, velocidad en m/s."""
    x: float
    y: float
    vx: float
    vy: float
    masa: float = MASA_KG
    radio: float = RADIO_PROYECTIL_M

    def velocidad_en(self, px, py):
        """Velocidad del centro (se ignora el giro propio), en m/s."""
        return (self.vx, self.vy)

    def aplicar_impulso(self, jx, jy, px, py):
        """Aplica un impulso al centro de la esfera, en N·s."""
        self.vx += jx / self.masa
        self.vy += jy / self.masa


def construir_torre(centro_x=27.0):
    """Construye la torre: 3 pisos de pilares con dintel y coronación.

    Parámetro: x del centro de la torre en m. Devuelve lista de Bloque.
    Altura total ≈ 4,9 m; el impacto a 27° llega a la parte alta de altura.
    """
    bloques = []
    y = 0.0
    color = 0
    for piso in range(3):
        # Dos pilares verticales por piso.
        for lado in (-1.15, 1.15):
            bloques.append(Bloque(centro_x + lado, y + 0.50, 0.52, 1.00, 0.9, color=color % 3))
            color += 1
        # Bloque central de relleno en los dos primeros pisos.
        if piso < 2:
            bloques.append(Bloque(centro_x, y + 0.25, 1.15, 0.50, 0.7, color=color % 3))
            color += 1
        y += 1.00
        # Dintel horizontal que une los pilares.
        bloques.append(Bloque(centro_x, y + 0.18, 3.1, 0.36, 1.0, color=color % 3))
        color += 1
        y += 0.36
    # Coronación: dos bloques y una cumbrera.
    bloques.append(Bloque(centro_x - 0.62, y + 0.23, 1.15, 0.46, 0.6, color=1))
    bloques.append(Bloque(centro_x + 0.62, y + 0.23, 1.15, 0.46, 0.6, color=2))
    bloques.append(Bloque(centro_x, y + 0.46 + 0.18, 1.5, 0.36, 0.55, color=0))
    return bloques


def _punto_en_bloque(px, py, b):
    """Si el punto está dentro del bloque, devuelve (profundidad, nx, ny).

    La normal apunta hacia fuera por la cara más cercana. Si el punto
    está fuera devuelve None.
    """
    ca, sa = math.cos(-b.angulo), math.sin(-b.angulo)
    dx, dy = px - b.x, py - b.y
    lx = dx * ca - dy * sa
    ly = dx * sa + dy * ca
    if abs(lx) >= b.ancho / 2.0 or abs(ly) >= b.alto / 2.0:
        return None
    pen_x = b.ancho / 2.0 - abs(lx)
    pen_y = b.alto / 2.0 - abs(ly)
    # Normal local de la cara más cercana, girada al mundo.
    if pen_x < pen_y:
        nlx, nly, pen = (1.0 if lx > 0 else -1.0), 0.0, pen_x
    else:
        nlx, nly, pen = 0.0, (1.0 if ly > 0 else -1.0), pen_y
    ca2, sa2 = math.cos(b.angulo), math.sin(b.angulo)
    return pen, nlx * ca2 - nly * sa2, nlx * sa2 + nly * ca2


def _contactos(bloques, proyectil):
    """Genera contactos (a, b, px, py, nx, ny, penetración).

    La normal apunta de a hacia b; b puede ser None (suelo, normal +y
    sobre a). Incluye esquina-suelo, esquina-bloque y esfera-bloque/suelo.
    """
    lista = []
    for b in bloques:
        for px, py in b.esquinas():
            if py < 0.0:
                lista.append((b, None, px, py, 0.0, 1.0, -py))
    for i, a in enumerate(bloques):
        for b in bloques[i + 1:]:
            if abs(a.x - b.x) > 2.2 or abs(a.y - b.y) > 2.2:
                continue
            for px, py in a.esquinas():
                hit = _punto_en_bloque(px, py, b)
                if hit:
                    pen, nx, ny = hit
                    lista.append((b, a, px, py, nx, ny, pen))
            for px, py in b.esquinas():
                hit = _punto_en_bloque(px, py, a)
                if hit:
                    pen, nx, ny = hit
                    lista.append((a, b, px, py, nx, ny, pen))
    if proyectil is not None:
        p = proyectil
        if p.y < p.radio:
            lista.append((p, None, p.x, p.y - p.radio, 0.0, 1.0, p.radio - p.y))
        for b in bloques:
            if abs(p.x - b.x) > 2.2 or abs(p.y - b.y) > 2.2:
                continue
            ca, sa = math.cos(-b.angulo), math.sin(-b.angulo)
            dx, dy = p.x - b.x, p.y - b.y
            lx = dx * ca - dy * sa
            ly = dx * sa + dy * ca
            cx = max(-b.ancho / 2.0, min(b.ancho / 2.0, lx))
            cy = max(-b.alto / 2.0, min(b.alto / 2.0, ly))
            ddx, ddy = lx - cx, ly - cy
            dist = math.hypot(ddx, ddy)
            if dist < p.radio:
                if dist < 1e-9:
                    nlx, nly, pen = 0.0, 1.0, p.radio
                else:
                    nlx, nly, pen = ddx / dist, ddy / dist, p.radio - dist
                ca2, sa2 = math.cos(b.angulo), math.sin(b.angulo)
                nx = nlx * ca2 - nly * sa2
                ny = nlx * sa2 + nly * ca2
                px = b.x + cx * ca2 - cy * sa2
                py = b.y + cx * sa2 + cy * ca2
                lista.append((b, p, px, py, nx, ny, pen))
    return lista


def _resolver_contacto(contacto, restitucion=0.08, friccion=0.55):
    """Resuelve un contacto con impulso normal + fricción de Coulomb.

    Convención: la normal va de a hacia b; b=None es el suelo (masa
    infinita y normal hacia arriba sobre a).
    """
    a, b, px, py, nx, ny, pen = contacto
    if b is None:
        # Suelo: empuja a a hacia arriba.
        vax, vay = a.velocidad_en(px, py)
        vn = vax * nx + vay * ny
        rx, ry = px - a.x, py - a.y
        rn = rx * ny - ry * nx
        inercia = getattr(a, "inercia", float("inf"))
        masa_ef = 1.0 / (1.0 / a.masa + rn * rn / inercia)
        if vn < 0.0:
            jn = -(1.0 + restitucion) * vn * masa_ef
            a.aplicar_impulso(jn * nx, jn * ny, px, py)
            # Fricción tangencial.
            tx, ty = -ny, nx
            vax, vay = a.velocidad_en(px, py)
            vt = vax * tx + vay * ty
            rt = rx * ty - ry * tx
            masa_t = 1.0 / (1.0 / a.masa + rt * rt / inercia)
            jt = max(-friccion * jn, min(friccion * jn, -vt * masa_t))
            a.aplicar_impulso(jt * tx, jt * ty, px, py)
        a.y += pen * 0.6
        return
    vax, vay = a.velocidad_en(px, py)
    vbx, vby = b.velocidad_en(px, py)
    rvx, rvy = vbx - vax, vby - vay
    vn = rvx * nx + rvy * ny
    rax, ray = px - a.x, py - a.y
    rbx, rby = px - b.x, py - b.y
    ran = rax * ny - ray * nx
    rbn = rbx * ny - rby * nx
    ia = getattr(a, "inercia", float("inf"))
    ib = getattr(b, "inercia", float("inf"))
    masa_ef = 1.0 / (1.0 / a.masa + 1.0 / b.masa + ran * ran / ia + rbn * rbn / ib)
    if vn < 0.0:
        jn = -(1.0 + restitucion) * vn * masa_ef
        a.aplicar_impulso(-jn * nx, -jn * ny, px, py)
        b.aplicar_impulso(jn * nx, jn * ny, px, py)
        tx, ty = -ny, nx
        vax, vay = a.velocidad_en(px, py)
        vbx, vby = b.velocidad_en(px, py)
        vt = (vbx - vax) * tx + (vby - vay) * ty
        rat = rax * ty - ray * tx
        rbt = rbx * ty - rby * tx
        masa_t = 1.0 / (1.0 / a.masa + 1.0 / b.masa + rat * rat / ia + rbt * rbt / ib)
        jt = max(-friccion * jn, min(friccion * jn, -vt * masa_t))
        a.aplicar_impulso(-jt * tx, -jt * ty, px, py)
        b.aplicar_impulso(jt * tx, jt * ty, px, py)
    # Corrección posicional repartida por masa inversa.
    total_inv = 1.0 / a.masa + 1.0 / b.masa
    corr = pen * 0.5
    a.x -= nx * corr * (1.0 / a.masa) / total_inv
    a.y -= ny * corr * (1.0 / a.masa) / total_inv
    b.x += nx * corr * (1.0 / b.masa) / total_inv
    b.y += ny * corr * (1.0 / b.masa) / total_inv


def simular_torre(angulo_grados=27.0, duracion_s=7.0, dt=1.0 / 480.0, con_proyectil=True):
    """Simula el impacto contra la torre y su derrumbe.

    El proyectil vuela con arrastre hasta la torre y luego participa
    como cuerpo rígido circular. Devuelve dict con fotogramas de estado
    cada 1/120 s, instante y velocidad de impacto, y bloques caídos
    (desplazados más de 0,5 m o girados más de 25°).
    """
    bloques = construir_torre()
    v = velocidad_inicial()
    th = math.radians(angulo_grados)
    proyectil = Proyectil(0.0, ALTURA_SALIDA_M, v * math.cos(th), v * math.sin(th))
    c = coeficiente_arrastre()
    fotogramas = []
    t = 0.0
    impacto = None
    paso_salida = max(1, int(round((1.0 / 120.0) / dt)))
    paso = 0
    while t < duracion_s:
        # Gravedad (+ arrastre solo para el proyectil en vuelo).
        for b in bloques:
            b.vy -= GRAVEDAD * dt
        if con_proyectil:
            rapidez = math.hypot(proyectil.vx, proyectil.vy)
            proyectil.vx -= c * rapidez * proyectil.vx * dt
            proyectil.vy -= (GRAVEDAD + c * rapidez * proyectil.vy) * dt
        # Contactos: varias pasadas de impulsos por subpaso.
        for _ in range(6):
            contactos = _contactos(bloques, proyectil if con_proyectil else None)
            if impacto is None and con_proyectil:
                for ct in contactos:
                    if ct[1] is proyectil:
                        impacto = {"t_s": t, "x_m": proyectil.x, "y_m": proyectil.y,
                                   "rapidez_ms": math.hypot(proyectil.vx, proyectil.vy)}
                        break
            for ct in contactos:
                _resolver_contacto(ct)
        # Integración de posiciones con amortiguación leve.
        for b in bloques:
            b.x += b.vx * dt
            b.y += b.vy * dt
            b.angulo += b.omega * dt
            b.vx *= 0.9995
            b.omega *= 0.998
            if abs(b.vx) < 0.01 and abs(b.vy) < 0.01 and abs(b.omega) < 0.01:
                b.vx = b.vy = b.omega = 0.0
        if con_proyectil:
            proyectil.x += proyectil.vx * dt
            proyectil.y += proyectil.vy * dt
        t += dt
        paso += 1
        if paso % paso_salida == 0:
            fotogramas.append({
                "t": t,
                "bloques": [(b.x, b.y, b.angulo, b.ancho, b.alto, b.color) for b in bloques],
                "proyectil": (proyectil.x, proyectil.y) if con_proyectil else None,
            })
    caidos = sum(1 for b in bloques
                 if math.hypot(b.x - b.x0, b.y - b.y0) > 0.5 or abs(b.angulo) > math.radians(25))
    return {"fotogramas": fotogramas, "impacto": impacto,
            "bloques_total": len(bloques), "bloques_caidos": caidos,
            "bloques_final": bloques}


def resumen():
    """Devuelve las cifras medidas del modelo para textos y SPEC."""
    datos = {
        "masa_kg": MASA_KG, "k_n_m": K_LIGA, "estiramiento_m": ESTIRAMIENTO_M,
        "fuerza_n": fuerza_liga(ESTIRAMIENTO_M),
        "energia_j": energia_elastica(ESTIRAMIENTO_M),
        "v0_ms": velocidad_inicial(),
        "v0_kmh": velocidad_inicial() * 3.6,
    }
    for ang in (30, 45, 60):
        sim = simular_trayectoria(ang, con_arrastre=True)
        datos[f"alcance_{ang}_m"] = sim["alcance_m"]
        datos[f"altura_{ang}_m"] = sim["altura_max_m"]
        datos[f"tiempo_{ang}_s"] = sim["tiempo_s"]
    sin = simular_trayectoria(45, con_arrastre=False)
    datos["alcance_45_sin_arrastre_m"] = sin["alcance_m"]
    datos["altura_45_sin_arrastre_m"] = sin["altura_max_m"]
    return datos


if __name__ == "__main__":
    for clave, valor in resumen().items():
        print(f"{clave}: {valor:.4f}")
