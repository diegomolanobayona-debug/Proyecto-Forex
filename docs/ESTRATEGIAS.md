# Catálogo de estrategias probadas (rondas 1 a 13 + metas chicas)

Actualizado: 13 dic 2026. Cada fila es una estrategia o hipótesis que se probó con datos. Las reglas se
fijaron **antes** de correr, salvo donde se dice lo contrario. Resultados **después de costos de un
broker minorista** salvo que diga "bruto".

**Columna "Código":**
- ✅ está en este repo y se puede volver a correr.
- 🔁 se reconstruyó en la auditoría (5 dic) con los datos que hay.
- ❌ el script se corrió en un entorno de Claude que ya no existe. Las reglas y los números están en
  `docs/historial/`, pero el código no. Hay que reescribirlo para repetir la prueba.

**Unidades:** R = lo que se arriesga en una operación (−1 R = salta el stop). "t" = estadístico t del
promedio (≥ 2 suele exigirse para descubrir y ≥ 1,65 para confirmar).

**Resumen:** de ~150 hipótesis y más de 500 variantes, **ninguna pasa el protocolo completo**. La
única que se mantuvo como pista es la **compra de caídas en índices de EE. UU.** (ronda 3/5/12), y la
auditoría mostró que tampoco pasó su confirmación. Lo más parecido a algo real además de eso: la
tendencia de 12 meses de la ronda 13 (no pasa el Sharpe deflactado).

---

## Ronda 1: forex de minutos (2005–2020, 4 pares, 79.625 operaciones)

Código: ✅ `fxbot/strategies.py` (simulador `fxbot/sim.py`, eventos `fxbot/events.py`). Detalle:
`docs/README-tecnico-v04.md` y `docs/historial/rondas01-05-estado-20nov.md`.

| Estrategia | Reglas | Resultado | Veredicto |
|---|---|---|---|
| **S1 Barrida de liquidez y reversión** (`barrida_reversion`) | Entre 02:00 y 11:00 NY, cuando el precio barre un nivel (máx/mín de Asia o del día anterior) y cierra de vuelta adentro, operar en contra. Stop tras el extremo + 1 pip; objetivo 2R; riesgo 5–40 pips; no entrar después de 12:00; cierre 16:00 NY | −0,158 R, acierto 29 %, PF 0,83 | Pierde |
| **S2 Ruptura del rango asiático en Londres** (`ruptura_londres`) | Órdenes stop a ambos lados del rango de Asia (mín. 10 pips) durante Londres; stop en la mitad del rango; objetivo 2R; cierre 16:00 NY | −0,112 R, acierto 32 %, PF 0,88 | Pierde |
| **S3 Reversión a la media en Asia** (`reversion_asia`) | 20:00–02:00 NY, velas de 5 min: si el cierre sale de media(20) ± 2 desviaciones, apostar al regreso. Objetivo = la media; stop = 1,5 × esa distancia; salida 03:00 NY | −0,138 R, acierto 51 %, PF 0,78 | Pierde (le gana al azar, no al spread) |
| **S4 Deriva horaria** (`deriva_horaria`) | Cada año se miran los 5 anteriores; se operan los bloques de 1 h con \|t\| ≥ 2,5 si su ganancia esperada supera 2× el costo | −0,011 R, PF 0,89 | Empate, no ventaja |
| Sensibilidad | 60 variantes de parámetros de barrida y Asia (`resultados/sens_*.csv`) | 0 de 60 ganan | — |

## Ronda 2: sesiones y días (32 hipótesis, forex, oro, cruces e índices)

Código: ✅ `fxbot/screen.py` (catálogo en la función `catalog()`). Resultados: `resultados/screen.json`.
Protocolo: descubrimiento hasta 2013 con t ≥ 3 (se probaban 30 a la vez), confirmación desde 2014.
Entrada y salida a horas fijas, sin stop ni objetivo.

| Familia | Hipótesis | t neto (descubrimiento) |
|---|---|---|
| Sesión a sesión (forex) | C1 Asia→Londres, C2 Londres→mañana NY, C3 mañana→tarde NY, C4 día→última hora, C5 NY→Asia siguiente, C6 día→día siguiente; cada una en versión "todos los días" (a) y "solo movimientos grandes" (b) | entre −17,9 y −0,2 (las 12 negativas) |
| Varios días (forex) | B1 3 días→siguiente, B2 5 días→siguiente, B3 semana→siguiente | −3,2 / −2,8 / −0,8 |
| Tendencia (forex) | A20, A60, A250 (tendencia de 20, 60 y 250 días) | 0,0 / 0,6 / −0,3 |
| Banda diaria (forex) | E20 (20 días, 2 desv.), E60 (60 días, 1,5 desv.) | −0,3 / 0,3 |
| Índices intradía | I1 día→última media hora, I2 primera→última media hora, I7 primera media hora→resto, I6a/b hueco de apertura→sesión | −0,8 a −0,3 |
| Índices día y noche | **I3 tener el índice solo de noche (16:00→09:30)**, I4 solo de día | 0,5 (bruto 3,2) / −0,9 |
| Índices varios días | I5a/b día→día siguiente, IA60 / IA200 tendencia, IE20 banda | −1,1 a 1,2 |

**Ninguna pasa.** La noche en índices da positivo con costo de futuros, pero rinde menos que mantener el
índice todo el tiempo.

## Ronda 3: reglas de días, pares e ideas de los videos (24 mercados)

Código: ✅ `fxbot/daily.py` (reglas T1–S2), `fxbot/gold.py`, `fxbot/pairs.py`. ❌ la versión "al
cierre" de la compra de caídas (la de 460 operaciones) **no está**: `daily.py` solo tiene la versión de
las 11:00 NY. Detalle: `docs/RONDA3.md`.

| Id | Regla (fuente) | Sharpe bruto → neto (2005–2013) | Veredicto |
|---|---|---|---|
| T1 | Tendencia de 12 meses (Moskowitz, Ooi y Pedersen 2012) | 0,35 → −0,16 | Pierde por financiación CFD |
| T2 | Tendencia de 3 meses | 0,61 → −0,01 | Pierde |
| T3 | Tendencia combinada 1/3/6/12 meses (Hurst, Ooi y Pedersen 2017) | 0,65 → 0,14 | Pierde |
| T4 | Canal 55/20 (Tortugas) | 0,32 → −0,08 | Pierde |
| T5 | Cruce de medias 50/200 | 0,35 → −0,12 | Pierde |
| M1 | Compra de caídas RSI(2) a las 11:00 NY en 7 índices (Connors y Alvarez 2009) | 0,32 → 0,24 | No pasa (versión fijada de antemano) |
| M2 | Reversión de 5 días | −0,27 → −0,75 | Pierde |
| S1 | Cambio de mes en índices (Ariel 1987) | 0,54 → 0,43 (t 1,3); por tramos +0,43 / −0,25 / +0,30 | No se sostiene |
| S2 | Estacionalidad del mismo mes (Keloharju y otros 2016) | −0,09 → −0,55 | Pierde |
| Oro | Ruptura de rango con filtros de tendencia y tamaño (video 2, robot RANGE_BREAKOUT_XAUUSD) | +0,11 R (2005–13) → −0,08 R (2014–20) | No se sostiene |
| Oro | Tendencia en oro (video 3) | +0,74 → 0,00 por tramos | No se sostiene |
| Pares | Arbitraje estadístico por pares con vida media (video 5): 10 pares, 90 variantes | ninguno gana | Pierde |
| Otros | Gas natural (reversión) y maíz (estacionalidad) del video 3 | no | Pierde |
| **Candidata** | **Compra de caídas en índices de EE. UU. al cierre**: RSI(2) < 10 y precio sobre la media de 200 días; vende al cerrar sobre la media de 5 días; stop 10 %; máx. 28 días | 460 operaciones 2005–2026, acierto 73 %, +0,41 % neto por operación | Pista (se eligió **después** de ver datos; ver auditoría) |

## Ronda 4: modelo que califica señales y números redondos

Código: ❌ (meta-etiquetado y números redondos). Detalle en `docs/historial/rondas01-05-estado-20nov.md`.

| Estrategia | Reglas | Resultado | Veredicto |
|---|---|---|---|
| Meta-etiquetado sobre S1, S2, S3 | Modelo entrenado con 42.600 operaciones (2005–2013) que califica cada señal con volatilidad, tendencia en 5 escalas, rangos, hora, par, números redondos y tamaño del stop; examen con 26.943 (2014–2020) | 10 % mejor calificado: Asia −0,021 R, ruptura +0,022 R (t 0,4), barrida −0,064 R | Acerca a cero, no gana |
| Tamaño variable según calificación | Más lote a las mejores señales | −0,056 R (Asia), −0,017 R (ruptura) | No gana |
| Números redondos (Osler 2003) | Rebote o cruce en niveles cada 50 pips contra niveles corridos 23 pips | rebote −0,20 vs −0,16 R; cruce −0,13 vs −0,09 R | No aportan |

## Ronda 5: emergentes, carry y 2020–2026

Código: ❌ `emerging.py`; 🔁 compra de caídas con datos de MT5: `scripts/reconstruir_caidas.py`.

| Estrategia | Reglas | Resultado | Veredicto |
|---|---|---|---|
| 5 reglas de tendencia en 13 desarrolladas + MXN, ZAR, TRY, PLN, oro, plata | Protocolo descubrimiento 2006–13 / confirmación 2014–20 / reserva 2021–26 | Solo tendencia en oro y plata pasa el descubrimiento; no confirma | Pierde |
| Reversión de 5 días | igual | no pasa | Pierde |
| 2 reglas de carry (tasas BIS) | Largo la moneda de tasa alta | Emergentes t −0,5 / −2,9 / +0,3; desarrolladas t 1,5 solo en 2021–26 | Pierde |
| Compra de caídas con datos MT5 | Regla de la ronda 3 | US500 D1 2012–26: 126 op., +0,48 %, t 4,2 (2017–20 −0,11 %); US500 H1 2019–26: 62 op., +0,57 %; US30 +0,29 %; USTEC H1 +0,78 % | Consistente, no independiente |

## Ronda 6: área de valor (perfil de volumen, video 6)

Código: ❌ `valuearea.py`. Detalle: `docs/historial/ronda06-area-de-valor-y-auditoria.md`.

Perfil del día anterior con volumen de ticks, niveles VAH/VAL. Cuatro formas: ping-pong, subasta fallida
y test, ruptura y test, entrada al área y test, en 4 pares y oro. **Ninguna llega a t 2**; la mejor
(ruptura y test en oro, +0,28 R, t 1,95) da −0,16 R en 2014–2020.

## Ronda 7: reglas de la ronda 1 en 2020–2026 (Dukascopy bid/ask, 8 pares)

Código: ✅ las reglas (`fxbot/strategies.py`); ❌ el conversor `convertir_dukascopy.py` y `ronda7_m1.py`.
Barrida −0,204 R, ruptura −0,086 R, Asia −0,189 R. Sin costo +0,01 a +0,03 R. Pista sin valor:
ruptura de Londres en cruces de yen −0,013 R (positiva solo en 2022).

## Ronda 8: estrategias de 8 videos y una imagen (1 minuto, 2020–2026)

Código: ❌ `fxbot/videos.py` y `scripts/ronda8_videos.py`. Reglas completas en
`docs/historial/ronda08-videos.md`.

| Código | Estrategia | Forex | S&P 500 | Nasdaq 100 |
|---|---|---:|---:|---:|
| V1 | Silver Bullet (máx/mín 08–10 NY, barrida 10–11, cambio de estructura, primer FVG) | −0,27 | +0,10 (t 0,8) | −0,16 |
| V2 | Rango de Londres + FVG en la apertura de NY, objetivo 2R | −0,13 | +0,07 | +0,09 |
| V3 | Rango 9:30–9:45 + cierre de 5 min afuera + FVG, objetivo 2R | −0,16 | +0,09 (t 1,4) | +0,07 (t 1,1) |
| V4 | OCO en la apertura del Nasdaq (vela 9:20–9:25, órdenes a 1,5 ATR) | −0,19 | −0,20 | −0,20 |
| V5 | Caja del día anterior con vela de rechazo de 1 h | −0,11 | −0,03 | −0,10 |
| V6 | Día anterior tomado con cuerpo (sigue) o mecha (gira) | −0,04 (acierta 47,6 %) | −0,03 | −0,02 |
| V7 | Entrada escalonada (mitad al entrar, mitad a medio camino del stop) sobre V1–V5 | empeora casi todo | | |
| V8 | Doble piso/techo en velas de 1 h | −0,04 | 0,00 | −0,03 |

## Ronda 9: V3 en el Dow y 8 filtros con confirmación

Código: ❌ `scripts/ronda9_filtros.py`. V3 en el Dow +0,019 R (t 0,3). Base de los 3 índices: +0,079 R
(2020–23) → −0,002 R (2024–26). Filtros (rango ancho/estrecho, a favor de ayer, a favor/contra el hueco,
media de 20 días, volatilidad alta, entrada antes de 10:10): **ninguno cumple la regla para elegirse**.

## Ronda 10: reglas semanales con COT, tasas e inflación (7 monedas, 1999–2026)

Código: ❌ `scripts/ronda10_semanal.py`.

| Regla | Elegir (% anual, t) | Confirmar (% anual, t) |
|---|---|---|
| C1 seguir la posición neta de especuladores (COT Legacy) | +1,66 %, 1,10 | −1,07 %, −1,00 |
| C2 seguir el cambio semanal de esa posición | −2,06 %, −1,55 | −2,29 %, −2,29 |
| C3 contrario en extremos (percentil 90/10) | −1,67 %, −1,88 | +0,54 %, 0,96 |
| C4 seguir fondos apalancados (COT TFF) | +0,43 %, 0,22 | −1,75 %, −1,46 |
| C5 seguir gestores de activos (TFF) | +0,13 %, 0,08 | −0,76 %, −0,77 |
| T1 momento de la tasa de política (3 meses) | −1,11 %, −0,93 | +0,03 %, 0,03 |
| T2 tasa real (tasa − inflación) | +1,85 %, 1,19 | −1,56 %, −1,26 |
| T3 carry (control) | +2,35 %, 1,38 | −0,04 %, −0,04 |

Ninguna pasa la primera etapa.

## Ronda 11: cadenas de Markov (video)

Código: ❌ `scripts/ronda11_markov.py`. Comprar si P(sube | estado de hoy) > 0,5 con la tabla de
transición del tramo anterior. 7 monedas: −3,4 / −1,7 / −2,0 % anual (día / semana / mes). En el S&P se
vuelve "siempre comprado" = comprar y mantener con más costos. El video de Monte Carlo rápido (variables
antitéticas) es una técnica de cálculo, no una estrategia.

## Ronda 12: Monte Carlo de la compra de caídas

Código: 🔁 `scripts/ronda12_montecarlo.py` (necesita las series SP500 y NASDAQCOM de FRED). El tamaño
solo escala ganancia y caída. S&P 2016–26: +0,36 % por operación, 70 % acierto. **Nasdaq 1971–2026:
antes de 2000 perdía incluso sin costos** (ventaja de época). 50 % de exposición → ~1,6 % anual.

## Ronda 13: tendencia larga + carry (21 mercados, 1999–2021, criterios escritos antes)

Código: ✅ `scripts/ronda13_tendencia_carry.py`. Criterios: `docs/historial/ronda13-criterios.md`.
Resultados: `docs/historial/ronda13-resultado.md` y `resultados/auditoria/ronda13_desarrollo.csv`.

14 variantes: tendencia T63, T126, T252, Tcombo; carry por signo y 3+3; mezclas M (tendencia + carry) y
filtradas F (tendencia solo si el carry no va en contra). Mejor: **T252 Sharpe 0,49, t 2,4, gana en 4 de
4 tramos, pero Sharpe deflactado 0,79 < 0,95** y caída máxima −46 %. Carry pierde. No se abrió el tramo
sellado. Capital mínimo para lotes mínimos: ~9.800 USD.

## Metas chicas con varias posiciones (video "HF AI Bot", 5 dic)

Código: ✅ `scripts/prueba_metas_chicas.py`. Resultados: `resultados/auditoria/metas_chicas_*.csv` y
`metas_log*.txt`.

Varias posiciones a la vez, cada una se cierra al ganar 0,5–3 USD; las perdedoras se aguantan sin stop o
con stop lejano; cuenta de 33–50 USD con apalancamiento 200–2000×. 128 combinaciones por mercado, en
ventanas de 20 días hábiles.

| Mercado y datos | Cuentas quemadas en 20 días | Mediana final (de 50 USD) |
|---|---|---|
| EUR/USD, 1 minuto bid/ask | 83 % a 96 % | ≈ −49 USD |
| US500, 1 minuto bid/ask | 56 % a 100 % (mediana 80 %) | ≈ −49 USD |
| Oro, 1 hora, suponiendo stop antes que meta en la vela | 98 % a 100 % | ≈ −41 a −49 USD |
| Oro, 1 hora, suponiendo meta antes que stop ("optimista") | 0 % a 100 % | hasta +3.300 USD |

El acierto es alto (75–95 %) pero las pocas pérdidas queman la cuenta. Lo "ganador" en oro sale solo de
suponer el orden dentro de una vela de 1 hora, que con datos de minuto (EUR/USD, US500) no aparece.
**No funciona.**

## Lo que corre en el bot de demo (`fxbot/live/`)

| Estrategia | Estado | Demo 16 nov – 3 dic |
|---|---|---|
| `reversion_asia` (S3) en 8 pares | Activa en `config.toml` | 78 operaciones, −0,10 R (con spread minorista sería ≈ −0,19 R) |
| `barrida_reversion` (S1) | Quitada el 30 nov | 18 operaciones, −0,50 R |
| Compra de caídas en US500 (`fxbot/live/indices.py`) | Activa | 0 operaciones; la única señal real (16 nov) la rechazó el broker con 10017 |

## Nunca probado

- Footprint / flujo de órdenes (video 1): necesita volumen real con lado agresor (futuros CME, de pago).
- Operar noticias: necesita datos de sorpresa y ejecución en segundos.
- Hacer de creador de mercado: no es posible con un broker minorista.
