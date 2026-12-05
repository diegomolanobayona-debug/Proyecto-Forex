# Manual del bot

Este es el reglamento que sigue el bot. Todo lo que está aquí está escrito en código y se
puede medir; nada depende de "sentir" el mercado.

## 1. Palabras que se usan

| Término | Qué significa |
|---|---|
| **Pip** | La unidad de movimiento del precio. En EUR/USD, 0,0001. |
| **Spread** | Diferencia entre el precio de compra (ask) y el de venta (bid). Es lo que se paga por entrar y salir. |
| **R** | Lo que se arriesga en una operación (distancia de la entrada al stop). Ganar 2 R es ganar el doble de lo arriesgado. |
| **Expectativa** | Ganancia media por operación, en R, ya con costos. Es el número que importa. |
| **Factor de beneficio** | Suma de ganancias dividida por suma de pérdidas. Por debajo de 1, la estrategia pierde. |
| **Caída (drawdown)** | La peor baja desde un máximo de la cuenta. |
| **Día de trading** | Va de 17:00 a 17:00 de Nueva York. |
| **Rango de Asia** | Máximo y mínimo entre las 19:00 y las 02:00 de Nueva York. |
| **Nivel de liquidez** | Precio donde se acumulan órdenes: máximo y mínimo de Asia y del día anterior. |
| **Barrida** | El precio supera un nivel y, en máximo 20 minutos, cierra de vuelta adentro. |
| **Ruptura** | El precio supera un nivel y se queda afuera. |
| **Prueba nula** | Comparar la estrategia contra entradas al azar con las mismas salidas. |

## 2. Horario (hora de Nueva York)

| Tramo | Horas | Qué hace el bot |
|---|---|---|
| Cambio de día | 17:00–18:00 | Nada. Los spreads se abren. |
| Asia | 19:00–02:00 | Mide el rango. Solo opera la hipótesis de reversión a la media. |
| Londres | 02:00–06:00 | Ventana principal de barridas y rupturas. |
| Mañana de Nueva York | 07:00–11:00 | Segunda ventana de barridas. |
| Cierre | 16:00 | Se cierra cualquier operación abierta. |

El horario de verano se resuelve solo: el reloj del bot usa la hora real de Nueva York.

## 3. Las hipótesis

Cada una tiene reglas fijas. Los números se escribieron antes de ver resultados y no se
ajustan para que el pasado se vea mejor.

### 3.1 Barrida de liquidez y reversión

- **Idea:** cuando el precio supera un nivel obvio y cierra de vuelta adentro, se devuelve.
- **Niveles:** máximo y mínimo de Asia; máximo y mínimo del día anterior.
- **Señal:** primer toque del nivel (1 pip más allá) entre 02:00 y 11:00, y un cierre de
  5 minutos de vuelta adentro en las 3 velas siguientes como máximo.
- **Entrada:** a mercado, en contra de la ruptura, al abrir el minuto siguiente. No se entra
  después de las 12:00.
- **Stop:** 1 pip más allá del extremo de la barrida. Solo se opera si el riesgo queda entre
  5 y 40 pips.
- **Objetivo:** 2 R. **Salida forzada:** 16:00.

### 3.2 Ruptura del rango asiático en Londres

- **Idea:** la primera ruptura del rango de Asia en Londres continúa.
- **Órdenes:** stop de compra 1 pip sobre el máximo y stop de venta 1 pip bajo el mínimo,
  activas de 02:00 a 06:00. Se toma la primera que se dispare; la otra se cancela.
- **Filtro:** el rango debe medir al menos 10 pips.
- **Stop:** la mitad del rango. **Objetivo:** 2 R. **Salida forzada:** 16:00.

### 3.3 Reversión a la media en Asia

- **Idea:** en las horas quietas, un precio que se aleja de su media regresa.
- **Señal:** entre 20:00 y 02:00, un cierre de 5 minutos por fuera de la banda (media de
  20 velas ± 2 desviaciones).
- **Entrada:** a mercado hacia la media.
- **Objetivo:** la media en el momento de la señal; mínimo 4 pips de recorrido.
- **Stop:** 1,5 veces la distancia al objetivo. **Salida forzada:** 03:00.

### 3.4 Deriva horaria con reaprendizaje anual

- **Idea:** hay horas en que un par tiende a subir o bajar.
- **Aprendizaje:** cada año se miran solo los 5 años anteriores y se eligen las horas con
  deriva estadísticamente clara (|t| ≥ 2,5).
- **Filtro:** la ganancia esperada del tramo debe superar su costo.
- **Entrada y salida:** al inicio y al final del tramo. Stop de emergencia a 3 desviaciones.

## 4. Reglas de riesgo

Estas reglas mandan sobre cualquier estrategia. Hoy rigen el simulador; el bot en vivo las
hereda tal cual.

1. Una sola posición abierta por estrategia.
2. Toda operación nace con stop. No hay operaciones sin stop.
3. El stop no se aleja nunca.
4. No se promedia a la baja, no hay martingala ni grid.
5. Riesgo fijo por operación: 0,5% de la cuenta (ajustable entre 0,25% y 1%).
6. Nada queda abierto durante el cambio de día ni el fin de semana.

Para el bot en vivo se agregan frenos automáticos: pérdida máxima diaria, pausa tras una
racha de pérdidas, apagado total si la caída supera el límite y un interruptor manual.

### En la cuenta demo

En demo el objetivo es juntar datos, así que los frenos de arriba **solo se anotan**: el bot deja
escrito cuándo se habrían activado y sigue operando. El stop de cada operación sí se mantiene
siempre, porque es parte de la regla y no un freno. Para que los frenos detengan al bot se cambia
`frenos = "frenar"` en la configuración; así deben quedar el día que haya dinero real.

La corrección de rumbo en demo es otra: al cierre de cada día el bot revisa sus pérdidas y pausa
los contextos (par, nivel, hora) que pierden de forma repetida, con 30 señales o más. Está
explicado en `docs/DEMO.md`.

## 5. Cuándo una hipótesis pasa a la siguiente etapa

Una hipótesis solo se monta en la cuenta demo si cumple **todo** esto, con costos normales
y sumando todos los pares:

| Criterio | Umbral |
|---|---|
| Operaciones | 300 o más |
| Expectativa | Positiva con 95% de confianza |
| Factor de beneficio | 1,3 o más |
| Prueba nula | Le gana a las entradas al azar en la mayoría de pares |

Después de la demo vienen dos filtros más: que el resultado en vivo se parezca al del
simulador durante 6 a 8 semanas, y que aguante los datos que nadie ha mirado (de mediados
de 2020 en adelante).

### Protocolo de búsqueda (ronda 2)

Cuando se prueban muchas ideas a la vez, alguna se ve bien por pura suerte. Para evitarlo:

1. **Descubrimiento (hasta 2013):** se prueban todas. El sentido de cada una (continuar o
   devolverse) se aprende aquí y queda congelado. Pasa la que tenga t neto de 3 o más y dé
   positivo en el 60% de los instrumentos.
2. **Confirmación (2014–2020):** solo se abre para las que pasaron, una sola vez. Se exige t
   neto de 2 o más.
3. **Prueba final (después de mayo de 2020):** datos que nadie ha mirado.

Los efectos que vienen de artículos académicos se revisan aparte, con el sentido que dice el
artículo, en todos los periodos y con dos modelos de costo.

## 6. Cómo simula el bot (del lado conservador)

- Compra al ask y vende al bid; el spread cambia según la hora y es más ancho en Asia y en
  el cambio de día.
- Hay deslizamiento en entradas, stops y salidas por tiempo.
- Si una vela de 1 minuto toca stop y objetivo, cuenta el stop.
- Si el precio salta por encima del stop, se sale al precio peor.
- El objetivo nunca se llena mejor que su precio.

## 7. Lo que el bot no hace

- No predice noticias ni lee titulares.
- No opera con dinero real: esta versión es solo de investigación.
- No promete ganancias. Si una hipótesis no pasa las pruebas, no se opera.
