# Ronda 6: auditoría del método y área de valor del video 6 (16 nov 2026)

## 1. Área de valor (perfil de volumen)

Perfil del día anterior con el volumen de ticks de las velas de 1 minuto (casillas de 1 pip, 70 %).
Niveles: VAH y VAL de ayer. Las cuatro formas del video, con parámetros fijados antes de correr
(`fxbot/valuearea.py`), en EUR/USD, GBP/USD, AUD/USD, USD/CAD y oro. Control: la misma área corrida
medio ancho. R media por operación, con costos:

| Forma del video | Forex 2005–2013 | Forex 2014–2020 | Oro 2005–2013 | Oro 2014–2020 |
|---|---:|---:|---:|---:|
| Ping-pong | −0,12 (3.458) | −0,09 | −0,09 (695) | −0,18 |
| Subasta fallida y test | −0,10 (1.220) | −0,07 | +0,14 (212) | +0,11 |
| Ruptura y test | −0,01 (594) | −0,13 | +0,28 (98, t 1,95) | −0,16 |
| Entrada al área y test | −0,09 (1.233) | −0,07 | −0,03 (288) | +0,02 |

Ninguna llega a t 2 en el descubrimiento. La más cercana (ruptura y test en oro) se vuelve negativa
en 2014–2020. La subasta fallida en oro es positiva en los dos tramos pero con t menor a 1 (unas 200
operaciones por tramo): no se distingue de la suerte. En forex, el área de valor no rinde más que el
control de forma consistente. Índices fuera: no hay modelo de spread por minuto para ellos.

## 2. Auditoría del método

**Lo que está bien:** costos por sesión, entrada al precio de compra/venta, stop antes que objetivo,
datos no vistos, controles con niveles corridos o al azar, y pruebas automáticas contra mirar el
futuro (atraparon una fuga real en la ronda 4).

**Lo que la auditoría buscó como posible sesgo en contra y qué encontró:**

- *¿Los costos están inflados?* Sin ningún costo, las reglas de niveles dan entre −0,04 y +0,11 R y
  el control (niveles sin sentido) da lo mismo o más. El problema no es la ejecución: los niveles no
  traen información de dirección. Lo poco positivo sin costos viene de la geometría stop/objetivo.
- *¿Stops muy cortos?* Con stops de 5 a 40 pips el costo es 10–20 % del riesgo. Las reglas de días
  (rondas 3 y 5), donde el costo es mínimo, tampoco pasan: ahí pesa el carry.
- *¿Faltan mercados?* Ya hay majors, cruces de yen, emergentes, oro, plata e índices.
- *¿Faltan años?* Minutos solo hasta 2020; diario y 1 hora hasta 2026 (ronda 5).

**Lo que no se ha probado y por qué:** footprint y flujo de órdenes (no existe volumen real en forex
al contado; requiere futuros de pago); operar noticias (requiere datos de sorpresa y ejecución en
segundos); hacer de creador de mercado (no es posible con un broker minorista).

## 3. Conclusión

Seis rondas, unas 100 hipótesis y 500 variantes. En forex nada sobrevive a costos realistas de
minorista, igual que en lo publicado (Hsu, Taylor y Wang 2016). Lo que más se acerca a cero: la
deriva horaria (−0,01 R) y las señales mejor calificadas por el modelo (−0,04 a +0,02 R). La única
candidata sigue siendo la compra de caídas en índices de EE. UU.

## 4. Qué sigue

1. Dejar el bot en demo 2 a 4 semanas. Sirve para comprobar la máquina y medir spread y deslizamiento
   reales; no prueba ganancia (la demo tiene spreads irreales y hacen falta 300 operaciones o más).
2. Opcional: modelo que califica señales como filtro en la demo, para dejar de tomar las peores.
3. La candidata de índices no cabe en 50 USD reales con este broker (lote mínimo ≈ 742 USD de
   exposición; el stop de 10 % son unos 74 USD).
