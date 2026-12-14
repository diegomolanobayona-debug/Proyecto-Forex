---
proyecto: fxbot
tipo: auditoria
fecha: 2026-12-05
autor: Claude Code (con Nemotron 3 Ultra como segundo revisor)
rama: auditoria-2026-12-05
---

# Auditoría fxbot: resultado (5 dic 2026)

Relacionado: [00 LEEME - auditoria con Claude Code](leeme-auditoria.md) · [01 Informe maestro fxbot](informe-maestro.md)

## 0. Resumen de una página

**El bot no es rentable y la auditoría no encontró nada que lo cambie.** Forex pierde en el laboratorio
y en la demo, y la demo es más barata que una cuenta real: con spreads minoristas la reversión en Asia
pasa de −0,10 R a unos −0,19 R por operación, que es lo que decía el laboratorio. La compra de caídas es
lo único con ventaja, pero esa ventaja es más débil de lo que dice el informe y además no cabe en
50 USD.

Lo más grave que encontré:

1. **El 4 dic el bot estuvo ciego unas 23 horas sin avisar.** MetaTrader dejó de responder después del
   resumen del 3 dic (22:00 UTC). El bot siguió corriendo, pero no generó ni una señal de forex en todo
   el 4 dic, la compra de caídas dio "sin precio" a las 15:55 NY y el resumen de las 17:00 se cayó al
   pedir el capital. El bot no reconecta y no tiene ninguna alerta. El error `'NoneType' ... 'equity'`
   es solo el síntoma.
2. **La compra de caídas perdió su única señal real.** El 16 nov a las 15:55 NY sí había compra
   (RSI(2) 9,55, precio 7.415 sobre la media de 200 de 7.344; lo recalculé con `historia_mt5.zip`). El
   broker la rechazó con 10017 ("trading deshabilitado" del lado del servidor, para la cuenta, el grupo
   o el símbolo). No es el botón de Trading algorítmico, que da 10027, ni el mercado cerrado, que da
   10018. Nadie se enteró, y no hay ni reintento ni alerta.
3. **La compra de caídas no pasa su propio protocolo.** En `resultados/caidas_indices.json`, el tramo de
   descubrimiento (2005–2013) da t 1,84 con la cartera, por debajo del 2,0 que se exige, y el de
   confirmación (2014–2020) da t 0,62 con la cartera y 1,35 por operaciones, por debajo de 1,65. Se
   promovió por el total y por 2020–2026. Con los datos de MT5 reproduje la ronda 5 casi exacta, y
   2017–2020 sale negativo (−0,11 % por operación).
4. **La regla de "una operación abierta por estrategia" también está en el laboratorio**
   (`research.py:58`, `sim.py:195-206`), así que laboratorio y demo sí son comparables. Las 81 omitidas
   que tienen sombra dan +0,055 R de media (t 0,77): no hay evidencia de que la regla esté costando
   ganancias.
5. **No hay fugas de información del futuro en el código que está en el PC** (`events.py`,
   `strategies.py`, `sim.py`). Lo que no se puede auditar es lo que falta: los scripts de las rondas 4 a
   12 y el de la compra de caídas al cierre de la ronda 3.

Hecho en la rama `auditoria-2026-12-05`: arreglo del 4 dic con 2 pruebas (pasan las 112 del paquete) y
`scripts/reconstruir_caidas.py`, que reconstruye la validación de la ronda 5 con los datos del PC.

**Veredicto:** forex no vale la pena ni siquiera como práctica en demo, salvo para probar la máquina.
La compra de caídas es la única pista honesta, con una ventaja modesta que depende de la época. Con
50 USD y este broker no se puede operar. Ver la sección 5.

---

## 1. Cómo se hizo

- Lectura completa del LEEME, del informe maestro y de `historial/` (rondas 1 a 12).
- `git init`, commit inicial del estado tal cual en `main` (`1a6eefb`) y rama `auditoria-2026-12-05`.
  El `.gitignore` ahora excluye `practica/`, `*.sqlite`, `historia_mt5.zip`, `*.zip`,
  `resultados/reporte.html`, `resultados/results.json` y `auditoria_tmp/`.
- La bitácora se copió con la API de respaldo de SQLite en modo solo lectura a
  `auditoria_tmp/bitacora_copia.sqlite`. Todas las consultas se hicieron sobre la copia.
- No se tocaron `config.toml`, `practica/bitacora.sqlite` ni `practica/resumenes/`. No hubo ninguna
  conexión a MetaTrader ni se bajaron datos.
- Nemotron 3 Ultra hizo cinco revisiones en paralelo (bot en vivo, compra de caídas, laboratorio,
  `events.py` y un repaso del bucle en vivo). **Verifiqué cada hallazgo contra el código.** Unos 9 eran
  falsos y los descarté; están en el anexo A. Solo se le mandó código; nada de la bitácora, que
  guarda el número de cuenta.
- **Las líneas citadas (archivo:línea) son las de `main` (`1a6eefb`).** En la rama, `run.py` se corre
  6 líneas desde la 95 y `mt5.py` 4 líneas desde la 222.
- Pruebas: `.\.venv\Scripts\python.exe -m pytest` → **112 passed** en 11 min (110 originales + 2
  nuevas). Ojo: eran 110, no 108.

---

## 2. Hallazgos por severidad

### ALTA

**A1. El bot no detecta que MetaTrader se desconectó: sigue corriendo a ciegas y sin avisar.**
- Evidencia (copia de la bitácora): la última señal de forex es del 3 dic 06:30 UTC; el 3 dic a las
  22:00 se anota el capital (925,54), así que MT5 respondía. El 4 dic hay **0 señales de forex**
  (el 30 nov hubo 62 y el 3 dic 53), "sin precio o sin historia diaria suficiente" a las 20:55 y
  `AttributeError(... 'equity')` a las 22:00.
- Por qué pasa: `connect()` se llama una sola vez (`run.py:195`, `mt5.py:67-75`). Si el terminal se cae,
  `detect_offset` devuelve la regla guardada (`mt5.py:143-145`), `bars()` devuelve una tabla vacía
  (`mt5.py:166-168`), el motor salta el par sin anotar nada (`engine.py:106-108`) y `positions_get()`
  vacío se trata como "sin posiciones" (`mt5.py:237`). No hay ninguna excepción: el bot queda en
  silencio. Nadie vuelve a llamar a `initialize()`.
- Recomendación (propuesta P1, pendiente de tu OK): un latido por minuto que mire
  `terminal_info().connected` y `account_info()`. Si fallan: anotar "MT5 desconectado" una vez,
  reintentar `initialize()` con espera creciente y mandar una alerta (ntfy, como en FOMO). Anotar
  también cuándo vuelve la conexión.

**A2. Error del 4 dic en el resumen diario. ARREGLADO en la rama.**
- Causa: `run.py:95` (`equity = self.broker.equity()`) → `mt5.py:222-223`
  (`self.mt5.account_info().equity` sin comprobar `None`).
- Arreglo (`3ed807c`): `equity()` da un `ConnectionError` claro y `DayEnd` escribe el resumen igual,
  sin capital, y anota un "aviso". No anota un capital inventado. Pruebas en
  `tests/test_resumen_sin_conexion.py` (2) con un doble que imita un terminal desconectado.
- Ojo: la carpeta del bot quedó en la rama `auditoria-2026-12-05`, así que el próximo arranque ya usa
  el arreglo. Para volver atrás: `git checkout main`.

**A3. La compra de caídas perdió su única señal y nadie se enteró (10017 del 16 nov).**
- Recalculé la señal del 16 nov con `US500_H1.csv` (cierre de las 15:00 NY = 22:00 del servidor, como
  hace `mt5.py:193-214`): RSI(2) 9,55 < 10 y precio 7.414,95 > media de 200 de 7.343,5, así que era
  **compra**. La orden se rechazó con `10017 Trade disabled` (`signals`, 2026-11-16 20:55).
- 10017 significa que el servidor deshabilitó el trading para la cuenta, el grupo o el símbolo. No es el
  botón de Trading algorítmico (eso es 10027; además ese día sí entraron órdenes de forex) ni el mercado
  cerrado (10018). Fuente: [MQL5, códigos de retorno del servidor](https://mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes).
- `indices.py:69` marca el día como hecho aunque la orden falle, y no hay reintento ni alerta.
- Recomendación: (a) con tu permiso, una lectura sin órdenes de `symbol_info("US500").trade_mode`
  y de las sesiones de trading del símbolo en la demo. Si es "deshabilitado" o "solo cierre", la compra
  de caídas **no puede operar en esta cuenta** y hay que probar otro símbolo u otra demo. (b) Alertar
  todo rechazo de la compra de caídas.

**A4. La compra de caídas no pasó su propio protocolo de confirmación.**
- `resultados/caidas_indices.json`: la cartera da t 1,84 en 2005–2013 (se exige ≥ 2,0) y t 0,62 en
  2014–2020 (se exige ≥ 1,65). Por operaciones da 2,48 y 1,35, y 1,35 también está bajo el 1,65.
  Solo 2020–2026 es fuerte (t 2,84 la cartera y 5,36 por operaciones).
- `docs/RONDA3.md:109-110` reconoce que la versión fijada de antemano (a las 11:00, en 7 índices) no
  pasó y que se cambió a la versión al cierre después de ver los datos. Con las mismas reglas que se
  aplicaron a forex, esto se habría descartado o se habría quedado en "pista".
- Mi reconstrucción (sección 4) confirma el patrón: positiva en 2012–2016 y 2021–2026, **negativa en
  2017–2020**, y 2022 con −1,78 % por operación.

### MEDIA

**M1. Un resumen que falla no se reintenta y se pierde para siempre** (`engine.py:74-81`; `self._day`
arranca en `None` cuando se reinicia). Faltan los resúmenes del 17 nov (JSON), del 18 nov y del 1 dic
(bot apagado a las 17:00 NY) y del 4 dic. Por eso **68 de las 149 señales omitidas no tienen sombra**:
`run_shadows` solo corre para el día del resumen (`review.py:96-120`). Propuesta P2: guardar el último
día resumido en la bitácora y, al arrancar o al reconectar, resumir los días pendientes.

**M2. Una desconexión puede terminar en `NotDemoError` y tumbar el bot.** `is_demo()` devuelve False
si `account_info()` es None (`mt5.py:80-82`); `market_order` y `close` lanzan `NotDemoError`
(`mt5.py:268-269`, `307-308`) y `run.py:242-243` lo deja pasar a propósito. Es la falla segura, pero
confunde "sin conexión" con "cuenta real". Propuesta P3: distinguir los dos casos.

**M3. La compra de caídas tiene una sola oportunidad al día y comparte el `try` con forex.** Solo mira
entre 15:55 y 15:59 NY (`indices.py:27,59`). Si `engine.step()` lanza una excepción en ese minuto,
`dips.step()` no corre (`run.py:236-240`, mismo bloque). Si no hay precio, ese día no se reintenta
(`indices.py:69`). Propuesta P4: `try` aparte y reintentar hasta las 15:59 si falta el precio.

**M4. Parche 0.4.2: NO está instalado.** `indices.py:55` fuerza `max(lots, spec.min_lot)`: con 925 USD,
el 50 % configurado se vuelve ~80 % de exposición (0,1 lote ≈ 740 USD). `check()` no avisa
(`run.py:163-178`).

**M5. La demo es más barata que una cuenta real, así que sus resultados se ven mejor de lo que son.**
Spreads medianos de la demo en operaciones tomadas: EUR/USD 0,3, AUD/JPY 0,65 pips. El modelo minorista
(`costs.py:20-33`) da 1,2–2,6 en Asia. Si vuelvo a valorar la reversión en Asia con el spread del
modelo: **−0,10 → −0,19 R** (riesgo mediano 11 pips; solo 45 de las 96 operaciones se pudieron
emparejar con su spread, así que la corrección se queda corta). El filtro de spread
(`engine.py:157-162`) nunca actúa en demo porque el "normal" sale del modelo.

**M6. El bot solo cubre la mitad de los días de mercado.** Hubo 10 arranques del 16 nov al 3 dic.
Operó en 7 de ~14 días hábiles y el 4 dic estuvo conectado pero ciego.

### BAJA

- **B1.** `indices.py:74-77`: el mismo mensaje sirve para "sin precio" y para "historia corta" y no
  guarda el detalle (`meta` = `{}`). Así no se puede diagnosticar el 17 nov: ese día a las 22:00 MT5 sí
  respondía, así que fue un hueco puntual de precio de US500 o de historia H1. Propuesta: anotar
  `q is None` y `len(closes)` por separado.
- **B2.** El evento "arranque" guarda el número de cuenta de MT5 en la bitácora (`run.py:219` →
  `mt5.py:91`). No es una credencial y `practica/` está fuera de git, pero conviene quitarlo.
- **B3.** `sim.py:205`: después de una salida por tiempo, el simulador permite entrar en el mismo
  minuto. En vivo pasa lo mismo (`engine.py:84-112`), así que es coherente; efecto despreciable.
- **B4.** `simulate_order` no cobra financiación nocturna. No afecta a las estrategias del bot, que
  cierran el mismo día de trading (Asia sale a las 03:00 NY y la barrida a las 16:00).
- **B5.** Los frenos ya anotados se olvidan al reiniciar (`engine.py:66`). Es solo ruido en la bitácora.

### Lo que está bien (verificado)

- Geometría de la reversión en Asia: objetivo en la media y stop a 1,5 veces esa distancia
  (`strategies.py:127,159-163`). En demo, el objetivo mediano es **0,672 R** y la ganancia media cuando
  llega es 0,674 R.
- `events.py`: el rango de Asia solo se puede tocar desde las 02:00 NY (`events.py:75-80,99`) y
  `t_known` es el cierre de la vela que confirma (`events.py:121`). Los niveles del día anterior usan
  días completos desplazados (`events.py:70`). La prueba de recorte (`test_no_lookahead.py:37-56`)
  recalcula todo con los datos recortados, así que sí detectaría una fuga en `events.py`.
- La regla de una posición por estrategia existe en el laboratorio: `research.py:38,48,58`
  (`one_at_a_time: True`) y `sim.py:195-206`.
- El calendario y los resúmenes cuadran con la bitácora: total −74,46 USD, −16,79 R y 96 operaciones;
  el resultado por día coincide con `trades` agrupado por `plan_day`.
- `detect_offset` se vuelve a calcular cada minuto (`run.py:237`) y `NY+7` sigue el horario de verano
  de NY (`mt5.py:40-47`). Comprobado con `historia_mt5.zip`: el servidor está en NY+7.
- **Horario de US500:** en `US500_H1.csv` (último año) hay velas a las 22:00 del servidor (15:00 NY) de
  lunes a viernes, y a las 23:00 de lunes a jueves. **Las 15:55 NY caen dentro del horario.**

### Sin cubrir por pruebas

- No hay prueba de recorte para las reglas diarias (`daily.py`, `indices.decide`) ni para
  `daily_closes` con datos reales.
- `test_indices.py` compara `decide` con `rsi2_pullback` sobre la misma serie: prueba la fórmula, no
  que los precios de MT5 sean los del laboratorio.

---

## 3. Respuestas a las preguntas del pedido

**1. Correctitud del bot en demo.** El error del 4 dic está en A2 (arreglado). Si MetaTrader se cae,
el bot no reconecta: sigue corriendo a ciegas sin errores (A1), o se cierra solo si en ese momento
intentaba operar (M2). Las operaciones abiertas conservan su stop y su objetivo en el servidor; las
salidas por hora límite se hacen cuando vuelve la conexión (`engine.py:84-92`). El calendario y los
resúmenes cuadran con la bitácora; faltan 4 resúmenes (M1).

**2. Compra de caídas.** "Sin precio" el 4 dic: MT5 estaba caído (A1). El 17 nov no se puede saber
(B1). El 10017: el servidor tiene el trading deshabilitado (A3). Las 15:55 NY están dentro del horario.
La señal en vivo usa la misma fórmula que `daily.rsi2_pullback` (`indices.py:22,31-40`) y los mismos
precios que la ronda 5 (cierre H1 de las 15:00 NY). La reconstruí y salen 62 operaciones y +0,57 %,
contra 62 y +0,60 % del informe. La versión de 460 operaciones (ronda 3, "al cierre") **no se puede
comparar**: su script no está en el PC. `daily.py` solo tiene la versión de las 11:00 NY.

**3. Coherencia laboratorio contra bot.** La regla existe en los dos (ver arriba). Sombra de las
omitidas por "ya hay una operación abierta": 81 con resultado, **+0,055 R de media, t 0,77, rango
−0,084 a +0,195, acierto 63 %**. Las otras 68 no tienen sombra (M1). Costos: el modelo es 3 a 5 veces
el spread de la demo (M5).

**4. Fugas del futuro y sesgos.** No encontré ninguna en `sim.py`, `strategies.py`, `events.py` ni
`daily.py`. Hallazgos menores en B3 y B4. Hueco en las pruebas: reglas diarias.

**5. Sobreajuste.** Ver la sección 4. En corto: los parámetros no están afinados al filo (las 45
variantes de la rejilla dan positivo), pero **la elección de la regla y de la época sí lo está**: se
cambió la versión después de ver los datos, no pasa la confirmación de 2014–2020 y antes de 2000 perdía.

**6. Operación.**
- *Arranques y caídas:* A1 y M1 a M3.
- *Azure B1s:* 1 GB de RAM para Windows + MT5 + Python con pandas está justo. Funciona si se cierran
  los gráficos y se baja "Máx. barras en el gráfico", pero hay riesgo de quedarse sin memoria. Un VPS
  Windows de 2 GB cuesta ~10–15 USD/mes. El VPS que vende MetaQuotes no corre Python.
- *Monitoreo:* hoy no hay ninguno. Mínimo: latido cada 5 min a ntfy; alerta si la bitácora pasa más de
  10 min sin escribir en horario de mercado, si MT5 se desconecta, si una orden se rechaza o si el
  resumen falla.
- *Versiones:* git ya está (sección 1). Falta un remoto privado en GitHub; no lo creé porque eso
  publica el código fuera del PC.
- *CI:* propuesta P5, `.github/workflows/tests.yml` con Ubuntu, Python 3.12 y
  `pip install -e .[dev]` + `pytest` (el paquete MetaTrader5 es opcional y las pruebas usan el doble).
  Falta el remoto.
- *Credenciales:* no hay contraseñas, claves ni tokens en el código (búsqueda en todo el proyecto salvo
  `.venv`). `config.toml` no tiene datos de la cuenta. Único detalle: B2.

**7. Reproducibilidad.** Con lo que hay en el PC se reconstruye la **ronda 5** (US500 D1 y H1):
`python scripts/reconstruir_caidas.py`. Para la **ronda 12** faltan las series de FRED (SP500 desde
2016 y NASDAQCOM desde 1971), que son unos pocos cientos de KB; no las bajé porque pediste preguntar
antes. Con esas series, el Monte Carlo es remuestrear las operaciones (ya está en
`validation.py montecarlo`). Para el tramo 2020–2026 con velas de minuto se puede usar
`datos_m1\usa500idxusd`. Las rondas 4 y 6 a 11 no se pueden reconstruir sin reescribir sus scripts.
Para la 7 hay datos (`datos_m1`), pero falta `convertir_dukascopy.py`.

**8. Qué tiene más probabilidad de terminar en positivo con 50 USD.** Ver la sección 5.

---

## 4. Compra de caídas: lo que aguanta y lo que no

Reconstrucción (`scripts/reconstruir_caidas.py`, regla del bot, stop 10 %, 28 días, 0,04 % de spread +
financiación del CFD):

| Datos | Periodo | Oper. | Neto/op. | t | Rango probable | Acierto | Factor de ganancia |
|---|---|---:|---:|---:|---|---:|---:|
| US500 D1 (MT5) | 2012–2026 | 126 | +0,48 % | 4,2 | +0,25 a +0,70 % | 81 % | 2,63 |
| — tramo | 2012–2016 | 34 | +0,60 % | 5,0 | | 82 % | |
| — tramo | **2017–2020** | 31 | **−0,11 %** | −0,4 | −0,73 a +0,50 % | 71 % | 0,84 |
| — tramo | 2021–2026 | 61 | +0,71 % | 4,8 | | 85 % | |
| US500 H1 15 NY (MT5) | 2019–2026 | 62 | +0,57 % | 2,5 | +0,12 a +1,02 % | 81 % | 2,55 |
| Ronda 3 guardada (3 índices) | 2005–2026 | 460 | +0,41 % | 4,6* | | 73 % | 1,85 |
| — Russell 2000 | 2005–2026 | 105 | +0,18 % | 0,8 | | 72 % | 1,28 |

\* Las operaciones de los 3 índices se solapan en el tiempo, así que el t real es menor.

Rejilla de 45 variantes (RSI 5/10/15/20/25 × media 150/200/250 × salida 3/5/10): **45 de 45 positivas**
en los dos juegos de datos. La regla del bot queda en el percentil 84–96 del t. No es un parámetro
afinado al filo.

**Comparación múltiple.** Con ~140 hipótesis, un corte de Bonferroni (5 %, una cola) pide t ≈ 3,4.
La serie más limpia (S&P solo, D1, 2012–2026) da t 4,2 y lo pasaría. Pero el problema no son los
parámetros sino la selección: (1) se eligió después de ver datos (`RONDA3.md:109`); (2) falló la
confirmación de 2014–2020; (3) sobre ~55 años de Nasdaq es plana y antes de 2000 perdía (ronda 12, no
verificable en el PC); (4) todo el t viene de 2012–16 y 2021–26, años de mercado alcista con caídas que
se recompraron rápido. **Lectura honesta: es una prima de reversión de corto plazo de la era posterior a
2000, real pero dependiente del régimen. No está validada fuera de muestra según el método del propio
proyecto.**

---

## 5. Veredicto

- **Forex (reversión en Asia y barrida): no vale la pena.** Laboratorio 2005–2020 y 2020–2026, y demo
  con spreads minoristas, dicen lo mismo: −0,14 a −0,20 R por operación. En demo solo sirve para
  probar la máquina, y eso ya está probado. Recomiendo **sacar forex del bot** y dejar solo la compra de
  caídas, o apagar el bot.
- **Compra de caídas en US500: la única que vale la pena seguir mirando,** con expectativa realista:
  +0,3 a +0,5 % por operación, ~8 al año, ~11–17 % del tiempo en el mercado. Rinde menos que comprar y
  mantener el índice. Antes de seguirla en demo hay que resolver A3 (10017): hoy esta cuenta demo
  **no puede** operarla.
- **El criterio de 300 operaciones no sirve para la compra de caídas.** A 8 por año son 37 años. Propongo
  usar criterios distintos:
  - *Forex:* 300 operaciones o más, promedio > 0 con el rango probable sobre cero y factor de ganancia
    ≥ 1,3, **calculados con el spread del modelo minorista, no con el de la demo**. Hoy da −0,19 R.
  - *Compra de caídas:* (a) la evidencia histórica ya existe y es la de la sección 4; para darla por
    confirmada pediría que la regla pase t ≥ 1,65 en un tramo nunca usado, por ejemplo con índices de
    otros países a la hora del cierre o con las series de FRED 2000–2011 sin cambiar nada; (b) en demo,
    10 o más señales ejecutadas cuyo precio de entrada difiera del cierre usado en la prueba en menos de
    0,1 %, y ningún rechazo sin explicar; (c) solo con plata que se pueda perder entera.
- **Con 50 USD reales y este broker: nada de lo probado es operable.** El lote mínimo de US500 son
  ~740 USD de exposición (15 veces la cuenta) y el stop de 10 % son ~74 USD, más que la cuenta. Lo que
  tiene más probabilidad de terminar en positivo con 50 USD, según la evidencia del proyecto, es **no
  operar con apalancamiento**: comprar y mantener un fondo indexado (lo que ya aceptaste en la
  ronda 12). Si quieres que un bot haga algo, la variante coherente es la compra de caídas sobre un ETF
  del S&P en fracciones, sin apalancamiento ni financiación: unos +3 % anuales esperados, unos 1,5 USD
  al año sobre 50 USD. No soy asesor financiero: esto es una lectura de la evidencia del proyecto, no
  una recomendación de inversión.
- **¿Seguir con forex en demo?** No. Si el bot sigue, que sea solo para la compra de caídas, con A1 y
  A3 resueltos y con alertas.

---

## 6. Verificación del informe maestro (secciones 4, 6, 7 y 11)

✅ confirmado · ⚠️ confirmado con matices · ❌ desmentido · ❔ no verificable en el PC

| # | Afirmación (sección) | Veredicto | Evidencia |
|---|---|---|---|
| H1 | R1: −0,158 / −0,112 / −0,138 / −0,011 R (§4) | ✅ | `resultados/results.json` → `strategies[].pooled.expectancy_r`: −0,1579 / −0,1119 / −0,1375 / −0,0107; n 15.487 / 13.892 / 40.164 / 10.082 |
| H2 | R3: caídas "+0,62 / +0,25 / +1,11 por tramos" (§4) | ⚠️ | Son **Sharpe**, no % (`caidas_indices.json`: 0,615 / 0,246 / 1,115). Además t de la cartera 1,84 / 0,62 / 2,84: **no pasa el protocolo** (A4) |
| H3 | R5: caídas reconfirmada; US500 D1 126 op., +0,50 %, t 4,4 (§4, §4.1) | ⚠️ | Reconstruido: 126 op., +0,475 %, t 4,2. Los números cuadran; "reconfirmada" no, porque es la misma época y no es prueba independiente |
| H4 | US500 1 h 2019–26: 62 op., 81 %, +0,60 %, t 2,6 (§4.1) | ✅ | 62 op., 80,6 %, +0,57 %, t 2,5 |
| H5 | Laboratorio 2005–26: 460 op., 73 %, +0,41 % (§4.1) | ✅ | `caidas_operaciones.csv`: 460, 72,8 %, +0,407 % |
| H6 | 2017–20 −0,09 % (§4.1) | ✅ | −0,114 % (D1, 31 op.) |
| H7 | Se afinó después de ver datos (§4.1, §11) | ✅ | `docs/RONDA3.md:109-110` |
| H8 | USTEC 1 h +0,78 % t 3,0; rondas 7–12 (§4) | ❔ | Los scripts no están; USTEC H1 sí está en el zip, se podría rehacer |
| H9 | Antes de 2000 perdía incluso sin costos (§4.1) | ❔ | Requiere FRED (no está en el PC) |
| H10 | Monte Carlo R12 (§4.1) | ❔ | Script y datos ausentes |
| H11 | No cabe en 50 USD: 0,1 lote ≈ 750 USD (§4.1) | ⚠️ | Coherente con el precio (7.415 × 0,1 × 1 USD/punto ≈ 740) y con las notas del 16 nov; no lo verifiqué contra MT5 |
| H12 | Cuenta 1.000 → 925,54 USD (−7,4 %) "hoy" (§6) | ⚠️ | `equity`: 925,54 es del **3 dic** 22:00. El 4 dic no hay dato (A1) |
| H13 | Config actual (§6) | ✅ | `config.toml`: 8 pares, `["reversion_asia"]`, 0,5 %, SPX500 50 % / 10 %, "registrar", 30 / −2 |
| H14 | La barrida salió el 30 nov; dejó de operar desde el reinicio del 2 dic (§6) | ✅ | `config.toml` cambiado el 30 nov 00:45; barrida operó el 30 nov y el 1 dic; reinicio del 2 dic 05:46; ninguna barrida después |
| H15 | Tabla 6.1 (78 / 18 / 96 op., R, acierto, USD) (§6.1) | ✅ | Exacta: −7,83 / −8,96 / −16,79 R; 52,6 % / 16,7 %; −33,62 / −40,84 / −74,46 USD |
| H16 | Factor de ganancia 0,66; rango −0,358 a +0,005 (§6.1) | ✅ | PF 0,66; rango −0,353 a +0,004 (aproximación normal) |
| H17 | "Coincide con el laboratorio" (§6.1) | ⚠️ | Asia en demo −0,10 R es **mejor** que el laboratorio por los spreads; con spread minorista da −0,19 R, ahí sí coincide (M5) |
| H18 | R por día del 16 nov al 3 dic (§6.1) | ✅ | +0,30 / +2,30 / −4,98 / −0,42 / −8,84 / −0,92 / −4,22 |
| H19 | 47 stops, 41 objetivos (+0,77), 8 por hora (−0,18) (§6.1) | ✅ | 47 / 41 (+0,772) / 8 (−0,179) |
| H20 | Objetivo ≈ +0,67 R (§6.1) | ✅ | Mediana 0,672 R; `strategies.py:130,159-163` |
| H21 | Frenos registrados; `pausas` vacía (§6.1) | ✅ | 11 eventos de freno; `pausas` 0 filas. También hubo frenos el 18 nov (−4,0 R; 6 seguidas) |
| H22 | Spreads de la demo 0,2–0,7 pips (§6.1) | ✅ | Medianas 0,30–0,65 por par. El deslizamiento no lo verifiqué |
| H23 | 9 revisiones de SPX500, 0 operaciones (6 / 2 / 1) (§6.2) | ✅ | Exacto |
| H24 | "Es normal que no haya habido señal en 3 semanas" (§6.2) | ❌ | **Hubo una señal real el 16 nov** y el broker la rechazó (A3) |
| H25 | 149 omitidas; +9,78 R (30 nov) y −5,27 R (3 dic); 6 por noticias (§6.3) | ✅ | Exacto. Solo 81 de 149 tienen sombra (M1) |
| H26 | 10 arranques; días sin operar (§6.4) | ✅ | 10 eventos "arranque" del 16 nov al 3 dic |
| H27 | 17 nov: 555 errores, ~9 h sin operar (§7) | ✅ | 555 `error` del 17 nov 22:00 al 18 nov 07:14 |
| H28 | Arreglo del 20 nov instalado (§7) | ✅ | `review.py:36-44` (`_js`), `engine.py:74-79`, `tests/test_resumen_robusto.py` |
| H29 | Parche 0.4.2 "no consta instalado" (§7) | ✅ | No está: `indices.py:55` fuerza el lote mínimo (M4) |
| H30 | 4 dic: "probablemente MT5 devolvió None" (§7) | ✅ | `run.py:95` → `mt5.py:223`, más el silencio de todo el 4 dic (A1) |
| H31 | "El bot no se cayó gracias al arreglo del 20 nov" (§7) | ⚠️ | No se cayó, pero **ya estaba ciego desde el 3 dic en la noche** |
| H32 | Copias `.antes-del-arreglo` / `.antes-del-calendario` (§7) | ✅ | Están en `fxbot/live/` (quedaron en el commit inicial) |
| H33 | Scripts de las rondas 4–12 no están en el PC (§11) | ✅ | `scripts/` solo tiene 4 archivos; no existen `videos.py`, `valuearea.py` ni `emerging.py`. **Tampoco** el script de caídas "al cierre" de la ronda 3 |
| H34 | No hay control de versiones (§11) | ✅ (era cierto) | Ya hay git: `main` + `auditoria-2026-12-05` |
| H35 | Minutos 2020–2026 están en `datos_m1` (§11) | ✅ | 11 carpetas, 22 CSV (8 pares + 3 índices, bid y ask) |
| H36 | Spread ECN de Dukascopy = 40–60 % del modelo (§11) | ❔ | No lo recalculé (CSV de 120 MB cada uno) |
| H37 | 108 pruebas (§1) | ❌ | **110** en la versión del PC (`pytest --collect-only`); ahora 112 |
| H38 | ~140 hipótesis, riesgo de comparación múltiple (§11) | ✅ (como riesgo) | Ver la sección 4 |

---

## 7. Propuestas (esperan tu OK; no las apliqué)

| # | Qué | Archivos | Esfuerzo |
|---|---|---|---|
| P1 | Latido de conexión, reconexión con espera y alerta ntfy | `mt5.py`, `run.py` | medio |
| P2 | Resúmenes pendientes: recuperarlos al arrancar o reconectar | `engine.py`, `run.py`, `journal.py` | medio |
| P3 | Separar "sin conexión" de "cuenta real" en `is_demo` | `mt5.py` | chico |
| P4 | Compra de caídas: `try` aparte, reintento hasta las 15:59, motivo detallado y alerta de rechazos | `indices.py`, `run.py` | chico |
| P5 | Instalar 0.4.2: omitir si el lote mínimo supera la exposición máxima | `indices.py`, `run.py` | chico |
| P6 | CI con pytest en GitHub Actions (necesita un repo privado remoto) | `.github/workflows/` | chico |
| P7 | Sacar el número de cuenta del evento "arranque" | `run.py` | trivial |
| P8 | Prueba de recorte para `daily.py` e `indices.decide` | `tests/` | chico |
| P9 | Quitar forex de `config.toml` (decisión tuya; no toco ese archivo) | `config.toml` | trivial |

Lo que necesito que me autorices:
- Correr una lectura **sin órdenes** de `symbol_info("US500")` contra MT5 para cerrar A3.
- Bajar las series de FRED (SP500 y NASDAQCOM, unos cientos de KB) para reconstruir la ronda 12.

---

## Anexo A. Hallazgos de Nemotron descartados al verificar

| Afirmación de Nemotron | Por qué es falsa |
|---|---|
| "10017 indica el botón de Trading algorítmico apagado" | Eso es 10027. Además, ese día entraron órdenes de forex |
| "La rama 'sin historia diaria' es inalcanzable" (`indices.py:76-77`) | Sí se alcanza: precio presente y `len(closes) == 0` |
| "`CostModel.half_spread` ignora `SESSION_MULT`" | `costs.py:141-146` lo aplica |
| "El simulador no ve los huecos de fin de semana" | `sim.py:171,174` sale a la apertura con hueco |
| "Usar `mk.o[i]` para decidir es mirar el futuro" | Es la apertura del minuto de entrada, conocida al decidir; el bot hace lo mismo (`mt5.py:178-181`) |
| "`hs[a:b]` en la ruptura de Londres es fuga" | El spread del modelo es función de la hora, no del precio futuro |
| "`s_exit = 1380` son segundos (00:23 UTC)" | Son minutos del reloj de sesión: 16:00 NY (`sessions.py`) |
| "No se vuelve a detectar el horario de verano" | `run.py:237` llama a `detect_offset` cada minuto |
| "El bot se cuelga esperando `fresh()`" | Espera como máximo 20 s (`run.py:255-257`) |
| "22 llamadas a MT5 sin comprobar None" | Exagerado: la mayoría sí comprueban. Las reales son `equity`, `account_summary` y `.point` en `bars` y `daily_closes` |

Lo que sí aportó Nemotron y quedó confirmado: el parche 0.4.2 ausente, el lote mínimo forzado, el
resumen que no se reintenta, que no hay reconexión y que `events.py` no tiene fugas.
