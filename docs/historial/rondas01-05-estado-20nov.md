# fxbot: estado y resultados (copia del documento de estado, última versión 20 nov 2026)

> Copia histórica. El estado vigente está en [01 Informe maestro fxbot](../informe/informe-maestro.md).

## Qué es

Dos piezas en Python:

1. **Laboratorio** para probar estrategias con datos históricos: velas de 1 minuto, reloj de
   sesión, modelo de costos, simulador minuto a minuto, prueba contra entradas al azar,
   buscadores de hipótesis (minutos, sesiones, días, pares), Monte Carlo, sensibilidad de
   parámetros, walk-forward, modelo que califica señales y reporte HTML.
2. **Bot de práctica** (`fxbot/live/`) que opera solo en una cuenta demo de MetaTrader 5 con
   las reglas del laboratorio y revisa sus errores cada día.

Pruebas automáticas: 108 en la versión 0.4.1 del PC (incluye 3 nuevas del 19 nov); la versión del
sandbox anterior tenía 125. Documentos: `docs/DEMO.md` (guía del bot), `docs/RONDA3.md`, `docs/MANUAL.md`.

## Estado del bot de práctica (al 20 nov)

- Cuenta MetaQuotes-Demo, tipo Hedge, 1.000 USD.
- **Instalado en `Documentos\FXbot041\fxbot`** (versión 0.4.1). La carpeta vieja
  `Documentos\FXbot` quedó desordenada y se puede borrar cuando la nueva arranque bien.
- **Operando desde el 16 nov.** Del 16 al 18 nov: 34 operaciones, −2,38 R (−0,07 R por operación),
  −10,89 USD de la demo. Detalle en [datos externos y bot 19 nov](datos-externos-y-bot-19nov.md).
- **Error JSON resuelto (20 nov)**: el resumen diario de las 17:00 NY se caía con operaciones sin
  lectura (`post` NaN) y, como se reintentaba cada minuto, el bot dejaba de operar. Alejandro copió el
  arreglo (`review.py`, `engine.py`, `tests/test_resumen_robusto.py`; copias `.antes-del-arreglo` al
  lado) y reinició el bot el 20 nov a las ~14:15 Bogotá. Comando para arrancar:
  `.\.venv\Scripts\python.exe -m fxbot.live.run --config config.toml` desde `Documentos\FXbot041\fxbot`.
- Forex: barrida y reversión, y reversión a la media en Asia, en 8 pares (EUR/USD, GBP/USD,
  AUD/USD, USD/CAD, USD/JPY, EUR/JPY, AUD/JPY, EUR/GBP). Pierden después de costos en el
  laboratorio (reconfirmado en 2020–2026, ronda 7); en demo sirven para comprobar la máquina y
  juntar datos.
- **Compra de caídas en índices de EE. UU.** (`fxbot/live/indices.py`): revisa una vez al día a las
  15:55 NY; stop de emergencia 10 %; cada posición vale 50 % del capital.
- **Tamaños en la demo (resuelto 16 nov)**: con 1.000 USD solo cabe el S&P 500. US500: lote
  mínimo 0,1 ≈ 753 USD (75 % de la cuenta; ≈ 0,1 USD por punto). USTEC: 0,1 ≈ 2.772 USD. Los símbolos
  "M" de MetaQuotes-Demo no son más chicos: US500M mínimo 1,0 ≈ 75.424 USD y USTECH100M ≈ 27.789 USD.
  Config correcta: `indices = ["SPX500_USD"]`, sin `[simbolos]` para índices.
- 0.4.2 (parche opcional enviado como `indices.py` y `run.py`; el sandbox de esa sesión ya no
  existe): el bot omite una compra de índice si el lote mínimo vale más que
  `indices_exposicion_maxima_pct` (100 %) del capital, lo anota como "omitida" y `--check` avisa.
- La demo de MetaQuotes tiene spreads de 0,2 a 0,7 pips (según la bitácora) y deslizamiento a favor:
  ganancias ahí no prueban nada.
- **Correr sin el PC**: el iPhone no sirve (MT5 para iOS no corre Python). La opción es una máquina
  Windows en la nube; Azure gratis da 750 h/mes de B1s Windows por 12 meses (1 GB de RAM, justo) y
  200 USD de crédito el primer mes. Pendiente de decidir.

## Resumen de la investigación

Diez rondas, unas 135 hipótesis y más de 500 variantes. El patrón: en forex de minutos y horas el
costo de operar es mayor que la ventaja; en reglas de días, la tendencia en emergentes gana en
precio pero el carry (o la financiación del CFD) se la come. Las estrategias de los videos (ronda 8)
tampoco sobreviven: la mejor (rango de 15 min + FVG en índices) se apaga en 2024–2026 (ronda 9).
Las reglas semanales con COT, tasas e inflación (ronda 10) tampoco pasan.

**Única candidata: compra de caídas en índices de EE. UU. al cierre** (ronda 3, reconfirmada en la
ronda 5 con datos de MetaTrader).

## Ronda 1: forex en minutos (2005–2020, 4 pares, 79.625 operaciones)

| Hipótesis | Operaciones | Acierto | R por operación | Factor de beneficio |
|---|---:|---:|---:|---:|
| Barrida de liquidez y reversión | 15.487 | 29% | −0,158 | 0,83 |
| Ruptura del rango asiático en Londres | 13.892 | 32% | −0,112 | 0,88 |
| Reversión a la media en Asia | 40.164 | 51% | −0,138 | 0,78 |
| Deriva horaria con reaprendizaje anual | 10.082 | 47% | −0,011 | 0,89 |

Sensibilidad de parámetros: 0 de 60 variantes de barrida y reversión en Asia ganan.

## Ronda 2: sesiones y días en forex, oro e índices

32 hipótesis; ninguna pasó. La noche en índices de EE. UU. da positivo con costos de futuros
pero rinde menos que mantener el fondo.

## Ronda 3: reglas de días, pares e ideas de los videos

24 mercados. 9 reglas diarias publicadas: ninguna llega a t 2 con costos de CFD; la tendencia
funciona antes de costos (Sharpe 0,65) y la financiación del CFD la apaga (0,14).

| Pista | 2005–2013 | 2014–2020 | 2020–2026 | Veredicto |
|---|---:|---:|---:|---|
| Cambio de mes, 7 índices | +0,43 | −0,25 | +0,30 | No se sostiene |
| Tendencia en oro (video 3) | +0,74 | 0,00 | ver ronda 5 | No se sostiene |
| Ruptura de rango en oro con filtros (video 2) | +0,11 R | −0,08 R | sin datos | No se sostiene |
| Compra de caídas, índices EE. UU., al cierre | +0,62 | +0,25 | +1,11 | Candidata |

Pares (video 5): 10 pares, 90 variantes, ninguno gana. Gas natural y maíz (video 3): no.
Footprint (video 1): sin probar, necesita volumen real de futuros.

**Candidata, en números**: 460 operaciones 2005–2026, acierto 73%, +0,41% por operación
después de costos, 15 de 22 años positivos, 3–4 días por operación, unas 7 al año por índice.
Con stop de 10%: +0,36% y ninguna pérdida mayor a 10% (se activa 8 veces de 460). Reservas: se
afinó después de ver datos (la versión a las 11:00 en 7 índices fue plana en 2014–2020),
2014–2020 flojo, solo EE. UU., ganancia modesta (4–5% anual con media cuenta por operación).

## Ronda 4: forex con modelo que califica señales, y números redondos (16 nov 2026)

**Modelo (meta-etiquetado)**: aprende con 42.600 operaciones de 2005–2013 y se examina con
26.943 de 2014–2020. Variables: volatilidad, tendencia en 5 escalas, rangos, posición en el
rango del día, hora, par, números redondos, tamaño del stop.

| Estrategia | Todas | 20 % mejor calificado | 10 % mejor calificado |
|---|---:|---:|---:|
| Reversión en Asia | −0,164 R | −0,039 R | −0,021 R |
| Ruptura del rango de Asia | −0,101 R | −0,006 R | +0,022 R (t 0,4) |
| Barrida y reversión | −0,182 R | −0,118 R | −0,064 R |

Ordena bien las señales (quintiles en escalera) y acerca dos estrategias a cero, sin pasar a
positivo. Tamaño variable según calificación: −0,056 R (Asia) y −0,017 R (ruptura).
Se atrapó una fuga de información (el rango de Asia usado dentro de la sesión daba +0,33 R
falso); quedó una prueba automática contra eso.

**Números redondos** (Osler 2003), niveles cada 50 pips contra control corrido 23 pips: no
rinden más que niveles cualesquiera (rebote −0,20 R contra −0,16 R; cruce −0,13 contra −0,09).

## Ronda 5: emergentes, carry y 2020–2026 (16 nov 2026)

Datos nuevos: velas diarias de MetaTrader (13 pares desarrollados, MXN desde 2007, ZAR 2006, TRY 2010,
PLN 2013, oro, plata, US500/US30/USTEC), velas de 1 hora desde ago 2019, y tasas de política reales
del BIS hasta oct 2026 (`fxbot/emerging.py`; la API `stats.bis.org` sí se alcanza desde el sandbox).
Fuera por datos malos: USDCOP (huecos y una vela basura), USDBRL, CNH, HKD, SGD.

8 reglas (5 tendencia, reversión de 5 días, 2 de carry) con protocolo fijado antes: descubrimiento
2006–2013 (t ≥ 2,0 y ≥ 60 % de mercados positivos), confirmación 2014–2020 (t ≥ 1,65), reserva
2021–2026. **Ninguna pasa las tres.** Solo tendencia en oro y plata pasa el descubrimiento (mercado
alcista 2008–2012), no se confirma y da t 0,4–0,9 en 2021–2026.

En emergentes la tendencia gana en precio (Sharpe +1,7 en 2021–2026) y el carry la deja en −1,0 a
−1,4 neto: comprar dólares contra lira, rand o peso paga la tasa de esa moneda cada noche. Carry puro
en emergentes: t −0,5 / −2,9 / +0,3 por etapas. En desarrolladas, carry t +1,5 solo en 2021–2026.

**Compra de caídas con datos de MetaTrader**: US500 1 hora 2019–2026, 62 operaciones, 81 % de
acierto, +0,60 % neto, t 2,6; US500 diario 2012–2026, 126 operaciones, +0,50 %, t 4,4 (2012–16
+0,62 %, 2017–20 −0,09 %, 2021–26 +0,73 %); US30 +0,29 % (t 2,2); USTEC 1 hora 2022–26 +0,78 % (t 3,0).
Es consistencia, no prueba independiente (la regla se afinó viendo QQQ/VTI hasta 2026). Unas 8
operaciones al año, 11 % del tiempo en el mercado, mucho menos que comprar y mantener.

## Rondas 6 a 10

Ver [ronda06 auditoria y area de valor](ronda06-area-de-valor-y-auditoria.md), [ronda07 minutos 2020-2026](ronda07-minutos-2020-2026.md), [ronda08 videos](ronda08-videos.md),
[ronda09 filtros](ronda09-filtros.md) y [ronda10 semanal COT tasas inflacion](ronda10-semanal-cot-tasas-inflacion.md).

## Decisiones (al 20 nov)

- El bot practica en demo primero; dinero real solo si cumple el criterio (300 operaciones o
  más, promedio positivo con rango probable sobre cero, factor de ganancia de 1,3 o más).
- En demo los frenos solo registran; la corrección de rumbo es la revisión diaria.
- Alejandro quiere insistir en forex y subir el lote en las buenas oportunidades: eso es el
  modelo que califica señales. Hoy alcanza para empatar, no para ganar.
- Duplicar operaciones (varias posiciones en la misma entrada) es lo mismo que subir el lote: no
  cambia el promedio por operación, solo lo multiplica.
- La métrica objetivo es la expectativa después de costos, no el porcentaje de acierto.
- Parámetros fijados antes de correr; cuando una regla se afina después de ver datos, se dice.
- Al bot solo entra lo que pasa la prueba con tramo de confirmación.
- EUR/COP descartado por spread y liquidez. Capital real disponible: unos 50 USD.

## Límites conocidos (al 20 nov)

- Minutos: 2005–mayo 2020 (4 pares, precio medio) y junio 2020–octubre 2026 (8 pares + S&P 500 +
  Nasdaq 100 + Dow, Dukascopy bid/ask, en el PC de Alejandro en `Documentos\datos_m1`). Los Parquet de
  2005–2020 estaban en un sandbox anterior que ya no existe. Con MetaTrader hay velas de 1 hora desde
  2019 y diarias desde 1992–2013 según el par.
- Spreads modelados (y recargos de swap); los de materias primas y bonos son supuestos. El spread
  ECN de Dukascopy es 40–60 % del modelo minorista en forex; en S&P y Nasdaq coincide con el modelo, en
  el Dow es menor (2,25 contra 3,5 puntos).
- Desde el sandbox se alcanzan FRED, BIS, la API de la CFTC y Hugging Face (transcripción de videos);
  Dukascopy no.
- Desde la sesión se pueden leer las carpetas del PC de Alejandro, pero no se dejó escribir en la del bot:
  los cambios de código se le envían como archivos.
- Conector de MetaTrader 5: `--check` real probado; órdenes en demo funcionando desde el 16 nov.
