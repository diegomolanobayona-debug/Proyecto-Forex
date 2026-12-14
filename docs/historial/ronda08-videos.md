# Ronda 8: estrategias de los videos del 19 nov 2026

## Qué se probó

8 videos (TikTok/WhatsApp) y una imagen. Audio transcrito en el sandbox (faster-whisper) y fotogramas
revisados. Reglas fijadas antes de correr en `fxbot/videos.py`; corrida en `scripts/ronda8_videos.py`.

| Código | Video | Reglas |
|---|---|---|
| V1 Silver Bullet | 42a50540 (emigarcia.fx) | Máx/mín 08:00–10:00 NY; 10:00–11:00 barrida, cambio de estructura en 5 min, primer FVG; stop tras la barrida; objetivo el nivel opuesto |
| V2 Londres + FVG | c2815511 | Rango 03:00–08:00 NY; 9:30–11:00 barrida, cambio de estructura, FVG; objetivo 2R |
| V3 Rango 15 min + FVG | ccaae403 | Rango 9:30–9:45; cierre de 5 min afuera; FVG; stop bajo el FVG; 2R; nada después de 10:30 |
| V4 OCO apertura | 8e4b5f7c (NQDog) | Vela 9:20–9:25; sin cierres afuera 9:25–9:29; órdenes a 1,5 ATR (1,0 si abre dentro del rango de ayer); stop en el extremo opuesto; 1R |
| V5 Caja | 8ba6dc3b | Caja = día anterior; vela de 1 h de rechazo en el cuarto extremo; objetivo 90 % de la caja |
| V6 Día anterior | ddf014ea | Extremo de ayer tomado con cuerpo → mañana sigue; con mecha → mañana gira |
| V7 Escalonada | aebcc9d0 | Capa sobre V1–V5: mitad al entrar, mitad a medio camino del stop, mismo riesgo total |
| V8 Doble piso/techo | imagen | Velas de 1 h, pivotes de 3 velas, objetivo medido, 48 h máximo |
| — | 41b1bdea | Copiar operaciones entre cuentas de fondeo: no es estrategia |

Datos: 8 pares forex y, nuevos, S&P 500 y Nasdaq 100 de Dukascopy (1 minuto, bid/ask, jun 2020–oct
2026; en `Documentos\datos_m1\usa500idxusd` y `usatechidxusd`). Spread real en sesión: S&P 0,51 puntos,
Nasdaq 1,3 puntos (el modelo da 0,46 y 1,56). Se verificó que la volatilidad del índice salta a las 9:30
NY (rango medio de 1 minuto de 9 a 30 puntos en el Nasdaq), así que las horas están bien alineadas.

Correcciones antes de dar resultados: (1) fuga de información en V1/V2: la orden se ponía cuando el FVG
ya existía pero el cambio de estructura todavía no estaba confirmado; se corrigió. (2) Entrada en el
borde cercano del FVG, como muestra el fotograma del video (la primera versión usaba el borde lejano; se
reporta como variante).

## Resultados (costo minorista, R por operación)

| Estrategia | Forex (8 pares) | S&P 500 | Nasdaq 100 |
|---|---:|---:|---:|
| V1 Silver Bullet | −0,27 (637) | +0,10 (79, t 0,8) | −0,16 (90) |
| V2 Londres + FVG | −0,13 (1.695) | +0,07 (271, t 0,9) | +0,09 (277, t 1,1) |
| V3 Rango 15 min + FVG | −0,16 (3.677) | **+0,09 (478, t 1,4)** | **+0,07 (505, t 1,1)** |
| V4 OCO apertura | −0,19 (3.457) | −0,20 (360) | −0,20 (308) |
| V5 Caja | −0,11 (1.001) | −0,03 (150) | −0,10 (131) |
| V6 Día anterior | −0,04 (9.830) | −0,03 | −0,02 |
| V8 Doble piso/techo | −0,04 (2.657) | 0,00 | −0,03 |

- **V7 escalonada empeora casi todo** (por ejemplo V3 S&P de +0,09 a +0,06; forex de −0,16 a −0,20).
  Mejora el R:R cuando entra la segunda parte, pero esas son justo las operaciones que más van al stop.
- **V6**: acierta la dirección del día siguiente el 47,6 % de las veces (cuerpo 47,2 %, mecha 48,2 %). La
  promesa de "saber siempre la dirección" no se cumple.
- **V4**, la del video del Nasdaq, pierde en su propio mercado: −0,20 R en NQ y −0,20 R en el S&P.

## La pista: V3 (y V2) en índices de EE. UU.

V3 da positivo en los dos índices, con compras y ventas (no es solo el alza del mercado), con spread real
y con el modelo, y le gana a las entradas al azar (p 0,01 S&P, 0,02 Nasdaq). Por año en los dos índices:
+0,13, −0,01, +0,25, +0,09, −0,02, +0,11, −0,02 (2020–2026). En forex pierde: lo que funciona es la
apertura de la bolsa, no la hora.

Sensibilidad (`resultados_r8/sensibilidad_indices.csv`): con el borde cercano, objetivo 2R y 3R positivos
en los dos índices (3R: S&P +0,12 t 1,5; Nasdaq +0,12 t 1,6); con 1,5R casi cero; con el borde lejano del
FVG, negativo o cero. Depende de esa elección (la del video).

**Por qué no es candidata todavía**: t de 1,1 a 1,6, rango probable que incluye cero, factor de beneficio
1,1–1,2 (se pide 1,3), S&P y Nasdaq se mueven casi igual (no son dos pruebas independientes) y solo hay
6 años. Es la mejor pista de las 8 rondas en minutos, no una ventaja probada.

Siguiente paso propuesto: meterla en el bot de demo sobre US500 y mirarla en vivo (es barata en tamaño:
en MetaQuotes-Demo 0,1 lote de US500 ≈ 0,1 USD por punto; con un stop típico de 11 puntos son ~1,1 USD
de riesgo).
