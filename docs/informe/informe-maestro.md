---
proyecto: fxbot
tipo: informe maestro
actualizado: 2026-12-13
estado: bot en demo; laboratorio cerrado en la ronda 13; auditoría hecha el 5 dic
tags: [trading, forex, python, metatrader5, auditoria]
---

# fxbot: informe maestro (5 dic 2026)

Documento único con todo lo que se ha hecho en el proyecto: qué es el sistema, qué se probó en las 12
rondas de investigación, qué resultados dio cada una, cómo va el bot en la cuenta demo, qué errores
aparecieron, qué decisiones se tomaron y qué queda abierto. Las notas de detalle de cada ronda están
en `historial/` (copias exactas de los documentos de trabajo).

Para auditar: ver [00 LEEME - auditoria con Claude Code](leeme-auditoria.md).

> **Actualización del 13 dic 2026.** Este informe se escribió el 5 dic, antes de la auditoría. Después
> pasaron cuatro cosas que cambian partes de abajo:
>
> 1. **Auditoría** ([auditoria-2026-12-05.md](auditoria-2026-12-05.md)): verificó 38 afirmaciones de este
>    informe (H1–H38). Corrige tres: (a) la compra de caídas **sí tuvo una señal real el 16 nov** y el
>    broker la rechazó (código 10017), así que la sección 6.2 se equivoca al decir que "es normal"; (b)
>    la compra de caídas **no pasó su propio protocolo** de confirmación (t 1,84 y 0,62 por tramos) y se
>    promovió viendo el total; (c) eran 110 pruebas, no 108 (hoy 112+). También encontró que el 4 dic el
>    bot estuvo ciego ~23 h sin avisar porque no reconectaba a MetaTrader.
> 2. **Mejoras al bot** (rama `auditoria-2026-12-05`, ya en `main`): latido y reconexión con alertas
>    ntfy, resúmenes pendientes, compra de caídas con reintentos y aviso de rechazos, parche 0.4.2 y
>    pruebas de no mirar el futuro para las reglas diarias.
> 3. **Ronda 13** ([criterios](../historial/ronda13-criterios.md), [resultado](../historial/ronda13-resultado.md)):
>    tendencia larga + carry en 21 mercados, 1999–2021, criterios escritos antes. **No pasa**: la mejor
>    (tendencia de 12 meses) da Sharpe 0,49 pero Sharpe deflactado 0,79 < 0,95; el tramo sellado no se
>    abrió. Carry vuelve a perder. Necesitaría ~10.000 USD para respetar lotes mínimos.
> 4. **Metas chicas con varias posiciones** (video "HF AI Bot", `scripts/prueba_metas_chicas.py`):
>    cuentas de 33–50 USD con mucho apalancamiento y cierres de 0,5–3 USD. Con datos de 1 minuto se
>    queman entre el 56 % y el 100 % de las cuentas en 20 días hábiles (EUR/USD y US500); en oro con
>    velas de 1 hora solo "gana" si se supone que la meta se toca antes que el stop dentro de la vela.
>    **No funciona.**
>
> Catálogo de todas las estrategias probadas: [ESTRATEGIAS.md](../ESTRATEGIAS.md).

---

## 1. Qué es el proyecto

**Objetivo de Alejandro**: un bot que opere solo ("que trabaje mientras duermo"), que pida poco
mantenimiento, que analice gráficos (zonas de stops / liquidez), aprenda de sus pérdidas y esté al
tanto de noticias. Acepta ganancias pequeñas mientras sean ganancias. Capital real disponible: unos
**50 USD**. Plan: practicar en cuenta demo y pasar a dinero real solo si cumple un criterio.

**Dos piezas en Python** (versión 0.4.1, en `C:\Users\d.molano\Documents\FXbot041\fxbot`):

1. **Laboratorio** (`fxbot/fxbot/*.py`): prueba estrategias sobre datos históricos.
   - `data.py` carga velas, `sessions.py` reloj de sesiones, `costs.py` modelo de costos minorista
     (spread por sesión, recargo de swap), `sim.py` simulador minuto a minuto (stop antes que objetivo,
     entrada al bid/ask), `strategies.py` reglas de minutos, `daily.py` reglas diarias, `pairs.py`
     pares, `gold.py` oro, `events.py` noticias, `screen.py` y `research.py` buscadores de hipótesis,
     `nulltest.py` prueba contra entradas al azar, `validation.py` walk-forward / Monte Carlo /
     sensibilidad, `metrics.py`, `report.py` + `report_template.html` (reporte HTML).
2. **Bot de práctica** (`fxbot/fxbot/live/`): opera en MetaTrader 5 demo con las reglas del laboratorio.
   - `run.py` (arranque y bucle), `engine.py` (paso por minuto), `broker.py` y `mt5.py` (conector MT5),
     `indices.py` (compra de caídas en índices), `journal.py` (bitácora SQLite), `review.py`
     (resumen diario a las 17:00 NY y "corrección de rumbo"), `news.py` (calendario de noticias),
     `calendario.py` (calendario HTML de ganancias y pérdidas).

**Pruebas automáticas**: 110 en la versión del PC (el informe decía 108; la auditoría las contó) (`tests/`), incluidas pruebas contra mirar el futuro
(`test_no_lookahead.py`), resumen robusto y calendario. Una versión anterior del sandbox tenía 125.

**Documentación dentro del código**: `README.md`, `docs/DEMO.md` (guía del bot), `docs/MANUAL.md`,
`docs/RONDA3.md`, `docs/videos_notas.md`, `docs/ejemplo_resumen.md`.

**Comando para arrancar el bot** (desde `Documents\FXbot041\fxbot`, con MetaTrader 5 abierto):

```powershell
.\.venv\Scripts\python.exe -m fxbot.live.run --config config.toml
```

---

## 2. Conclusión de la investigación en una línea

En 12 rondas (~140 hipótesis, más de 500 variantes) **nada en forex sobrevive a los costos de un
broker minorista**; sin costos las reglas dan casi cero, o sea que no traen información de dirección.
**La única candidata es la compra de caídas en índices de EE. UU. al cierre**, con una ventaja modesta
que además aparece solo desde ~2000.

---

## 3. Método (reglas de juego que se fijaron)

- La métrica objetivo es la **expectativa después de costos** (R por operación o % neto), no el % de
  acierto.
- Parámetros fijados **antes** de correr; si una regla se afinó después de ver datos, se dice.
- Protocolo por etapas: descubrimiento → confirmación → reserva (tramos de años no vistos).
  Umbrales típicos: t ≥ 2,0 para elegir, t ≥ 1,65 para confirmar.
- Controles: niveles corridos o entradas al azar (prueba nula).
- Criterio para pasar a dinero real: **300 operaciones o más, promedio positivo con rango probable
  sobre cero y factor de ganancia ≥ 1,3**.
- En demo los frenos solo **registran**; la corrección es la revisión diaria (pedido de Alejandro).
- Al bot solo entra lo que pasa la prueba con tramo de confirmación.

**Auditoría interna del método (ronda 6)**: costos por sesión, entrada al bid/ask, stop antes que
objetivo, datos no vistos y controles están bien. Se buscó sesgo en contra: sin costos las reglas de
niveles dan −0,04 a +0,11 R y el control da lo mismo; las reglas de días (costo mínimo) tampoco pasan
por el carry. Se atrapó y corrigió una **fuga de información** en la ronda 4 (rango de Asia usado
dentro de la sesión daba +0,33 R falso) y otra en la ronda 8 (orden puesta antes de confirmar el
cambio de estructura).

---

## 4. Historial de rondas (resumen)

| Ronda | Fecha | Qué se probó | Resultado | Veredicto |
|---|---|---|---|---|
| 1 | nov 2026 | Forex minutos 2005–2020, 4 pares: barrida y reversión, ruptura rango Asia, reversión en Asia, deriva horaria (79.625 operaciones) | −0,158 / −0,112 / −0,138 / −0,011 R; 0 de 60 variantes ganan | Pierde |
| 2 | nov 2026 | 32 hipótesis de sesiones y días en forex, oro e índices | Ninguna pasa; noche en índices positiva con costo de futuros pero menos que mantener | Pierde |
| 3 | nov 2026 | 9 reglas diarias publicadas en 24 mercados + ideas de videos (cambio de mes, tendencia en oro, ruptura en oro, pares, gas/maíz) | Tendencia Sharpe 0,65 antes de costos → 0,14 con financiación CFD. **Compra de caídas en índices EE. UU.: +0,62 / +0,25 / +1,11 por tramos** | Candidata: caídas |
| 4 | 16 nov | Modelo que califica señales (meta-etiquetado, 42.600 op. de entrenamiento, 26.943 de examen); números redondos (Osler 2003) | Ordena bien, acerca a cero (mejor 10 %: −0,021 / +0,022 / −0,064 R), no pasa a positivo. Números redondos = niveles cualesquiera | Empate en el mejor caso |
| 5 | 16 nov | Emergentes (MXN, ZAR, TRY, PLN), carry, tendencia, 2020–2026 con datos MT5 y tasas BIS | Ninguna de 8 reglas pasa las tres etapas; carry se come la tendencia en emergentes. Caídas US500: t 2,6–4,4 | Caídas reconfirmada |
| 6 | 16 nov | Área de valor (perfil de volumen, video 6) + auditoría del método | Ninguna forma llega a t 2 | Pierde |
| 7 | 19 nov | Reglas de ronda 1 en 2020–2026, 8 pares, Dukascopy bid/ask (tramo nunca visto) | −0,204 / −0,086 / −0,189 R; sin costo +0,01 a +0,03 R | Confirma ronda 1 |
| 8 | 19 nov | 8 videos + 1 imagen (Silver Bullet, Londres+FVG, rango 15 min+FVG, OCO apertura, caja, día anterior, escalonada, doble piso) en forex, S&P, Nasdaq | Forex todo negativo. V3 en índices +0,09 R (t 1,4) y +0,07 R (t 1,1) | Pista V3 |
| 9 | 20 nov | V3 en el Dow + 8 filtros con protocolo de confirmación | Dow +0,019 R; base 2020–23 +0,079 R → 2024–26 −0,002 R; ningún filtro pasa | V3 descartada |
| 10 | 20 nov | 8 reglas semanales con COT, tasas e inflación, 7 monedas, 1999–2026 | Ninguna pasa la primera etapa | Pierde |
| 11 | 27 nov | Cadenas de Markov (video) y Monte Carlo rápido; calendario de P&G para el bot | Markov en forex −1,7 a −3,4 % anual; en S&P = comprar y mantener con más costo | Pierde; se agregó calendario |
| 12 | 27 nov | Monte Carlo de la compra de caídas para el tamaño | S&P 2016–26: +0,36 %/op., 70 % acierto; Nasdaq antes de 2000 pierde incluso sin costos | Ventaja de época; tamaño no la mejora |

Detalle completo de cada ronda: `historial/` (ver sección 10).

### 4.1 La candidata: compra de caídas en índices de EE. UU.

Regla (en `fxbot/live/indices.py`): comprar al cierre cuando **RSI(2) < 10** y el precio está **sobre la
media de 200 días**; vender cuando cierra sobre la media de 5 días; stop de emergencia 10 %; salida
máxima a los 28 días. Revisa una vez al día a las 15:55 NY.

| Fuente | Periodo | Operaciones | Acierto | Neto por operación | t |
|---|---|---:|---:|---:|---:|
| Datos laboratorio (ronda 3) | 2005–2026 | 460 | 73 % | +0,41 % | — |
| US500 diario MT5 (ronda 5) | 2012–2026 | 126 | — | +0,50 % | 4,4 |
| US500 1 hora MT5 (ronda 5) | 2019–2026 | 62 | 81 % | +0,60 % | 2,6 |
| USTEC 1 hora MT5 (ronda 5) | 2022–2026 | — | — | +0,78 % | 3,0 |
| S&P FRED (ronda 12) | 2016–2026 | 80 | 70 % | +0,36 % | — |
| Nasdaq Composite FRED (ronda 12) | 1971–2026 | 416 | — | +0,00 % | — |

Reservas registradas: se afinó después de ver datos (QQQ/VTI hasta 2026); 2014–2020 flojo (2017–20
−0,09 %); solo EE. UU.; S&P y Nasdaq no son pruebas independientes; **antes de 2000 perdía incluso sin
costos** (ventaja que depende de la época); gana poco frente a comprar y mantener (~2–6 % anual contra
12–13 %) porque está en el mercado ~11–17 % del tiempo.

Monte Carlo (S&P 2016–2026, cuentas de 5 años): exposición 50 % → 1,6 % anual mediana, caída máxima
peor 5 % de 6,4 %; 100 % → 3,1 % y 12,6 %; 200 % → 6,2 % y 24,1 %. Probabilidad de terminar 5 años en
pérdida: 6–7 %. Con datos del Nasdaq 1971–2026: ~50 %.

**No cabe en 50 USD reales** con este broker: lote mínimo US500 0,1 ≈ 750 USD de exposición; el stop de
10 % son ~75 USD.

### 4.2 Lo más cercano a cero en forex (pistas, no candidatas)

- Deriva horaria con reaprendizaje anual: −0,011 R (ronda 1).
- Señales del 10 % mejor calificado por el modelo: −0,021 a +0,022 R (ronda 4, t 0,4).
- Ruptura de Londres en cruces de yen 2020–2026: −0,013 R (rango −0,054 a +0,029), positiva solo en
  2022 y encontrada mirando resultados (ronda 7).

### 4.3 Lo que nunca se probó y por qué

- Footprint / flujo de órdenes (video 1): no hay volumen real en forex al contado; requiere futuros de
  pago.
- Operar noticias: requiere datos de sorpresa y ejecución en segundos.
- Hacer de creador de mercado: imposible con broker minorista.

---

## 5. Datos disponibles

| Dato | Dónde | Cobertura |
|---|---|---|
| Velas 1 min bid/ask, 8 pares + S&P 500 + Nasdaq 100 + Dow (Dukascopy) | `C:\Users\d.molano\Documents\datos_m1` (CSV, ~1,8 GB solo forex) | jun 2020 – oct 2026 |
| Historia exportada de MT5 (velas diarias desde 1992–2013 según par, 1 hora desde 2019) | `FXbot041\fxbot\historia_mt5.zip` | hasta nov 2026 |
| Resultados de rondas 1–3/5 | `FXbot041\fxbot\resultados\` (`results.json`, `reporte.html`, `caidas_operaciones.csv`, `diario*.json`, `pares.json`, `sens_*.csv`, `screen.json`, `holdout_night.json`) | — |
| Bitácora del bot | `FXbot041\fxbot\practica\bitacora.sqlite` | 16 nov – 4 dic 2026 |
| Resúmenes diarios del bot | `FXbot041\fxbot\practica\resumenes\*.md` | 8 días |
| Calendario P&G | `FXbot041\fxbot\practica\calendario_pyg.html` | — |
| COT CFTC, 39 series FRED, inflación y tasas BIS 12 países | Estaban en el sandbox de Claude (`datos_externos/`); **no están en el PC** | hasta nov 2026 |
| Minutos 2005–2020, 4 pares (precio medio, Parquet) | **Perdidos** (sandbox anterior) | — |

Fuentes alcanzables desde un entorno con internet: FRED (sin clave), BIS (`stats.bis.org`, mensual),
API CFTC (`publicreporting.cftc.gov`, datasets `gpe5-46if` y `6dca-aqww`). Dukascopy se baja con
`dukascopy-node`.

---

## 6. El bot en demo: estado al 5 dic 2026

**Cuenta**: MetaQuotes-Demo, tipo Hedge, arrancó con 1.000 USD. Hoy **925,54 USD** (−7,4 %).

**Config actual** (`config.toml`): 8 pares (EUR/USD, GBP/USD, AUD/USD, USD/CAD, USD/JPY, EUR/JPY,
AUD/JPY, EUR/GBP), `estrategias = ["reversion_asia"]` (la barrida salió el 30 nov; dejó de operar desde
el reinicio del 2 dic), riesgo 0,5 % por operación, `indices = ["SPX500_USD"]` con exposición 50 % y stop
10 %, frenos en modo "registrar", pausa automática por contexto activada (mínimo 30 señales, t ≤ −2).

### 6.1 Resultados acumulados (bitácora, 96 operaciones cerradas)

| Estrategia | Operaciones | R total | R por operación | Acierto | USD demo |
|---|---:|---:|---:|---:|---:|
| Reversión en Asia | 78 | −7,83 | −0,100 | 52,6 % | −33,62 |
| Barrida y reversión | 18 | −8,96 | −0,498 | 16,7 % | −40,84 |
| **Total** | **96** | **−16,79** | **−0,175** | — | **−74,46** |

Factor de ganancia 0,66 (se pide ≥ 1,3). Rango probable del promedio: −0,358 a +0,005 R. **No cumple
el criterio.** Coincide con el laboratorio (Asia −0,14 a −0,19 R; barrida −0,16 a −0,20 R).

Por día: 16 nov +0,30 R · 17 nov +2,30 · 18 nov −4,98 · 30 nov −0,42 · 1 dic −8,84 · 2 dic −0,92 ·
3 dic −4,22. Por salida: 47 stops (−1 R), 41 objetivos (+0,77 R media), 8 por hora límite (−0,18 R media).

Geometría de la reversión en Asia: objetivo ≈ +0,67 R contra stop −1 R → necesita ~60 % de acierto
para empatar; en demo acierta 52,6 %.

Frenos que se habrían activado (solo registrados): 6 pérdidas seguidas (30 nov), caída acumulada de
15,2 → 19,4 R, pérdida diaria de −4,2/−4,3 R (3 dic). La pausa automática nunca se activó (tabla
`pausas` vacía): ningún contexto junta 30 señales.

Spreads de la demo: 0,2–0,7 pips, deslizamiento a favor (−0,1 pips). **Más favorables que una cuenta
real**: las ganancias en demo no prueban nada.

### 6.2 Compra de caídas en el bot: nunca ha operado

9 revisiones diarias de SPX500 en la bitácora, **0 operaciones**: 6 "sin caída fuerte o sin tendencia",
2 "sin precio o sin historia diaria suficiente" (17 nov y 4 dic), 1 "el broker rechazó la orden: 10017
Trade disabled" (16 nov). **Corrección de la auditoría: el 16 nov sí había señal (RSI(2) 9,55, precio sobre la media de 200) y el 10017 la perdió.** Con ~8 señales al año sería normal no ver señal en 3 semanas, pero
los dos "sin precio" y el "Trade disabled" merecen revisión.

### 6.3 Señales omitidas

149 señales omitidas por "ya hay una operación abierta de esta estrategia". En los resúmenes, las
omitidas habrían dado +9,78 R el 30 nov y −5,27 R el 3 dic (columna `shadow_r` de `signals`). 6 omitidas
por noticias de alto impacto (BOJ Ueda, RBA Bullock).

### 6.4 Disponibilidad

El bot corre solo cuando el PC y MetaTrader están encendidos: 10 arranques entre el 16 nov y el 3 dic, y
días sin operar (19, 21–26, 28–29 nov). Correrlo en la nube (Azure, Windows B1s gratis 12 meses) quedó
pendiente de decidir. MT5 para iPhone no corre Python.

---

## 7. Errores y arreglos

| Fecha | Error | Causa | Estado |
|---|---|---|---|
| 17 nov 22:00 UTC | `TypeError: the JSON object must be str ... not float` en el resumen diario; 555 errores; el bot dejó de operar ~9 h | `json.loads` sobre la columna `post` vacía (NaN) y reintento cada minuto dentro de `Engine.step()` | Arreglado 20 nov: `_js()` en `review.py`; `engine.py` anota el error una vez y sigue; `tests/test_resumen_robusto.py` |
| 16 nov | Tamaño de índices: lote mínimo US500 0,1 ≈ 75 % de la cuenta; símbolos "M" de MetaQuotes no son más chicos | Broker | Resuelto en config (`indices = ["SPX500_USD"]`). Parche 0.4.2 opcional (omitir si el lote mínimo supera la exposición máxima) **enviado pero no consta instalado** |
| **4 dic 22:00 UTC** | **`AttributeError: 'NoneType' object has no attribute 'equity'` en el resumen diario** | Probablemente MT5 devolvió `None` en la información de la cuenta (terminal cerrado o desconectado) | **Nuevo, sin arreglar.** El bot no se cayó gracias al arreglo del 20 nov, pero no hay resumen del 4 dic |

Copias de seguridad que dejó el usuario: `engine.py.antes-del-arreglo`, `review.py.antes-del-arreglo`,
`run.py.antes-del-calendario` (en `fxbot\live\`). La carpeta vieja `Documents\FXbot` está desordenada y
se puede borrar.

---

## 8. Decisiones tomadas

- Practicar primero en demo; dinero real solo con el criterio de la sección 3.
- Frenos en demo solo registran (pedido explícito de Alejandro).
- Alejandro quería insistir en forex y subir el lote en las buenas oportunidades; eso equivale al modelo
  que califica señales, que hoy alcanza para empatar, no para ganar.
- Duplicar posiciones en la misma entrada = subir el lote: multiplica el promedio, no lo cambia.
- EUR/COP descartado (spread y liquidez); USDCOP, USDBRL, CNH, HKD, SGD fuera por datos malos.
- 27 nov: sale la barrida (peor en laboratorio y en demo); queda reversión en Asia solo para juntar
  datos, más la compra de caídas.
- Alejandro dijo **"no más videos"** tras la ronda 12; aceptó que los fondos indexados son la vía más
  confiable a largo plazo.
- Está bien apagar el bot los fines de semana; arrancarlo el domingo antes de las 17:00 NY.

---

## 9. Qué queda abierto (al 5 dic)

1. Arreglar el error del resumen del 4 dic (`NoneType ... equity`).
2. Revisar por qué la compra de caídas dio "sin precio" y "Trade disabled".
3. Decidir si el bot sigue en demo solo para juntar datos, si se monta en Azure o si se cierra.
4. Opcional: modelo que califica señales como filtro y tamaño variable en la demo.
5. Opcional: datos de futuros con volumen para probar footprint.
6. Recuperar reproducibilidad: los scripts de las rondas 4–12 no están en el PC (ver sección 11).

---

## 10. Notas de detalle (copias exactas de los documentos de trabajo)

- [fxbot-estado 14-20 nov](../historial/rondas01-05-estado-20nov.md): estado maestro anterior, con rondas 1 a 5 en detalle.
- [ronda06 auditoria y area de valor](../historial/ronda06-area-de-valor-y-auditoria.md)
- [ronda07 minutos 2020-2026](../historial/ronda07-minutos-2020-2026.md)
- [datos externos y bot 19 nov](../historial/datos-externos-y-bot-19nov.md)
- [ronda08 videos](../historial/ronda08-videos.md)
- [ronda09 filtros](../historial/ronda09-filtros.md)
- [ronda10 semanal COT tasas inflacion](../historial/ronda10-semanal-cot-tasas-inflacion.md)
- [ronda11 markov y calendario](../historial/ronda11-markov-y-calendario.md)
- [ronda12 montecarlo caidas](../historial/ronda12-montecarlo-caidas.md)
- [ronda13 criterios](../historial/ronda13-criterios.md) y [ronda13 resultado](../historial/ronda13-resultado.md)
- [auditoría del 5 dic](auditoria-2026-12-05.md)

---

## 11. Límites conocidos (importante para auditar)

- **Reproducibilidad**: en el PC está el código 0.4.1 (laboratorio + bot) y los resultados de rondas 1–3/5.
  Los scripts de las rondas 4 a 12 (`ronda7_m1.py`, `convertir_dukascopy.py`, `fxbot/videos.py`,
  `ronda8_videos.py`, `ronda9_filtros.py`, `ronda10_semanal.py`, `ronda11_markov.py`,
  `ronda12_montecarlo.py`, `fxbot/valuearea.py`, `fxbot/emerging.py`, modelo de meta-etiquetado) **se
  corrieron en sandboxes de Claude que ya no existen y no están en el PC**. Los números de esas rondas
  solo están en estos informes.
- ~~No hay control de versiones~~: desde el 5 dic hay git y desde el 13 dic el repo privado `Proyecto-Forex` en GitHub.
- Minutos 2005–2020 perdidos; minutos 2020–2026 sí están en `datos_m1`.
- Spreads de materias primas y bonos son supuestos; el spread ECN de Dukascopy es 40–60 % del modelo
  minorista en forex.
- ~140 hipótesis probadas: con tantas pruebas, algún resultado positivo puede ser suerte (comparación
  múltiple). La candidata se afinó viendo datos.
