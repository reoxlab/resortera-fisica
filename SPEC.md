# SPEC — resortera-fisica

- Slug: `resortera-fisica`
- Publicación prevista: domingo 14 de febrero de 2027, 19:00 CST
  (hueco verificado por el orquestador; este encargo no crea crons ni
  toca tabla maestra, registro ni COLA).
- Formato: 1080×1920, 30 fps, 45,0 s exactos, H.264 + AAC.
- Marca: vino #80001E, dorado #CCA757, carbón #131315, Montserrat,
  logo v2 circuito dorado en cabecera desde el fotograma 0, pastilla
  «Simulado con Python», tarjeta final solo al cierre (42–45 s) con
  «¡Suscríbete!», «Ciencia y tecnología sin humo» y @reoxlab.
- Idioma y unidades: español, sistema métrico/SI, coma decimal.
- Sin narración, sin crédito de fuente, sin marcas ni assets ajenos:
  proyectil esférico genérico propio.
- Una cifra protagonista por plano.

## Estructura (esqueleto maestro §2.3 de la guía de marca)

| Tiempo | Plano |
|---|---|
| 0–3 s | Gancho: liga tensa que se suelta, «¿Cuánta energía guarda una liga?» |
| 3–9 s | Estirar la liga: 0,55 m → 825 N (Hooke) → 226,9 J, gráfica F–x |
| 9–18,5 s | 30°/45°/60° a igual energía: alcances y alturas medidos |
| 18,5–22,5 s | Código breve + vector velocidad + barras cinética/potencial |
| 22,5–29 s | Contraste con arrastre contra sin arrastre: el aire roba 11,3 m |
| 29–39 s | Apunte a 27°, cámara siguiendo al proyectil, impacto a 16,0 m/s y derrumbe en cámara lenta |
| 39–42 s | Veredicto sobre los escombros |
| 42–45 s | Tarjeta de suscripción |

## Modelo físico (propio, en Magi)

- Proyectil: esfera de 1,0 kg y 0,20 m de diámetro.
- Liga: k = 1 500 N/m, estiramiento 0,55 m, F = 825 N, E = 226,9 J,
  salida a 21,3 m/s (76,7 km/h) suponiendo liga ideal sin pérdidas.
- Vuelo: RK4, gravedad 9,81 m/s², arrastre cuadrático Cd = 0,47,
  ρ = 1,225 kg/m³. Salida desde 1,6 m de altura.
- Torre: 14 bloques de madera (centro a 27 m, ≈ 4,9 m de alto) con
  cuerpos rígidos 2D propios — impulsos secuenciales con fricción de
  Coulomb y corrección posicional, subpaso 1/480 s. Pymunk no está
  instalado en Magi; se declara el solver propio.
- Impacto a 27°: 16,0 m/s contra la parte alta; caen 6 de 14 bloques
  (desplazados > 0,5 m o girados > 25°). Sin impacto la torre es
  estable (desplazamiento máximo < 0,06 m en 3 s).

## Cifras medidas

| Ángulo | Alcance | Altura máxima | Tiempo de vuelo |
|---|---|---|---|
| 30° | 34,3 m | 6,7 m | 2,2 s |
| 45° | 36,5 m | 11,5 m | 3,0 s |
| 60° | 30,8 m | 16,2 m | 3,5 s |

45° sin arrastre: 47,8 m de alcance y 13,2 m de altura.

## Audio

ACE-Step 1.5 en Magi (configuración en `audio/ace-step-resortera.toml`,
instrumental techno épico, 132 bpm, semilla 20270214), 45 s,
normalizado a −14 LUFS con loudnorm de dos pasadas y fundido de salida.

## Verificación

- Tests verdes: energía, alcance/altura analíticos contra RK4 sin
  arrastre (tolerancia 0,02 m), arrastre acorta el alcance, torre
  estable e impacto que derriba.
- ffprobe 1080×1920, 30 fps, 45,0 s, audio presente.
- Mosaico de fotogramas leído personalmente antes del render final.
- MD5 del máster idéntico en Magi y en la VM.
