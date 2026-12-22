# Resortera con física real — Reox Lab

Vídeo vertical 9:16 (1080×1920, 30 fps, 45,0 s) que simula una resortera
gigante con física propia en Python: ley de Hooke, energía elástica,
tres ángulos de lanzamiento a igual energía, arrastre aerodinámico
contra vacío e impacto contra una torre de bloques con cuerpos rígidos
propios (impulsos secuenciales con fricción; pymunk no está instalado en
el equipo local y no se usó).

## Parámetros propios declarados

| Parámetro | Valor |
|---|---|
| Masa del proyectil (esfera) | 1,0 kg |
| Diámetro de la esfera | 0,20 m |
| Constante elástica de la liga, k | 1 500 N/m |
| Estiramiento máximo | 0,55 m |
| Fuerza máxima, F = k·x | 825 N |
| Energía elástica, E = ½·k·x² | 226,9 J |
| Velocidad de salida (liga ideal) | 21,3 m/s = 76,7 km/h |
| Altura de la horquilla | 1,6 m |
| Arrastre | Cd = 0,47, ρ = 1,225 kg/m³, cuadrático |
| Torre | centro a 27 m, 14 bloques, ≈ 4,9 m de alto |

Supuesto declarado: la liga es ideal y toda su energía pasa a energía
cinética del proyectil. El arrastre sí actúa durante el vuelo.

## Cifras medidas en la simulación

| Ángulo | Alcance con arrastre | Altura máxima |
|---|---|---|
| 30° | 34,3 m | 6,7 m |
| 45° | 36,5 m | 11,5 m |
| 60° | 30,8 m | 16,2 m |

A 45° sin arrastre el alcance sería 47,8 m: el aire roba 11,3 m.
El disparo contra la torre va a 27°, impacta a 16,0 m/s contra la parte
alta y derriba 6 de los 14 bloques.

## Archivos

- `fisica.py` — modelo: Hooke, energía, RK4 con arrastre y solver de
  cuerpos rígidos 2D propio para la torre.
- `test_fisica.py` — tests: energía, alcance analítico v²·sen(2θ)/g
  contra RK4 sin arrastre, efecto del arrastre, torre estable sin
  impacto y derrumbe con impacto.
- `render.py` — dibujo con PIL y mux con ffmpeg; audio instrumental
  normalizado a −14 LUFS.
- `audio/ace-step-resortera.toml` — configuración de la música generada
  con generación local de música en local (instrumental, semilla 20270214).
- `assets/logo-v2.png` — logo v2 circuito dorado de Reox Lab.

## Uso

```bash
python3 test_fisica.py          # tests del modelo
python3 fisica.py               # cifras medidas
python3 render.py --muestra 0.4,6.2,30,43.5   # fotogramas de control
python3 render.py               # vídeo completo con audio
```

Simulado con Python. Música instrumental generada localmente.
