# Ronda 13: tendencia larga + carry, criterios escritos ANTES de correr (5 dic 2026)

Pedido: cartera de baja frecuencia (rebalanceo mensual, pocas operaciones al mes) de seguimiento de
tendencia y carry en varios mercados, con el protocolo de validación tomado de la revisión de
`ath-quant-desk`. Este archivo se escribió antes de ver ningún resultado y no se cambia después.

**Antecedentes que no se olvidan:** ronda 3 (tendencia Sharpe 0,65 bruto → 0,14 con financiación CFD),
ronda 5 (carry y tendencia en emergentes, ninguna de 8 reglas pasa) y ronda 10 (carry ganaba en
1999–2012 y da cero en 2013–2026). Esta ronda usa más historia (D1 de MetaTrader desde 1999) y tasas
oficiales del BIS, pero la expectativa previa es baja.

## Datos
- Precios: cierres diarios (bid) de `historia_mt5.zip`, spread medio del archivo.
- Tasas: tasas de política monetaria mensuales del BIS (`datos/tasas/tasas_politica_mensual.csv`, 18 países,
  bajadas el 5 dic, ~6 MB). EUR = zona euro desde 1999.
- Mercados (22): EURUSD, GBPUSD, AUDUSD, NZDUSD, USDCAD, USDCHF, USDJPY, EURJPY, EURGBP, AUDJPY, GBPJPY,
  USDNOK, USDSEK, USDMXN, USDZAR, USDTRY, USDPLN, XAUUSD, XAGUSD, US500, US30 (+ cada uno entra cuando
  tiene 1 año de datos). Fuera: USDHKD (atado), USDCNH, USDCOP, USDBRL, USDSGD (sin tasa o historia corta), USTEC (desde 2022).
- Periodo: 1999-01 a 2026-11. **Desarrollo: 1999-01 a 2021-04 (80 %). Sellado: 2021-05 a 2026-11 (20 %)**,
  se mira una sola vez, al final, con una sola variante elegida antes.

## Reglas (lista cerrada de variantes; todas se registran)
- Tendencia: signo del retorno de L días, L ∈ {63, 126, 252} y combinación 1/3/6/12 meses (4 variantes).
- Carry (solo forex): signo del diferencial de tasas (base − cotizada), y versión "3 más altas contra 3 más
  bajas" (2 variantes).
- Mezclas: tendencia L + carry signo, 50/50 en riesgo, y tendencia L filtrada (solo se toma si el carry no
  va en contra), para cada L (8 variantes). Total: **14 variantes**.
- Tamaño: volatilidad objetivo igual por mercado (10 % anual de cartera), tope de apalancamiento 3×
  por mercado, rebalanceo el primer día hábil de cada mes.

## Costos
- Spread del archivo pagado al cambiar la posición (medio spread por lado).
- Financiación diaria tipo CFD: forex = diferencial de tasas − 1 % anual de recargo del broker;
  oro/plata = tasa de EE. UU. + 1,5 %; índices = tasa EE. UU. + 2,5 % − dividendo (2 %).

## Criterios de éxito (fijos)
1. **Desarrollo:** Sharpe anual neto ≥ 0,40 y Sharpe deflactado (Bailey y López de Prado) ≥ 0,95
   usando el número de variantes probadas (14).
2. **Robustez en desarrollo:** con costos × 3 el Sharpe neto sigue > 0; gana en al menos 3 de los 4
   tramos iguales del desarrollo; las variantes vecinas (L anterior y siguiente) también tienen Sharpe neto > 0.
3. **Sellado (una sola vez):** la variante elegida (la de mejor Sharpe neto entre las que pasan 1 y 2)
   tiene retorno neto positivo y Sharpe neto ≥ 0,30 en 2021-05 a 2026-11. Si falla, se descarta sin reajustar.
4. **Apuestas:** las entradas del mismo día en la cesta cuentan como una sola apuesta (el t se calcula sobre
   el retorno diario de la cartera, no sumando operaciones).
5. **Operable:** se informa el capital mínimo para que todas las posiciones respeten el lote mínimo
   (0,01 en forex y metales; el del broker en índices). Si supera 50 USD, no es operable con 50 USD aunque gane.

Si ninguna variante pasa 1 y 2, no se abre el sellado y el resultado es "no hay estrategia".
