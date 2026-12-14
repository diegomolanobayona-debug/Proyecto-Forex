# Ronda 11: videos de Markov y Monte Carlo, y calendario de P&G del bot (27 nov 2026)

## Videos

- **36a5963a, cadenas de Markov** ("Quant finance from scratch", parte 57): el mercado salta entre
  estados (sube / baja) y el estado de mañana depende solo del de hoy, según una tabla de transición.
  Probado como regla (`scripts/ronda11_markov.py`, protocolo fijado antes): se estima la tabla en un tramo
  y se opera en el siguiente comprando si P(sube | estado de hoy) > 0,5.

  | Mercado | Periodo | % anual neto | t |
  |---|---|---:|---:|
  | 7 monedas (2013–2026) | día | −3,41 | −3,89 |
  | 7 monedas | semana | −1,73 | −1,62 |
  | 7 monedas | mes | −2,04 | −1,98 |
  | S&P 500 (2021–2026) | día / semana / mes | +10,5 / +10,6 / +10,3 | 1,5–1,7 |

  En forex la tabla no se repite de un tramo al otro (EUR mensual: P(sube | subió) 0,59 → 0,44). En el
  S&P, P(sube) es mayor que 0,5 en los dos estados, así que la regla queda "siempre comprado": es comprar y
  mantener (12,4–12,9 % anual) con más costos. La cadena de Markov sola no agrega nada; el mismo video
  dice que sirve como pieza de modelos de régimen más grandes.
- **f39802b4, Monte Carlo más rápido** (parte 54): variables antitéticas y variable de control para
  bajar el error de una simulación (precio de opciones). Es una técnica de cálculo, no una estrategia; no
  cambia si una regla gana o pierde.

## Calendario de ganancias y pérdidas

Pedido de Alejandro, inspirado en el calendario de P&L de una app de broker (captura de un trader de
opciones). `fxbot/live/calendario.py` lee `practica/bitacora.sqlite` y escribe
`practica/calendario_pyg.html`: lunes a viernes, verde/rojo por día con USD, R y número de operaciones,
totales por mes. Día = `plan_day` (día de forex que cierra a las 17:00 NY), solo operaciones cerradas.
`run.py` lo regenera después de cada resumen diario (dentro de un try, no frena al bot). Manual:
`python -m fxbot.live.calendario practica`. Pruebas: `tests/test_calendario.py` (2).

Con la bitácora al 27 nov: 16 nov +2,57 USD, 17 nov +9,90, 18 nov −23,36; total −10,89 USD, 34
operaciones. El bot no operó después del 18 nov (arrancó el 20 nov a las 19:16 UTC y no hay más
registros). Archivos enviados a Alejandro para copiar (`calendario.py` y `run.py` a `fxbot\live\`,
`test_calendario.py` a `tests\`).
