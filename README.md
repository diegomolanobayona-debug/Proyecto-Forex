# Proyecto Forex (fxbot)

Laboratorio en Python para probar estrategias de trading con datos históricos y costos reales, más un
bot de práctica que opera solo en una **cuenta demo** de MetaTrader 5. Proyecto de Alejandro Molano,
nov–dic 2026, hecho con Claude y Claude Code.

> **Conclusión en una línea:** en 13 rondas (~150 hipótesis, más de 500 variantes) nada en forex
> sobrevive a los costos de un broker minorista. La única pista es la compra de caídas en índices de
> EE. UU., y la auditoría mostró que tampoco pasó su propia confirmación. Con 50 USD y este broker no
> hay nada operable.

## Empieza aquí

Léelos en este orden:

1. **[docs/informe/informe-maestro.md](docs/informe/informe-maestro.md)**: todo el proyecto en un
   documento. Qué es, el método, las rondas, el bot en demo, los errores y las decisiones. Arriba tiene
   una actualización del 13 dic.
2. **[docs/ESTRATEGIAS.md](docs/ESTRATEGIAS.md)**: catálogo de **todas** las estrategias probadas, con
   sus reglas, resultados y dónde está el código de cada una.
3. **[docs/informe/auditoria-2026-12-05.md](docs/informe/auditoria-2026-12-05.md)**: auditoría
   independiente del 5 dic (Claude Code + Nemotron). Verifica 38 afirmaciones del informe, lista los
   hallazgos por gravedad y da el veredicto.
4. **[docs/historial/](docs/historial/)**: las notas de cada ronda (1–5, 6, 7, 8, 9, 10, 11, 12, 13),
   tal como se escribieron en su momento.
5. [docs/README-tecnico-v04.md](docs/README-tecnico-v04.md): el README técnico original (versión
   0.4), con la instalación detallada y cómo agregar una hipótesis.

## Qué hay en el repo

```
fxbot/            laboratorio: datos, sesiones, costos, simulador, estrategias, validación, reporte
fxbot/live/       bot de práctica para MetaTrader 5 demo (motor, conector, compra de caídas,
                  resumen diario, calendario de PyG, noticias)
scripts/          pruebas sueltas: reconstrucción de la compra de caídas, Monte Carlo (ronda 12),
                  tendencia + carry (ronda 13), metas chicas, exportar historia de MT5
tests/            128 pruebas (incluyen pruebas de no mirar el futuro y un MetaTrader falso)
resultados/       resultados guardados de las rondas 1–3 y 5
resultados/auditoria/   resultados de la auditoría, la ronda 13 y las metas chicas
docs/             informes, catálogo de estrategias e historial de rondas
config.toml       config que usa el bot hoy (sin credenciales); plantilla en config.ejemplo.toml
```

## Instalar y correr las pruebas

Python 3.10 o más nuevo.

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\activate    Linux/Mac: source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q
```

Las pruebas no necesitan MetaTrader: usan un doble (`tests/fake_mt5.py`). Para el bot en vivo (solo
Windows) hace falta además `pip install -e ".[mt5]"` y MetaTrader 5 abierto con una cuenta **demo**:

```powershell
.\.venv\Scripts\python.exe -m fxbot.live.run --config config.toml --check   # revisa sin operar
.\.venv\Scripts\python.exe -m fxbot.live.run --config config.toml           # arranca
```

El bot se niega a arrancar si la cuenta abierta en MetaTrader no es demo. Ver `docs/DEMO.md`.

## Datos que NO vienen en el repo

Pesan mucho o son privados. Para volver a correr los backtests hay que conseguirlos aparte:

| Dato | Para qué | Cómo conseguirlo |
|---|---|---|
| Velas de 1 minuto bid/ask 2020–2026 (8 pares, S&P 500, Nasdaq 100, Dow), ~2 GB | Rondas 7, 8, 9 y metas chicas | Pedírselos a Alejandro, o bajarlos con `dukascopy-node` |
| `historia_mt5.zip` (velas diarias y de 1 h de MetaTrader, ~10 MB) | Rondas 5, 13 y reconstrucción de la compra de caídas | Pedírselo a Alejandro, o `scripts/exportar_historia.py` con MT5 |
| Tasas de política del BIS (`datos/tasas/`) | Ronda 13 | API pública del BIS (`stats.bis.org`) |
| Series de FRED (SP500, NASDAQCOM) | Ronda 12 | fred.stlouisfed.org, sin clave |
| Minutos 2005–2020 (4 pares) | Rondas 1, 2 y 4 | Se perdieron; los resultados están en `resultados/` |
| Bitácora del bot (`practica/`) | Resultados de la demo | No se sube porque tiene datos de la cuenta. Los números están en el informe |

## Ramas

- `main`: versión actual (lo mismo que corre el bot).
- `auditoria-2026-12-05`: rama donde Claude Code hizo la auditoría. Ya está incluida en `main`; se
  deja como registro.

## Advertencias

- Es un proyecto de aprendizaje. **No es asesoría financiera.** Ninguna estrategia de aquí demostró
  ganar después de costos.
- Los scripts de las rondas 4, 6, 7 (conversor), 8, 9, 10 y 11 se corrieron en entornos que ya no
  existen: sus reglas y resultados están documentados, pero el código no (ver `docs/ESTRATEGIAS.md`).
- Los resultados de la demo se ven mejor que en una cuenta real: la demo tiene spreads de 0,2–0,7 pips.
