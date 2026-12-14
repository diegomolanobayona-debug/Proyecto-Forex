# Ronda 13: tendencia larga + carry, resultado (5 dic 2026)

Criterios escritos antes de correr: `ronda13-criterios.md` (también en git,
`docs/historial/ronda13-criterios.md`, commit 9cd8ed8). Script: `scripts/ronda13_tendencia_carry.py` (commit d2f3cf3),
escrito por Nemotron y revisado por Claude.

## Resultado: no pasa. El tramo sellado (2021-05 a 2026-11) queda sin abrir.

Desarrollo 1999-01 a 2021-04, 21 mercados, rebalanceo mensual, costos de spread y financiación CFD:

| Variante | Sharpe neto | Ret. anual | Caída máx. | t | Costos ×3 | Tramos + | DSR |
|---|---:|---:|---:|---:|---:|---:|---:|
| T252 (tendencia 12 meses) | **0,49** | 10,5 % | −46 % | 2,38 | 0,49 | 4/4 | 0,79 |
| M252 (mezcla con carry) | 0,40 | 7,7 % | −56 % | 1,90 | 0,39 | 4/4 | 0,63 |
| Tcombo | 0,39 | 8,5 % | −54 % | 1,87 | 0,38 | 3/4 | 0,61 |
| F252 (filtrada por carry) | 0,38 | 7,6 % | −57 % | 1,84 | 0,38 | 3/4 | 0,60 |
| T126 / T63 | 0,34 / 0,29 | | −58 % | | | 3/4 | 0,52 / 0,43 |
| Carry signo / carry 3+3 | −0,04 / −0,23 | | −91 % / −94 % | | | 1/4 | 0,04 / 0,00 |

- Ninguna llega a Sharpe deflactado 0,95 (la mejor, T252, 0,79). Pasa la robustez (costos ×3, 4 de 4
  tramos, vecinas) pero no el criterio 1, así que por protocolo no se abre el sellado.
- **Carry pierde** en 1999–2021 (igual que rondas 5 y 10) y mezclarlo con tendencia la empeora.
- Caídas máximas de −46 % a −58 % con volatilidad real ~22 % (el objetivo de 10 % supone mercados
  independientes, y no lo son).
- **Operable con 50 USD: no.** Capital mínimo para respetar los lotes mínimos: mediana ~9.800 USD,
  máximo ~73.000 USD.

## Revisión del código de Nemotron (8 correcciones)
1. Rebalanceo con fin de mes calendario: se perdían los meses que terminan en fin de semana.
2. Feriados: el retorno se perdía; ahora se cuenta al día siguiente.
3. Mercados forex sin tasa de alguna moneda entraban igual (financiación vacía).
4. **Huecos de datos**: USDMXN y USDZAR tienen años con 40 % de días (2007–2012); un hueco largo seguido de un
   precio se volvía un retorno de un día enorme con volatilidad casi cero (−27 % de la cartera el 4 ago 2011).
   Ahora se exige precio real en 90 % de los últimos 260 días.
5. El tramo sellado perdía su primer año esperando las medias (ahora se calcula sobre toda la historia y se recorta).
6. Curtosis en exceso usada como curtosis normal en el DSR.
7. Vecinas solo para T; ahora también M y F.
8. Calentamiento: se carga desde 1998 para que 1999 tenga señales.

## Lectura
La tendencia de 12 meses es lo más cercano a algo real que dio el proyecto (t 2,4 en 22 años, gana en los
4 tramos), pero después de descontar las 14 variantes probadas no se distingue de la suerte, cae casi a la
mitad en sus malas rachas y necesita ~10.000 USD para poder operarse con lotes mínimos.
