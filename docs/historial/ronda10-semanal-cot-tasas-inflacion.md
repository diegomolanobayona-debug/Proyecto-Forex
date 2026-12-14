# Ronda 10: reglas semanales con COT, tasas e inflación (20 nov 2026)

Protocolo y código: `scripts/ronda10_semanal.py`, fijados antes de correr.

## Montaje

- 7 monedas contra el dólar: EUR, GBP, JPY, CAD, AUD, CHF y MXN. Precio diario de la Fed (FRED, mediodía
  de NY), 1999–nov 2026, 1.454 semanas. Se entra el lunes y se sale el lunes siguiente.
- COT de la CFTC: para el lunes L se usa el informe del martes anterior (L − 6 días), que es público
  desde el viernes. Ejemplo: el lunes 11 mar 2024 usa el informe del 5 mar.
- Tasas de política del BIS con un mes de retraso; inflación del BIS con dos meses.
- Costos: diferencial de tasas por los días que se tiene la posición, recargo del broker del 1 % anual
  por lado, y costo por cada cambio de posición (0,01–0,04 % por lado según la moneda).
- Tramos: Legacy y tasas, elegir 1999–2012 y confirmar 2013–2026. TFF, elegir 2006–2015 y confirmar
  2016–2026. Para pasar: t ≥ 2,0 y 60 % o más de las monedas positivas; para confirmar: t ≥ 1,65.

## Resultados (cartera de las 7 monedas, % anual neto)

| Regla | Elegir: % anual | t | Monedas + | Confirmar: % anual | t |
|---|---:|---:|---:|---:|---:|
| C1 seguir a los especuladores (neta) | +1,66 | 1,10 | 3/7 | −1,07 | −1,00 |
| C2 seguir el cambio semanal de la neta | −2,06 | −1,55 | 2/7 | −2,29 | −2,29 |
| C3 contrario en extremos (percentil 90/10) | −1,67 | −1,88 | 1/7 | +0,54 | 0,96 |
| C4 seguir a los fondos apalancados (TFF) | +0,43 | 0,22 | 5/7 | −1,75 | −1,46 |
| C5 seguir a los gestores de activos (TFF) | +0,13 | 0,08 | 1/7 | −0,76 | −0,77 |
| T1 momento de la tasa (3 meses) | −1,11 | −0,93 | 1/7 | +0,03 | 0,03 |
| T2 tasa real (tasa − inflación) | +1,85 | 1,19 | 5/7 | −1,56 | −1,26 |
| T3 carry (control) | +2,35 | 1,38 | 4/7 | −0,04 | −0,04 |

**Ninguna pasa la primera etapa.** C2 pierde en los dos tramos, pero al revés también pierde (−1,5 % y
−1,2 % anual): cambia de posición casi todas las semanas y los costos se la comen en las dos direcciones.
La tasa real y el carry ganaban algo en 1999–2012 y en 2013–2026 dan cero, igual que en la ronda 5.

## Conclusión

Con datos públicos semanales (posicionamiento, tasas, inflación) no aparece una regla que le gane al
dólar en 7 monedas después de costos. No se agrega nada al bot.
