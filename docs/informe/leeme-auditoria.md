---
proyecto: fxbot
tipo: instrucciones para auditoría
actualizado: 2026-12-05
---

# LEEME: cómo auditar el fxbot con Claude Code

> Nota (13 dic): este es el pedido que se le dio a Claude Code el 5 dic. Las rutas `C:\Users\d.molano\...` son del PC de Alejandro; en el repo, el código está en la raíz y los informes en `docs/`. El resultado de la auditoría está en [auditoria-2026-12-05.md](auditoria-2026-12-05.md).

Claude Code no tiene acceso a las conversaciones donde se construyó este proyecto. Todo lo necesario
está en las rutas de abajo.

## Rutas (Windows, usuario `d.molano`)

| Qué | Ruta |
|---|---|
| **Esta carpeta (informes)** | `C:\Users\d.molano\Documents\Obsidian Vault\Proyectos\fxbot\` |
| Informe maestro (leer primero) | `...\Proyectos\fxbot\01 Informe maestro fxbot.md` |
| Detalle de cada ronda | `...\Proyectos\fxbot\historial\*.md` |
| **Código del bot y laboratorio (v0.4.1)** | `C:\Users\d.molano\Documents\FXbot041\fxbot\` |
| Paquete Python | `...\FXbot041\fxbot\fxbot\` (laboratorio) y `...\fxbot\fxbot\live\` (bot) |
| Pruebas | `...\FXbot041\fxbot\tests\` (108; correr con `.\.venv\Scripts\python.exe -m pytest`) |
| Config en uso | `...\FXbot041\fxbot\config.toml` (plantilla: `config.ejemplo.toml`) |
| Docs del código | `...\FXbot041\fxbot\README.md`, `docs\DEMO.md`, `docs\MANUAL.md`, `docs\RONDA3.md`, `docs\videos_notas.md` |
| Bitácora del bot (SQLite) | `...\FXbot041\fxbot\practica\bitacora.sqlite` (tablas `trades`, `signals`, `events`, `equity`, `pausas`) |
| Resúmenes diarios | `...\FXbot041\fxbot\practica\resumenes\*.md` |
| Resultados del laboratorio | `...\FXbot041\fxbot\resultados\` |
| Historia exportada de MT5 | `...\FXbot041\fxbot\historia_mt5.zip` |
| Velas de 1 minuto 2020–2026 (Dukascopy) | `C:\Users\d.molano\Documents\datos_m1\` |
| Carpeta vieja (no usar, desordenada) | `C:\Users\d.molano\Documents\FXbot\` |

## Orden de lectura sugerido

1. `01 Informe maestro fxbot.md` completo.
2. `historial\fxbot-estado 14-20 nov.md` (rondas 1–5 en detalle) y luego las rondas 6 a 12.
3. El código: `fxbot\live\run.py` → `engine.py` → `indices.py` → `review.py` → `mt5.py`; luego
   `fxbot\sim.py`, `costs.py`, `strategies.py`, `validation.py`, `nulltest.py`.
4. La bitácora y los resúmenes para contrastar laboratorio contra demo.

## Reglas para la auditoría

- **No modificar** `config.toml`, la bitácora ni el código en `FXbot041` sin preguntar: el bot puede
  estar corriendo. Escribir propuestas y parches en una carpeta aparte (por ejemplo
  `...\Proyectos\fxbot\auditoria\`) o en una rama si se crea un repositorio git.
- La cuenta es **demo**. No tocar cuentas reales ni credenciales.
- Separar hallazgos verificados (con archivo y línea) de opiniones.
- Respetar el método del proyecto: parámetros fijados antes de correr, tramo de confirmación, costos
  minoristas, criterio de 300 operaciones / promedio positivo / factor de ganancia ≥ 1,3.

## Preguntas que la auditoría debería responder

**A. Errores y robustez del bot**
1. Error nuevo del 4 dic 22:00 UTC en el resumen diario:
   `AttributeError("'NoneType' object has no attribute 'equity'")`. Encontrar dónde y proponer arreglo
   (probablemente la información de la cuenta de MT5 vuelve `None` si el terminal se desconecta).
2. ¿Qué pasa en general si MetaTrader se cierra o se desconecta con el bot corriendo? ¿Reconecta?
3. Compra de caídas: nunca ha operado. Revisar los casos "sin precio o sin historia diaria
   suficiente" (17 nov, 4 dic) y "10017 Trade disabled" (16 nov, 15:55 NY). ¿La revisión de las 15:55
   NY cae dentro del horario de negociación de US500 en MetaQuotes-Demo? ¿La señal en vivo (RSI(2) < 10,
   sobre media de 200 días, velas diarias de MT5) coincide con la del laboratorio?
4. ¿El parche 0.4.2 (omitir compra si el lote mínimo supera la exposición máxima) está instalado?

**B. Coherencia laboratorio contra bot**
5. El bot omite señales con "ya hay una operación abierta de esta estrategia" (149 veces). ¿El
   simulador del laboratorio tenía la misma restricción? Si no, los resultados de laboratorio y demo no
   son comparables. Usar `signals.shadow_r` para medir qué habrían dado las omitidas.
6. Reversión en Asia: objetivo ≈ 0,67 R contra stop 1 R. ¿Coincide con el laboratorio?
7. ¿Los costos del modelo (`costs.py`) se parecen a los spreads registrados en `signals.spread_pips`?

**C. Calidad del método**
8. Revisar `sim.py` y `test_no_lookahead.py`: ¿queda alguna fuga de información (mirar el futuro)?
9. ¿Hay sesgo de comparación múltiple sin corregir (~140 hipótesis)? ¿Cómo se debería ajustar?
10. ¿La compra de caídas está bien validada o está sobreajustada? (se afinó viendo datos; antes de 2000
    no funcionaba).

**D. Ingeniería y operación**
11. Reproducibilidad: los scripts de las rondas 4–12 no están en el PC. ¿Qué haría falta para
    reconstruir lo esencial (al menos la ronda 12 y la validación de la candidata)?
12. Proponer control de versiones (git), estructura y CI mínima (pytest en GitHub Actions).
13. Despliegue para que corra sin el PC (Azure B1s Windows gratis 12 meses u otra opción) y monitoreo
    (alertas si el bot se detiene o el resumen falla).
14. Mejoras al calendario de P&G y a los resúmenes diarios.

**E. Opciones de mejora de la estrategia** (solo como propuestas, con el protocolo del proyecto)
15. ¿Vale la pena seguir con forex en demo o dejar solo la compra de caídas?
16. Ideas no probadas que tengan sentido con 50 USD reales y un broker minorista.

## Entregable esperado

Un informe en `...\Proyectos\fxbot\auditoria\` con: hallazgos ordenados por gravedad (archivo, línea,
evidencia), parches propuestos con pruebas, y una lista priorizada de mejoras.

## Prompt sugerido para pegarle a Claude Code

> Lee `C:\Users\d.molano\Documents\Obsidian Vault\Proyectos\fxbot\00 LEEME - auditoria con Claude Code.md`
> y sigue sus instrucciones. Luego lee el informe maestro y las notas de `historial\`, revisa el código en
> `C:\Users\d.molano\Documents\FXbot041\fxbot\` y la bitácora `practica\bitacora.sqlite`, y haz una
> auditoría completa respondiendo las preguntas A–E. No modifiques nada dentro de `FXbot041` sin
> preguntarme; deja el informe y los parches en `...\Proyectos\fxbot\auditoria\`.
