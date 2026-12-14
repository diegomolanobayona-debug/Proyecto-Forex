# Ronda 12: Monte Carlo de la compra de caídas para elegir el tamaño (27 nov 2026)

Script: `scripts/ronda12_montecarlo.py`. Regla del bot (`fxbot/live/indices.py`): compra al cierre con
RSI(2) < 10 y precio sobre la media de 200 días; vende cuando supera la media de 5 días; stop 10 %;
salida a los 28 días. Costos: 0,04 % de spread ida y vuelta + financiación del CFD (Fed + 2,5 % − 2 % de
dividendos) por los días que dura. Monte Carlo: 20.000 cuentas de 5 años con operaciones sacadas al azar
de la lista real.

## Operaciones históricas

- **S&P 500 (FRED, 2016–2026)**: 80 operaciones, 8,7 al año, acierto 70 %, +0,36 % neto por operación,
  peor −4,3 %, 5 días de media. Por año: 2017 +0,78, 2018 −1,10, 2019 0,00, 2020 +0,38, 2021 +1,05,
  2022 −1,51, 2023 +0,21, 2024 +0,94, 2025 +0,63, 2026 +0,52 (% por operación).
- **Nasdaq Composite (FRED, 1971–2026)**: 416 operaciones, +0,00 % neto por década en conjunto.

  | Década | Operaciones | Neto | Antes de costos | Acierto |
  |---|---:|---:|---:|---:|
  | 1970 | 56 | −0,83 % | −0,66 % | 43 % |
  | 1980 | 73 | −0,73 % | −0,50 % | 53 % |
  | 1990 | 91 | −0,02 % | +0,11 % | 55 % |
  | 2000 | 54 | +0,44 % | +0,53 % | 72 % |
  | 2010 | 81 | +0,32 % | +0,37 % | 72 % |
  | 2020 | 61 | +0,89 % | +0,97 % | 80 % |

  **Hallazgo nuevo**: antes de 2000 la regla perdía incluso sin costos. La reversión de corto plazo en
  índices de EE. UU. aparece desde ~2000. Es una ventaja que depende de la época y podría apagarse.

## Monte Carlo con el S&P 2016–2026 (cuenta de 5 años)

| Exposición por operación | Ganancia anual (mediana) | Peor 5 % anual | Caída máxima mediana | Caída máx. peor 5 % | Peor 1 % |
|---:|---:|---:|---:|---:|---:|
| 25 % | 0,8 % | −0,1 % | 1,5 % | 3,2 % | 4,4 % |
| 50 % | 1,6 % | −0,1 % | 3,0 % | 6,4 % | 8,6 % |
| 75 % | 2,4 % | −0,2 % | 4,5 % | 9,6 % | 12,7 % |
| 100 % | 3,1 % | −0,3 % | 6,0 % | 12,6 % | 16,5 % |
| 150 % | 4,7 % | −0,5 % | 9,0 % | 18,3 % | 23,9 % |
| 200 % | 6,2 % | −0,8 % | 12,0 % | 24,1 % | 31,1 % |

Probabilidad de terminar 5 años en pérdida: 6–7 % en todos los tamaños. Peor racha probable: 5 pérdidas
seguidas. Con los datos del Nasdaq 1971–2026 (incluye las décadas malas) la mediana es 0 % y la
probabilidad de perder en 5 años es ~50 %.

## Lectura

- El tamaño no cambia si la regla gana: solo escala ganancia y caída casi en proporción.
- Aun con 200 % de exposición (apalancada) da ~6 % anual con caídas de 24–31 %; comprar y mantener el
  S&P dio ~12–13 % anual en 2021–2026. La regla gana poco por estar en el mercado solo ~17 % del tiempo.
- En la demo (1.000 USD) el lote mínimo de US500 (0,1 ≈ 75 % del capital) manda: el bot opera al 75 %
  aunque la config diga 50 %. Con esa exposición: ~2,4 % anual, caída típica 4–5 %, mala 10–13 %.
- Se deja 50 % en la config; en demo da igual porque manda el lote mínimo.

## Cambios de config recomendados el 27 nov

`estrategias = ["reversion_asia"]` (sale la barrida, la peor en laboratorio y en demo) y mover las líneas
`indices` arriba de los comentarios de `[simbolos]` (si algún día se descomenta `[simbolos]`, quedarían
dentro de esa tabla).
