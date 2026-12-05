# fxbot

Laboratorio para probar estrategias de forex con datos históricos antes de arriesgar un
peso: una granja de datos que detecta eventos (zonas de liquidez, barridas, rupturas), un
simulador con costos reales, una prueba contra entradas al azar y un reporte con gráficos.

Esta versión es **solo de investigación**. No se conecta a ningún bróker ni mueve dinero.

## Estado: 36 hipótesis probadas, una pista en índices

- **Ronda 1 (forex, operaciones de minutos):** 4 hipótesis, ninguna pasa.
- **Ronda 2 (sesión completa y varios días):** 32 hipótesis más en forex, oro, cruces e índices
  de EE. UU. Ninguna pasa el filtro de descubrimiento.
- **Pista:** tener los índices solo de noche (comprar al cierre, vender en la apertura) dio
  positivo en tres periodos con costos de futuros. No es una ventaja de trading: es el riesgo
  normal de la bolsa, y mantener el fondo todo el tiempo rindió más.

### Ronda 1

Primera corrida: 79.625 operaciones simuladas, velas de 1 minuto, 4 pares, de enero de 2005
a mayo de 2020, con spread y deslizamiento.

| Hipótesis | Operaciones | Acierto | R por operación | Factor de beneficio | Veredicto |
|---|---:|---:|---:|---:|---|
| Barrida de liquidez y reversión | 15.487 | 29% | −0,158 | 0,83 | No pasa |
| Ruptura del rango asiático en Londres | 13.892 | 32% | −0,112 | 0,88 | No pasa |
| Reversión a la media en Asia | 40.164 | 51% | −0,138 | 0,78 | No pasa |
| Deriva horaria con reaprendizaje anual | 10.082 | 47% | −0,011 | 0,89 | No pasa |

Lo que dicen los números:

- **Sin costos**, 11 de las 16 combinaciones de hipótesis y par dan positivo, la mejor con
  +0,06 R por operación. Hay algo de señal, pero es muy pequeña.
- **Con costos normales**, las 16 pierden. La pérdida media es de 0,7 a 1,7 pips por
  operación, que es más o menos lo que cuesta operar.
- La reversión a la media sí le gana a las entradas al azar en 3 de 4 pares: la regla tiene
  información real, pero no alcanza a pagar el spread.

Por eso todavía no hay bot en vivo: automatizar una estrategia con expectativa negativa es
automatizar la pérdida. El reporte completo queda en `resultados/reporte.html`.

### Ronda 2

El blocker de la ronda 1 fue el costo, así que aquí cada operación dura una sesión completa o
varios días. Para probar muchas ideas sin engañarse, el sentido de cada hipótesis se aprende
con datos hasta 2013 y el periodo 2014–2020 solo se abre para las que pasan (t neto de 3 o
más). No pasó ninguna de las 32.

- **Forex, oro y cruces (20 hipótesis):** ni antes de costos aparece una señal fuerte; el
  mayor t bruto fue 2,7 con efectos de menos de 1 pip.
- **Índices (12 hipótesis):** hay efectos reales antes de costos, pero pequeños.

Tres efectos de índices vienen de artículos académicos, así que se revisaron aparte con dos
modelos de costo. Ganancia neta media por operación, en puntos básicos (1 pb = 0,01%):

| Efecto | Costos | 2005–2013 | 2014–2020 | 2020–2026 (prueba final) |
|---|---|---:|---:|---:|
| Día → última media hora | CFD minorista | +1,0 (t 1,1) | −0,1 (t −0,1) | sin datos |
| Día → última media hora | Futuros micro | +1,8 (t 2,0) | +0,7 (t 0,8) | sin datos |
| Primera media hora → última | Futuros micro | +1,6 (t 1,7) | +0,1 (t 0,1) | sin datos |
| La noche (16:00 → 09:30) | CFD minorista | +0,1 (t 0,1) | +2,1 (t 1,2) | +2,3 (t 1,2) |
| La noche (16:00 → 09:30) | Futuros micro | +1,9 (t 1,2) | +3,8 (t 2,2) | +4,1 (t 2,2) |
| Referencia: mantener el fondo | — | | | +7,6 (t 2,5) |

Cómo leer la noche en índices:

- Con costos de futuros da cerca de 10% anual sobre el valor de la posición en 2020–2026, sin
  apalancamiento. Con costos de CFD queda en la mitad y no se distingue de cero.
- Mantener el fondo todo el tiempo dio cerca de 19% anual en ese mismo periodo.
- Pierde cuando la bolsa cae: −25% en 2008 y −19% en 2022. La peor noche de la prueba final
  fue de −5%.
- La prueba final usa precios diarios de los fondos VTI y QQQ de un repositorio público, sin
  verificar contra otra fuente.

## Ronda 3 (versión 0.4): reglas de días, pares y las ideas de los videos

Detalle completo en [docs/RONDA3.md](docs/RONDA3.md).

- **9 reglas publicadas de días y semanas en 24 mercados** (divisas, oro, índices, energía,
  granos y bonos). Con costos de CFD ninguna llega al listón. La tendencia funciona antes de
  costos, pero la financiación diaria del CFD la apaga.
- **Pares** (arbitraje estadístico, 10 pares, 90 variantes): ninguno gana después de costos.
- **Ruptura de rango en oro con filtros** (video 2): ganaba hasta 2013 y perdió todos los años
  de 2014 a 2020.
- **Una candidata:** comprar caídas fuertes de los índices de EE. UU. al cierre, con tendencia
  alcista. 460 operaciones en 2005–2026, 73 % de acierto, +0,41 % por operación después de
  costos, positiva en los tres tramos (2005–2013, 2014–2020 y 2020–2026). Se afinó después de
  ver datos y no tiene stop, así que queda como candidata para practicar en demo.
- **Herramientas nuevas** (`fxbot/validation.py`): Monte Carlo, sensibilidad de parámetros y
  walk-forward. Con ellas se comprobó que ninguna de 60 variantes de las dos estrategias que
  hoy practica el bot gana.

## Bot de práctica para cuenta demo (versión 0.3)

`fxbot/live/` es el bot que opera solo en una cuenta demo de MetaTrader 5. Usa las mismas reglas
del laboratorio, minuto a minuto, y cada día revisa sus errores. La guía paso a paso está en
[docs/DEMO.md](docs/DEMO.md).

- **Solo demo.** Si la cuenta abierta en MetaTrader 5 es real, no arranca; lo vuelve a comprobar
  antes de cada orden.
- **Mismas decisiones que el simulador.** Al repasar tres meses de EUR/USD y GBP/USD de 2019
  minuto a minuto dio las mismas 316 operaciones que el simulador, con el mismo resultado cada una.
- **Stop y objetivo en cada orden**, guardados en el servidor del broker.
- **Noticias.** No abre operaciones 30 minutos antes ni después de una noticia de alto impacto.
- **Frenos en modo registro.** En demo no detienen al bot: anotan cuándo habrían actuado.
- **Revisión diaria.** Lee cada pérdida, simula las señales que no tomó, pausa los contextos que
  pierden de forma repetida y lleva el marcador contra el criterio para pensar en dinero real.
- **Sin comprobar contra un MetaTrader real**: el conector está probado con un doble de la
  librería oficial. La primera sesión hay que mirarla de cerca (lista de control en la guía).

Las dos estrategias que practica perdieron después de costos en la prueba de 15 años. La práctica
sirve para tener la máquina completa andando y medir costos reales, no porque se espere ganancia.

## Qué hay adentro

```
fxbot/
  data.py        carga de velas de 1 minuto, Parquet, reagrupación
  sessions.py    reloj de sesión (día de trading desde las 17:00 NY, horario de verano)
  costs.py       spread por par y por hora, deslizamiento
  events.py      granja de datos: niveles, toques, barridas, rupturas
  strategies.py  las 4 hipótesis, con reglas fijas
  sim.py         simulador de operaciones minuto a minuto
  nulltest.py    prueba contra entradas al azar
  metrics.py     expectativa, factor de beneficio, caída, intervalos de confianza
  research.py    ronda 1: corre todo y escribe results.json
  screen.py      ronda 2: buscador de hipótesis de sesión y de días (screen.json)
  report.py      arma el reporte HTML
  daily.py       ronda 3: reglas de días en 24 mercados
  pairs.py       ronda 3: arbitraje estadístico por pares
  gold.py        ronda 3: ruptura de rango en oro con filtros
  validation.py  Monte Carlo, sensibilidad de parámetros, walk-forward
  live/          el bot de práctica
    engine.py    motor minuto a minuto (llama a strategies.py, no tiene reglas propias)
    broker.py    lo que el bot le pide a un broker, y un broker simulado para repasar historia
    mt5.py       conexión con MetaTrader 5, solo demo
    news.py      calendario económico
    journal.py   bitácora (SQLite)
    review.py    revisión diaria: lectura de pérdidas, señales no tomadas, pausas, marcador
    run.py       arranque: --check, operar en demo, --replay
config.ejemplo.toml   configuración del bot de práctica
docs/MANUAL.md   el reglamento del bot, en lenguaje llano
docs/DEMO.md     guía para ponerlo a operar en una cuenta demo
scripts/         importadores de datos
tests/           105 pruebas automáticas
```

## Instalación (Windows, PowerShell)

Necesitas Python 3.10 o más reciente y Git.

```powershell
cd fxbot
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

Deben pasar las 59 pruebas.

## Datos

### Histórico 2005–2020 (el que se usó aquí)

Viene del repositorio público `FutureSharks/financial-data` (velas de 1 minuto de OANDA,
precio medio, hora UTC). Ocupa cerca de 1,1 GB para los cuatro pares.

```powershell
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/FutureSharks/financial-data
cd financial-data
git sparse-checkout init --cone
git sparse-checkout set pyfinancialdata/data/currencies/oanda/EUR_USD pyfinancialdata/data/currencies/oanda/GBP_USD pyfinancialdata/data/currencies/oanda/AUD_USD pyfinancialdata/data/currencies/oanda/USD_CAD
git checkout
cd ..
python scripts/import_oanda_csv.py financial-data/pyfinancialdata/data/currencies/oanda datos EUR_USD GBP_USD AUD_USD USD_CAD
```

La ronda 2 usa además `EUR_JPY`, `AUD_JPY`, `XAU_USD`, `SPX500_USD` y `NAS100_USD`: agrégalos al
`sparse-checkout` y al importador con el mismo patrón (otros 1,2 GB).

### De mediados de 2020 a hoy (falta, y es importante)

Esos años no se han mirado, así que sirven como prueba final limpia. Una forma de bajarlos
es la herramienta `dukascopy-node`, que exporta velas de 1 minuto en CSV por separado para
bid y ask:

```powershell
npx dukascopy-node -i eurusd -from 2020-05-01 -to 2026-11-01 -t m1 -p bid -f csv -v -fn eurusd-bid
npx dukascopy-node -i eurusd -from 2020-05-01 -to 2026-11-01 -t m1 -p ask -f csv -v -fn eurusd-ask
python scripts/import_bid_ask_csv.py EUR_USD datos/EUR_USD_M1.parquet download/eurusd-bid.csv download/eurusd-ask.csv
```

**Esta parte no se pudo probar** en el entorno donde se construyó el proyecto, porque desde
allá no hay acceso a Dukascopy. El importador sí está probado con archivos de ejemplo.

## Correr la investigación y el reporte

```powershell
python -m fxbot.research --data datos --out resultados
python -m fxbot.screen --data datos --out resultados
python -m fxbot.report --results resultados/results.json --screen resultados/screen.json --holdout resultados/holdout_night.json --out resultados/reporte.html
```

La prueba final de la noche en índices se corre con dos CSV diarios (fecha, open, high, low,
close, volume, div, split):

```powershell
python scripts/holdout_night.py qqq.csv vti.csv resultados/holdout_night.json
```

La investigación tarda unos 4 minutos con los cuatro pares. El reporte es un solo archivo
que se abre con doble clic.

## Pruebas

`pytest` revisa, entre otras cosas:

- **Que nada mire el futuro.** Se recortan los datos en varios puntos y se exige que todas
  las señales anteriores al corte salgan idénticas. Es la prueba más importante: una regla
  que ve el futuro gana en el simulador y pierde en vivo.
- Que el simulador llene órdenes del lado conservador (stop antes que objetivo, huecos al
  peor precio, compras al ask y ventas al bid).
- Que en una caminata aleatoria sin costos ninguna estrategia gane ni pierda en promedio.
- Que el reloj de sesión maneje bien el horario de verano.
- **Que el bot de práctica opere igual que el simulador**: se repasan datos minuto a minuto
  y se exige la misma lista de operaciones, con el mismo resultado.
- Que el conector de MetaTrader 5 se niegue a operar una cuenta real, mande stop y objetivo
  en cada orden, cierre de inmediato una operación que quede sin stop y recoja los cierres
  que hace el broker. Esto se prueba con un doble de la librería (`tests/fake_mt5.py`).

## Agregar una hipótesis nueva

1. Escribe una clase en `fxbot/strategies.py` con un método `orders(...)` que devuelva una
   lista de `Order`. Solo puede usar datos anteriores al momento de la señal.
2. Regístrala en `SPECS` y en `_strategy` / `_orders` dentro de `fxbot/research.py`.
3. Súmale una prueba en `tests/test_no_lookahead.py`.
4. Fija los parámetros **antes** de correrla y sube el contador `n_variants_tested`. Cada
   variante que se prueba le da otra oportunidad al azar de verse bien.

## Qué sigue

1. Llevar la noche en índices al simulador de minutos, con futuros reales, huecos, margen y
   tamaño de posición, y verificar la prueba final con otra fuente de datos.
2. Repetir la búsqueda en los demás instrumentos del repositorio (materias primas, bonos,
   índices de otros países).
3. Bajar 2020–2026 en minutos para forex e índices.
4. Correr el bot de práctica unas semanas en demo, comparar los spreads reales con el modelo
   de costos y llevar al laboratorio lo que muestren los resúmenes.
5. Hecho en 0.4.1: el bot ya opera la compra de caídas en índices de EE. UU. (`fxbot/live/indices.py`,
   guía en `docs/DEMO.md`, sección 7b). Falta verla operar en vivo.
6. Conseguir datos de futuros con volumen real para probar el footprint del video 1.

### Cambios en la versión 0.3

- Bot de práctica para cuenta demo (`fxbot/live/`, guía en `docs/DEMO.md`).
- La banda de la reversión en Asia ahora se calcula ventana por ventana, para que el resultado
  no dependa de dónde empiece la serie. En la prueba de 15 años cambian 2 de 40.164
  operaciones; el promedio sigue en −0,14 R y el factor de ganancia en 0,78.

## Advertencias

- Las tasas de interés de la financiación nocturna son promedios anuales aproximados y los
  dividendos se toman fijos (2% S&P 500, 1% Nasdaq 100).
- Los datos son precio medio; el spread es un modelo (EUR/USD 0,9 pips, GBP/USD 1,5,
  AUD/USD 1,4, USD/CAD 1,8, más ancho en Asia y en el cambio de día). Tu bróker puede
  cobrar distinto.
- Resultados pasados no garantizan nada. Esto es una herramienta de investigación y no una
  recomendación de inversión.
