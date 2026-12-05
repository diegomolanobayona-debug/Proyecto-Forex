# Ronda 3: reglas de días, pares y las ideas de los videos

Fecha: 15 de noviembre de 2026. Datos: velas de 1 minuto de OANDA, enero de 2005 a mayo de 2020,
24 mercados; para la prueba final, precios diarios de los fondos QQQ y VTI hasta el 13 de
noviembre de 2026.

## Resultado en una frase

De todo lo probado quedó **una candidata**: comprar caídas fuertes de los índices de bolsa de
EE. UU. al cierre, con la tendencia a favor. Dio positivo en los tres tramos de datos, incluido
2020–2026. Lo demás no aguantó los datos que no había visto.

## Por qué reglas de días

En las rondas 1 y 2 el costo de operar se comía la ventaja: una operación de minutos busca 5 a
15 pips y paga 1 o 2 de spread. Una operación que dura días busca un movimiento 10 a 50 veces
más grande y paga el mismo spread.

## Cómo se midió

- Un precio por día y por mercado, el de las 11:00 de Nueva York. La decisión usa los precios
  hasta ese momento y se ejecuta ahí mismo.
- Cada mercado apunta a la misma volatilidad (10 % anual).
- Costos: spread y deslizamiento en cada cambio de posición, y la financiación que cobra un
  broker de CFD por cada noche.
- Reglas tomadas de estudios publicados, con sus parámetros de libro.
- Descubrimiento con 2005–2013. Lo que da positivo se prueba en 2014–2020, y los índices
  también en 2020–2026.

El "Sharpe" de las tablas es ganancia dividida por riesgo, anualizado: 0 es no ganar nada,
0,5 es bueno, 1 es muy bueno. La bolsa comprada y quieta dio entre 0,4 y 0,6 en estos años.

## Las 9 reglas diarias (2005–2013, 24 mercados)

| Regla | Sin costos | Con costos de futuros | Con costos de CFD | Mercados en positivo |
|---|---:|---:|---:|---:|
| Tendencia de 12 meses | +0,35 | +0,32 | −0,16 | 54 % |
| Tendencia de 3 meses | +0,61 | +0,49 | −0,01 | 58 % |
| Tendencia combinada (1, 3, 6 y 12 meses) | +0,65 | +0,52 | +0,14 | 62 % |
| Ruptura de canal 55/20 | +0,32 | +0,28 | −0,08 | 50 % |
| Cruce de medias 50/200 | +0,35 | +0,36 | −0,12 | 54 % |
| Compra de caídas con RSI de 2 días (7 índices) | +0,32 | +0,29 | +0,24 | 86 % |
| Reversión de 5 días | −0,27 | −0,50 | −0,75 | 17 % |
| Cambio de mes (7 índices) | +0,54 | +0,51 | +0,43 | 100 % |
| Estacionalidad del mismo mes | −0,09 | −0,13 | −0,55 | 25 % |
| Referencia: comprado siempre en todo | +0,69 | +0,77 | +0,26 | 71 % |

Ninguna llegó al listón fijado de antemano (señal estadística t de 2 o más); la más alta fue el
cambio de mes, con 1,3.

Dos lecturas:

- **La tendencia funciona antes de costos y el CFD la apaga.** Seguir tendencias obliga a estar
  casi siempre dentro del mercado, y el broker cobra un recargo por cada noche. En bonos, que
  necesitan mucho apalancamiento, ese recargo borra todo.
- **Las reglas que están poco tiempo dentro aguantan el costo.** El cambio de mes está dentro
  el 23 % de los días y la compra de caídas el 15 %: casi no pagan financiación.

Ideas del video 3, mercado por mercado: tendencia en oro +0,74 (bien), reversión en gas natural
−0,61 y estacionalidad del maíz −0,36 (mal). El carry en bonos no se pudo probar: hace falta la
curva de futuros, que estos datos no traen.

## La prueba en datos no vistos

| Pista | 2005–2013 | 2014–2020 | 2020–2026 | Veredicto |
|---|---:|---:|---:|---|
| Cambio de mes, 7 índices | +0,43 | −0,25 | +0,30 | No se sostiene |
| Tendencia en oro | +0,74 | 0,00 | sin datos | No se sostiene |
| Ruptura de rango en oro con filtros (video 2) | +0,11 R por operación | −0,08 R | sin datos | No se sostiene |
| Compra de caídas, 7 índices, a las 11:00 | +0,24 | −0,02 | +1,11 | Dudosa |
| **Compra de caídas, índices de EE. UU., al cierre** | **+0,62** | **+0,25** | **+1,11** | **Candidata** |

- **Cambio de mes.** Hasta 2013 esos días rendían 6 veces más que el resto (7,6 contra 1,3
  puntos básicos por día). De 2014 a 2020 rindieron menos que el resto (−3,4 contra +3,6).
- **Ruptura en oro del video 2.** Sin filtros pierde. Con sus dos filtros (tendencia y tamaño
  del rango) ganaba hasta 2013, pero casi toda la ganancia venía de 2008, 2011 y 2013. De 2014
  a 2020 perdió todos los años.

## La candidata: compra de caídas en índices de EE. UU.

**La regla** (Connors y Alvarez, 2009), con los precios de cierre:

1. Solo si el índice está por encima de su promedio de 200 días (tendencia alcista).
2. Comprar al cierre cuando el RSI de 2 días baja de 10 (caída fuerte de dos o tres días).
3. Vender al cierre cuando el precio supera su promedio de 5 días (el rebote). Sin stop.

**Números** (S&P 500, Nasdaq 100 y Russell 2000 hasta mayo de 2020; QQQ y VTI después; con
costos de CFD):

| | 2005–2013 | 2014–2020 | 2020–2026 | Todo |
|---|---:|---:|---:|---:|
| Operaciones | 187 | 154 | 119 | 460 |
| Acierto | 74 % | 70 % | 74 % | 73 % |
| Resultado medio por operación | +0,41 % | +0,18 % | +0,70 % | +0,41 % |
| Peor operación | −15,4 % | −6,4 % | −4,8 % | −15,4 % |
| Sharpe | 0,62 | 0,25 | 1,11 | 0,63 |
| Sharpe de comprar y quedarse quieto | 0,42 | 0,40 | 0,61 | |

- Dura 3 o 4 días por operación y sale unas 7 veces al año por índice.
- Está dentro del mercado el 10 a 12 % del tiempo.
- 15 de 22 años en positivo. Los negativos: 2007, 2008, 2011, 2018, 2019, 2020 y 2022.
- Con el doble de costos casi no cambia (0,59 / 0,22 / 1,09).
- Monte Carlo, poniendo media cuenta en cada operación, 100 operaciones (unos 4 a 5 años): la
  cuenta típica termina en +23 %; 9 de cada 10 entre +3 % y +41 %; 3 % de probabilidad de
  terminar perdiendo; caída típica de 6 %, y de 13 % o más en el peor 5 % de los casos.

**Lo que hay que saber antes de creerle:**

1. **Se afinó después de ver datos.** La versión fijada de antemano (a las 11:00, en 7 índices)
   no pasó: fue plana en 2014–2020. La versión al cierre, que es la del estudio original, se
   miró después. Eso le quita fuerza a la evidencia.
2. **2014–2020 es flojo** (+0,25): positivo, pero no se distingue del azar por sí solo.
3. **Solo EE. UU.** En índices de Europa y Japón, a las 11:00, salió mixto.
4. **No tiene stop.** La peor operación perdió 15 % del valor de la posición (2008). Hay que
   operarla con poco tamaño.
5. **El Monte Carlo es optimista con las caídas**: las tres bolsas caen juntas, y la simulación
   trata cada operación por separado.
6. **2020–2026 se midió con fondos**, no con el CFD; los costos del CFD son un modelo.
7. **La ganancia es modesta**: del orden de 4 a 5 % al año poniendo media cuenta por operación.

**Stop de emergencia** (probado con los mínimos dentro de cada operación):

| Stop bajo la entrada | Veces que se activa (de 460) | Resultado medio por operación | Peor operación |
|---|---:|---:|---:|
| Sin stop | 0 | +0,41 % | −15,4 % (dentro del día llegó a −22 %) |
| 3 % | 77 | +0,30 % | −3,0 % |
| 5 % | 39 | +0,30 % | −5,0 % |
| 10 % | 8 | +0,36 % | −10,0 % |

Los stops cortos cortan rebotes que habrían salido bien. El bot usa 10 %: casi no se activa y
pone un piso a la peor pérdida.

Por todo eso es candidata y no estrategia aprobada. La prueba limpia que falta es hacia
adelante: que opere en la cuenta demo unos meses.

## Pares (video 5)

10 pares (euro–libra, S&P–Nasdaq, maíz–trigo, bonos de 2 y 10 años, entre otros), 90 variantes,
velas de 1 hora, con el filtro de tiempo de reversión del artículo de Yeo y Papanicolaou.
Ninguna gana después de costos. Antes de costos lo más fuerte fue t 2,1. En bonos de 2 y 10
años ganan las 9 variantes antes de costos, pero +0,8 puntos básicos por operación contra 2,7
de costo.

## Herramientas nuevas (videos 4 y 5)

`fxbot/validation.py`:

- **Monte Carlo**: rango de resultados, caída máxima, rachas y probabilidad de ruina.
- **Sensibilidad de parámetros**: si una regla gana en todo el vecindario o solo en un número.
- **Walk-forward**: elegir parámetros con el pasado y probarlos en el año siguiente.

Aplicadas a las dos estrategias que hoy practica el bot (2005–2013): 0 de 36 variantes de la
reversión en Asia ganan (la mejor, −0,07 R) y 0 de 24 de las barridas (la mejor, −0,12 R).

## Límites

- Los spreads de materias primas y bonos son supuestos, no medidos.
- Los precios de materias primas y bonos son del contrato cercano sin ajustar los cambios de
  contrato; los resultados en esos mercados pueden estar torcidos en cualquier dirección.
- Tasas de interés aproximadas (2021–2026 escritas de memoria).
- Sin datos de oro ni de CFD después de mayo de 2020.
- El footprint del video 1 sigue sin probarse: necesita volumen real de futuros.

## Cómo repetirlo

```powershell
python -m fxbot.daily --data datos --out resultados\diario.json
python -m fxbot.pairs --data datos --out resultados\pares.json
python -m fxbot.gold --data datos
python -m fxbot.validation montecarlo resultados\caidas_operaciones.csv --risk 50 --trades 100
```

En `caidas_operaciones.csv` la columna `r` es el resultado de cada operación como fracción del
valor de la posición; `--risk 50` significa poner media cuenta en cada operación.
