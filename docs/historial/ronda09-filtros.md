# Ronda 9: rango de 15 min + FVG en el Dow y filtros con tramo de confirmación (20 nov 2026)

Pregunta: ¿la mejor pista de la ronda 8 (V3, rango 9:30–9:45 + FVG, borde cercano, objetivo 2R)
aguanta como para meterla al bot de demo?

## 1. Dow (Dukascopy `usa30idxusd`, jun 2020–oct 2026)

Mismas reglas, sin cambiar nada. Spread real en sesión 2,25 puntos (el modelo pone 3,5). Límites de
riesgo ×12 (escala del Dow), fijados antes de correr. Minutos extremos revisados: son noticias reales
(9 abr 2025, 13 sep 2022, aperturas de domingo).

| Estrategia | Operaciones | Sin costo | Spread real | Modelo |
|---|---:|---:|---:|---:|
| V3 rango 15 min + FVG | 452 | +0,095 | +0,025 | +0,019 (t 0,3) |
| V2 Londres + FVG | 250 | −0,009 | −0,045 | −0,056 |

V3 casi en cero en el Dow; V2 negativa (se descarta).

## 2. Filtros (protocolo en `scripts/ronda9_filtros.py`, fijado antes de correr)

S&P 500, Nasdaq 100 y Dow juntos. Elegir con 2020-06 a 2023-12; confirmar con 2024-01 a 2026-10. El t se
calcula con un promedio por día porque los tres índices se mueven juntos. Regla para elegir: mejora de
+0,05 R o más, n ≥ 150 y t ≥ 1,5. Regla para confirmar: R > 0, t ≥ 1,65 y mejor que la base.

| Filtro | R 2020–23 | t | R 2024–26 | t |
|---|---:|---:|---:|---:|
| Base (sin filtro) | +0,079 (796) | 0,97 | −0,002 (610) | 0,32 |
| F1 rango ancho | +0,065 | 0,57 | +0,055 | 0,71 |
| F2 rango estrecho | +0,092 | 1,05 | −0,055 | −0,34 |
| F3 a favor de ayer | −0,047 | −0,28 | +0,016 | −0,24 |
| F4 a favor del hueco | +0,096 | 0,78 | −0,017 | −0,11 |
| F5 contra el hueco | +0,064 | −0,10 | +0,013 | −0,28 |
| F6 a favor de la media de 20 días | +0,113 | 0,80 | +0,017 | 0,35 |
| F7 volatilidad alta | +0,032 | 0,34 | −0,007 | −0,11 |
| F8 entrada antes de 10:10 | +0,017 | 0,02 | −0,024 | −0,19 |

Ningún filtro cumple la regla para ser elegido. La base en 2024–2026, por índice: S&P −0,011, Nasdaq
+0,028, Dow −0,025.

## Conclusión

La ventaja de V3 se concentró en 2020–2023 y en los años recientes es cero. Junto con el Dow casi plano,
esto la baja de "mejor pista" a "no se sostiene". No se agrega al bot. Lo único con evidencia sigue
siendo la compra de caídas en índices de EE. UU. (ya en el bot).
