# Ronda 7: estrategias de minutos en 2020–2026 (19 nov 2026)

## Datos

Velas de 1 minuto de Dukascopy, bid y ask por separado. Las bajó Alejandro con `dukascopy-node`
(16 CSV, 1,8 GB, en `Documentos\datos_m1`). Son 8 pares (EUR/USD, GBP/USD, AUD/USD, USD/CAD,
USD/JPY, EUR/JPY, AUD/JPY, EUR/GBP) del 1 de junio de 2020 al 30 de octubre de 2026, con unos 2,39
millones de minutos por par y menos de 75 huecos en cada uno. Es un tramo que el laboratorio nunca
había visto. Conversión: `scripts/convertir_dukascopy.py` (guarda el precio medio y el spread real
de cada minuto).

**Spread real de Dukascopy contra el modelo** (pips, mediana Londres/NY): EUR/USD 0,3 contra 0,9;
GBP/USD 0,8 contra 1,5; USD/JPY 0,4 contra 1,2; USD/CAD 1,2 contra 1,8. Es spread ECN sin la
comisión, así que sirve de piso optimista. El modelo minorista sigue siendo el escenario principal.

## Prueba

Las tres estrategias de la ronda 1, sin cambiar ningún parámetro (`scripts/ronda7_m1.py`). Tres
costos: cero, spread real de Dukascopy y modelo minorista. Prueba contra entradas al azar (100
corridas por par). La deriva horaria queda fuera porque necesita 5 años previos para aprender y
aquí solo hay 6 en total.

| Estrategia | Operaciones | Sin costo | Spread real | Modelo | Ronda 1 (2005–2020) | Gana al azar |
|---|---:|---:|---:|---:|---:|---:|
| Barrida y reversión | 11.241 | +0,013 R | −0,123 R | −0,204 R | −0,158 R | 0 de 8 |
| Ruptura del rango de Asia | 10.680 | +0,029 R | −0,044 R | −0,086 R | −0,112 R | 4 de 8 |
| Reversión en Asia | 31.765 | +0,007 R | −0,086 R | −0,189 R | −0,138 R | 3 de 8 |

Con el modelo, en los 4 pares de la ronda 1: barrida −0,175 R, ruptura −0,132 R y Asia −0,181 R.
Todas tienen t entre −7 y −29.

## Lectura

- **Se confirma la ronda 1 en datos nuevos.** Sin costos, las tres reglas dan casi cero (+0,01 a
  +0,03 R), así que no aportan dirección y el costo es lo que decide. Ni con el spread ECN de
  Dukascopy pasan a positivo.
- **Lo único cerca de cero: la ruptura de Londres en cruces de yen.** Da −0,013 R (rango probable
  −0,054 a +0,029; t −0,6; 3.951 operaciones) y le gana al azar en los 3 cruces de yen. Año por año
  va −0,08, −0,04, +0,08, −0,04, −0,08, +0,03 y +0,03: solo 2022, el año del desplome del yen, es
  claramente positivo. Es empate, no ventaja. Además se encontró mirando los resultados, porque la
  ronda 1 no tenía yenes. No se toma como candidata, solo como pista para reexaminar con datos
  independientes.
- Ninguna cumple el criterio para dinero real (promedio positivo con rango probable sobre cero y
  factor de beneficio de 1,3 o más).

## Verificación

Se revisó a mano una operación (EUR/USD, 20 jun 2022) contra el CSV crudo: la compra por orden
stop entra por encima del ask real de ese minuto, como debe ser. El código del laboratorio es la
versión 0.4.1 del PC de Alejandro, sin cambios. Lo único nuevo es el script de conversión y el
reemplazo del spread por el real en el segundo escenario.
