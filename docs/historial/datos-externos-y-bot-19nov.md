# fxbot: datos externos y revisión del bot (19 nov 2026)

## Datos conseguidos (en el sandbox, `datos_externos/`)

| Dato | Fuente | Cobertura | Archivo |
|---|---|---|---|
| Velas de 1 minuto, bid y ask, 8 pares | Dukascopy (lo bajó Alejandro) | jun 2020 – oct 2026 | `datos/<PAR>_M1.parquet`, `_SPREAD.parquet`; original en `Documentos\datos_m1` |
| COT, Traders in Financial Futures | CFTC, API `publicreporting.cftc.gov` (gpe5-46if) | 2006 – 10 nov 2026 | `cot/gpe5-46if.csv` |
| COT, Legacy (no comerciales) | CFTC (6dca-aqww) | 1986 – 10 nov 2026 | `cot/6dca-aqww.csv` |
| Macro EE. UU., tasas, bonos, VIX, dólar, petróleo, S&P, tipos de cambio | FRED, sin clave | hasta nov 2026 | `fred/*.csv` (39 series) |
| Inflación anual de 12 países | BIS (WS_LONG_CPI) | hasta sep 2026 (AU jun) | `bis/ipc_anual.csv` |
| Tasas de política de 12 bancos centrales | BIS (WS_CBPOL, mensual) | hasta oct 2026 | `bis/tasas_politica_mensual.csv` |
| Bitácora del bot (spreads, deslizamiento, operaciones) | PC de Alejandro, `practica\bitacora.sqlite` | 16–18 nov 2026 | `bot/` |

COT: euro, yen, libra, franco suizo, dólar canadiense, australiano y neozelandés, peso mexicano, real,
rand, índice dólar, E-mini S&P 500, Nasdaq mini, oro y plata (oro y plata solo en Legacy). Los nombres de
mercado cambian en feb 2022 (por ejemplo "BRITISH POUND STERLING" pasa a "BRITISH POUND"): unir por código.

FRED: la inflación de Reino Unido, Japón, Canadá y Australia (base OCDE) dejó de actualizarse en
2021–2025; para esos países se usa la del BIS. El diferencial de bonos basura (BAMLH0A0HYM2) solo trae
desde 2023. El archivo diario de tasas del BIS se corta al bajarlo; el mensual funciona.

## Bot en demo, 16 a 18 nov

34 operaciones cerradas: −2,38 R en total (−0,07 R por operación), 17 ganadas, −10,89 USD de la demo.
Reversión en Asia: 24 operaciones, +0,07 R, 15 ganadas. Barrida y reversión: 10, −0,40 R, 2 ganadas (el
18 nov perdió 7 de 8). Muy pocas para concluir; el criterio pide 300.

Spread que anota el bot (mediana): 0,2 pips en EUR/USD, GBP/USD, AUD/USD y USD/CAD; 0,4 en USD/JPY y
EUR/JPY; 0,7 en AUD/JPY. Deslizamiento de entrada: −0,1 pips en promedio (a favor). Son condiciones de
demo, mejores que las de una cuenta real.

## Error del resumen diario (causa encontrada)

No fue por cerrar MetaTrader. El 17 nov a las 17:00 NY (22:00 UTC), el resumen diario hizo `json.loads`
sobre la columna `post` de operaciones sin lectura, que pandas entrega como NaN (float). El resumen corre
dentro de `Engine.step()` y se reintentaba cada minuto, así que el bot no operó desde las 22:00 UTC del 17
hasta que Alejandro lo reinició a las 07:15 UTC del 18. Hay 555 errores en la bitácora.

Arreglo (probado con la bitácora real: el código viejo falla con el mismo error y el nuevo genera los
resúmenes del 17 y del 18):
- `fxbot/live/review.py`: función `_js()` que devuelve `{}` para campos vacíos, nulos o NaN.
- `fxbot/live/engine.py`: si el resumen diario falla, lo anota una vez como "error en el resumen diario"
  y el bot sigue operando sin reintentar ese día.
- `tests/test_resumen_robusto.py`: 3 pruebas. Pasan las 108 del paquete.

El sistema no dejó escribir en la carpeta del bot desde la sesión; los archivos se le enviaron a Alejandro
para que los copie a `Documentos\FXbot041\fxbot\fxbot\live\` y reinicie el bot.

La bitácora no tiene registros después del 18 nov a las 20:55 UTC: el bot estaba apagado (o el PC) antes
del resumen de ese día.
