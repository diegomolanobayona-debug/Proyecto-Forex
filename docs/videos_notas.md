# Notas de los videos de Alejandro (para revisar al final)

## Video 1 — "Big trades" / footprint (Trading Straty, NDX)
- Footprint: compras al ask vs ventas al bid por nivel de precio dentro de cada vela.
- Imbalance de compra/venta: un lado supera al otro 250-400 % en un nivel.
- Patrón: el precio sube con muchos imbalances de compra pero el delta de la vela termina
  negativo (ej. -2K) → vendedores absorben, compradores atrapados → reversión.
  Confirmación: aparecen imbalances de venta en la vela.
- Relación con lo nuestro: misma lógica que barrida_reversion; serviría como filtro de calidad.
- Bloqueo: necesita volumen real con lado agresor (futuros CME: 6E, MNQ). Forex spot/MT5 no lo
  tiene (tick volume = cambios de precio). Datos de futuros con ese detalle son de pago.

## Video 2 — EA de ruptura de rango en oro (TikTok @algo.bot)
- EA en MQL5 "RANGE_BREAKOUT_XAUUSD": marca un rango horario, opera la ruptura en XAUUSD.
- Parámetros visibles: 1 operación por día, hora de fin 21, filtro de tendencia (media de
  200 en M15), filtro de tamaño del rango (mín/máx en puntos), cierre parcial y trailing stop.
- Flujo: escribir el EA → pedirle a ChatGPT que corrija errores → backtest en MT5 → cuenta.
- Muestra listas de operaciones ganadoras de 0,01-0,02 lotes (+2 a +70 USD); no muestra
  resultado total, costos ni periodo largo → no es evidencia.
- Relación con lo nuestro: es como ruptura_londres (ruptura del rango de Asia), que perdió en
  forex (−0,11 R, PF 0,88). En la ronda 2 el oro estuvo en el universo y nada pasó.
  Lo nuevo para probar: filtro de tendencia EMA 200 M15, filtro de tamaño de rango,
  cierre parcial + trailing, aplicado a XAU_USD con datos 2005-2020.

## Video 3 — "Building an agentic trading system", día 12 (TikTok @jessepbuilds)
- No es una estrategia: es un sistema/laboratorio ("JARVIS // TRADE-BREIN", en holandés) con
  secciones Lab, Investigación, Gráficos, Estrategias, Revisión de trades, Base de conocimiento,
  Sala de agentes. Checklist: blueprint, pipeline de datos, motor de pruebas, primeras estrategias.
- Estrategias en lista (futuros, 1-5 min): Trend-volger-GC (seguidor de tendencia en oro, n63),
  Mean-rev-NG (reversión en gas natural, n16), Seizoen-ZC (estacionalidad del maíz, n34),
  Carry-ZN (carry en bono del Tesoro a 10 años, n14). Puntajes ~1,8-2,5.
- Mejor backtest mostrado: acierto 58 %, R:R 1:1,14, 128 trades, "después de costos" (la
  expectativa está tapada). Muestras pequeñas (14-128 trades).
- Gráfico de 306 corridas: in-sample (visto) vs out-of-sample (nunca visto). En in-sample casi
  todas suben; fuera de muestra una parte se aplana o baja = sobreajuste visible. Botón "sin costos".
- Lo útil para nosotros:
  * Confirma el método del laboratorio (separar visto/no visto, costos, revisión de trades).
  * Diversificar a otras clases de activos: tendencia en oro, reversión en gas natural,
    estacionalidad en maíz, carry en bonos. El repositorio de datos (FutureSharks, OANDA CFD)
    trae materias primas y bonos → se puede probar con lo que ya tenemos.
  * Ideas de herramienta: abanico de corridas tipo Monte Carlo y panel por estrategia.
- Cuidado: n de 14-63 es muy poco para concluir; no muestra resultados en vivo.

## Video 4 — "Si eres trader y no conoces estos conceptos..." (TikTok @cototrades)
- Lista de herramientas de validación, no una estrategia:
  1. Simulación Monte Carlo (muchas curvas de capital, distribución de retornos, VaR 95 %).
  2. Walk-forward matrix: entrenar en una ventana, probar en la siguiente, correr la ventana
     (2007-2018 en el gráfico).
  3. Construcción de portafolios (frontera eficiente).
  4. Matriz de correlación entre estrategias/activos.
  5. Permutación de parámetros (probar variantes alrededor de los parámetros para ver si el
     resultado depende de un número exacto).
- Estado en el laboratorio:
  * Ya hay: separación descubrimiento/confirmación/holdout (walk-forward simple),
    reaprendizaje anual en deriva_horaria (walk-forward real), prueba contra entradas al azar,
    intervalos de confianza por bootstrap.
  * Falta: Monte Carlo de la secuencia de trades (caída máxima probable, racha de pérdidas,
    probabilidad de quebrar la cuenta), matriz walk-forward completa con varias ventanas,
    mapa de sensibilidad de parámetros, correlación y combinación de estrategias en portafolio.
- Útil sobre todo cuando haya varias estrategias candidatas (video 3) para combinarlas.

## Video 5 — "Qué es trading algorítmico" (Trading Straty)
- Mensaje: el análisis cuantitativo no reemplaza la intuición, la valida. Proceso:
  investigar → formular hipótesis → cuantificar la idea (código) → backtest con lista de trades →
  Monte Carlo → superficie de optimización 3D (robustez de parámetros) → solo entonces operar.
  "Años de pérdidas" vs un proceso concreto, riguroso y científico.
- Paper que muestra: "Risk Control of Mean-Reversion Time in Statistical Arbitrage"
  (Yeo y Papanicolaou, SSRN). Arbitraje estadístico: el diferencial entre dos activos
  relacionados vuelve a su media; se controla el riesgo por el tiempo esperado de reversión.
- Plataforma: MultiCharts/PowerLanguage, futuros MNQ (micro Nasdaq).
- Idea concreta probable: pares / spread con reversión a la media y filtro de tiempo de reversión
  (vida media de un proceso Ornstein-Uhlenbeck).
- Datos disponibles para probar pares: SPX500–NAS100, EUR/USD–GBP/USD, CORN–WHEAT–SOYBN,
  USB02Y–USB10Y, DE10YB–UK10YB, WTICO, XAU (no hay plata).
