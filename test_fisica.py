"""Tests del modelo: energía, alcance analítico vs simulado y torre.

Se ejecutan con pytest o directamente: python3 test_fisica.py
"""
import math

import fisica as f


def test_hooke_y_energia():
    """F = k·x y E = ½·k·x² con los parámetros declarados."""
    assert abs(f.fuerza_liga(0.55) - 825.0) < 1e-9
    assert abs(f.energia_elastica(0.55) - 226.875) < 1e-9
    # La energía cinética de salida iguala a la elástica (liga ideal).
    ec = 0.5 * f.MASA_KG * f.velocidad_inicial() ** 2
    assert abs(ec - f.energia_elastica(f.ESTIRAMIENTO_M)) < 1e-9


def test_alcance_sin_arrastre_contra_analitico():
    """RK4 sin arrastre desde el suelo reproduce v²·sen(2θ)/g."""
    for ang in (30, 45, 60):
        sim = f.simular_trayectoria(ang, con_arrastre=False, altura_m=0.0)
        analitico = f.alcance_analitico(ang, altura_m=0.0)
        assert abs(sim["alcance_m"] - analitico) < 0.02, (ang, sim["alcance_m"], analitico)
        altura = f.altura_analitica(ang, altura_m=0.0)
        assert abs(sim["altura_max_m"] - altura) < 0.02, (ang, sim["altura_max_m"], altura)


def test_45_es_el_maximo_sin_arrastre():
    """A igual energía, 45° da el mayor alcance sin arrastre."""
    alcances = [f.alcance_analitico(a) for a in (30, 45, 60)]
    assert alcances[1] > alcances[0] and alcances[1] > alcances[2]
    # 30° y 60° empatan sin arrastre desde la misma altura de salida ≈.
    assert abs(f.alcance_analitico(30, 0.0) - f.alcance_analitico(60, 0.0)) < 1e-9


def test_arrastre_acorta_el_alcance():
    """Con arrastre el alcance cae de forma medible a 45°."""
    con = f.simular_trayectoria(45, con_arrastre=True)
    sin = f.simular_trayectoria(45, con_arrastre=False)
    assert con["alcance_m"] < sin["alcance_m"] - 5.0
    assert con["altura_max_m"] < sin["altura_max_m"]


def test_torre_estable_sin_impacto():
    """Sin proyectil la torre se mantiene en pie 3 s simulados."""
    res = f.simular_torre(duracion_s=3.0, con_proyectil=False)
    assert res["bloques_caidos"] == 0
    for b in res["bloques_final"]:
        assert math.hypot(b.x - b.x0, b.y - b.y0) < 0.15


def test_impacto_derrumbala():
    """El proyectil a 27° golpea la torre y caen varios bloques."""
    res = f.simular_torre(duracion_s=7.0, con_proyectil=True)
    assert res["impacto"] is not None
    assert res["impacto"]["rapidez_ms"] > 10.0
    assert res["bloques_caidos"] >= 5, res["bloques_caidos"]


if __name__ == "__main__":
    for nombre, fn in sorted(globals().items()):
        if nombre.startswith("test_"):
            fn()
            print(f"OK {nombre}")
    print("Todos los tests en verde.")
