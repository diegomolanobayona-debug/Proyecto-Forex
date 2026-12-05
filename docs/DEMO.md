# Bot de práctica en cuenta demo

El bot opera solo en una cuenta demo de MetaTrader 5, con dinero de mentira. Mira el mercado cada
minuto, aplica las mismas reglas que se probaron en el laboratorio, anota todo en una bitácora y al
cierre de cada día revisa qué salió mal.

**Qué esperar.** Las dos estrategias que practica (barrida y reversión, y reversión a la media en
Asia) perdieron dinero después de costos en la prueba de 15 años. Lo más probable es que en demo
también pierdan. La práctica sirve para tres cosas: tener la máquina completa funcionando, medir
los costos reales de tu broker, y dejar andando la revisión diaria. Cuando el laboratorio encuentre
una regla que sí pase, se conecta aquí sin rehacer nada.

**El bot no opera cuentas reales.** Si MetaTrader 5 tiene abierta una cuenta real, no arranca, y
vuelve a comprobarlo antes de cada orden. Pasar a dinero real sería una decisión aparte.

---

## 1. Lo que necesitas

- Un computador con Windows que pueda quedarse prendido.
- Python 3.12 (sirve cualquiera de 3.10 a 3.14): https://www.python.org/downloads/windows/
  Al instalar, marca la casilla **Add python.exe to PATH**.
- MetaTrader 5: https://www.metatrader5.com/es/download

## 2. Abrir la cuenta demo en MetaTrader 5

1. Abre MetaTrader 5. Menú **Archivo → Abrir una cuenta** (en inglés, *File → Open an Account*).
2. En la lista de servidores escoge **MetaQuotes-Demo** (es el de los creadores del programa y no
   pide datos de un broker). Siguiente.
3. Escoge **Abrir una cuenta demo**.
4. Llena el formulario (pide nombre, correo y teléfono) con estas opciones:
   - **Usar cobertura** (*Use hedge in trading*): marcada. El bot la necesita para llevar dos estrategias en el
     mismo par sin que se mezclen.
   - **Depósito**: 1.000 USD. Con 50 USD la operación más pequeña que acepta MetaTrader
     (0,01 lotes) ya arriesga varias veces el 0,5 % del capital, y el tamaño dejaría de seguir
     la regla. Con 1.000 los tamaños salen bien y los resultados en R son los mismos.
   - Apalancamiento: el que venga.
5. Termina. MetaTrader queda con la sesión iniciada en la cuenta demo. Déjalo abierto.

Más adelante puedes repetir esto con el servidor demo del broker que pienses usar: así el bot mide
los spreads de ese broker y no los de MetaQuotes.

## 3. Permitir que un programa opere

1. Menú **Herramientas → Opciones → Asesores Expertos** (*Tools → Options → Expert Advisors*).
2. Marca **Permitir el trading algorítmico** (*Allow algorithmic trading*). Aceptar.
3. En la barra de arriba, el botón **Trading algorítmico** (*Algo Trading*) debe quedar en verde.

## 4. Instalar el bot

Descomprime `fxbot-0.4.1.zip`, abre PowerShell en esa carpeta y corre:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[mt5,dev]"
pytest -q
```

Si PowerShell no deja activar el entorno, corre una vez
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y repite. `pytest` debe terminar con
`105 passed`.

## 5. Configurar

```powershell
copy config.ejemplo.toml config.toml
```

Los valores que trae sirven para empezar. Los que más vas a tocar:

| Opción | Qué hace | Valor inicial |
|---|---|---|
| `pares` | Pares que vigila | EUR/USD, GBP/USD, AUD/USD, USD/CAD |
| `riesgo_por_operacion_pct` | Cuánto del capital se pierde si salta el stop | 0,5 % |
| `frenos` | `"registrar"` solo anota cuándo habría frenado; `"frenar"` deja de abrir | `"registrar"` |
| `pausa_automatica` | Pausa sola los contextos que pierden de forma repetida | activada |
| `noticias_minutos_antes` / `_despues` | Ventana sin entradas alrededor de noticias fuertes | 30 y 30 |

## 6. Revisar la conexión (no opera)

Con MetaTrader 5 abierto y **el mercado abierto** (de domingo 5 p. m. a viernes 5 p. m., hora de
Nueva York):

```powershell
python -m fxbot.live.run --config config.toml --check
```

Debe mostrar la cuenta con `'demo': True`, un renglón por par y al final `Todo listo.` Si falta
algo, lo dice. Revisa dos cosas a ojo:

- **Horario del servidor.** En muchos brokers dice `NY+7` (medianoche del servidor = 5 p. m. de
  Nueva York). Si muestra un número, son las horas de diferencia con UTC: compáralo con la hora
  de la ventana "Observación del mercado" de MetaTrader menos la hora UTC actual.
- **Velas disponibles.** Deben ser unas 7.200 por par. Si hay menos, abre el gráfico de ese par
  en M1, desplázate hacia atrás para que MetaTrader descargue historia y repite.

## 7. Ponerlo a operar

```powershell
python -m fxbot.live.run --config config.toml
```

Déjalo corriendo con MetaTrader 5 abierto y el computador enchufado. Mientras corre, el bot le
pide a Windows que no suspenda el equipo y deja la pantalla encendida (en muchos portátiles con
Windows 11, apagar la pantalla los manda a suspensión aunque la configuración diga "Nunca").
Puedes bajarle el brillo al mínimo. Para que funcione con la tapa cerrada, en **Panel de control →
Opciones de energía → Elegir el comportamiento del cierre de la tapa**, pon "No hacer nada" en
"Con corriente".

Cada operación entra con su stop y su objetivo guardados en el servidor del broker. Si el
computador se apaga, las operaciones abiertas siguen protegidas por ese stop; lo que se pierde
mientras está apagado es la salida por hora límite, que el bot hace apenas vuelve a arrancar.

**Para detenerlo**

- `Ctrl+C` en la ventana, o crear un archivo vacío llamado `PARAR` dentro de `practica`: deja de
  abrir operaciones y sale. Las abiertas conservan su stop y su objetivo.
- Crear un archivo vacío llamado `CERRAR_TODO` dentro de `practica`: cierra todo y sale.

Borra ese archivo antes de volver a arrancar.

## 7b. Compra de caídas en índices de EE. UU.

Es la candidata de la ronda 3 (`docs/RONDA3.md`). Se activa con estas líneas en `config.toml`:

```toml
indices = ["SPX500_USD", "NAS100_USD"]
indices_exposicion_pct = 50
indices_stop_pct = 10
```

- Revisa una vez al día, a las 15:55 de Nueva York (en invierno, 3:55 p. m. en Bogotá).
- Compra tras una caída fuerte de dos o tres días con la bolsa en tendencia alcista, y vende
  en el primer cierre por encima de la media de 5 días. Unas 7 operaciones al año por índice,
  de 3 o 4 días cada una.
- En MetaQuotes-Demo usa los símbolos US500 y USTEC (los encuentra solo).
- Stop de emergencia 10 % bajo la entrada, guardado en el broker. Salida de seguridad a los
  28 días.
- Necesita unos 210 días de historia en velas de 1 hora; `--check` dice cuántos hay. Si faltan,
  abre el gráfico H1 del símbolo y desplázate hacia atrás.
- Cada día deja en la bitácora qué decidió (comprar, vender o nada) y por qué.

## 8. Qué deja escrito

Todo queda en la carpeta `practica`:

- `resumenes/AAAA-MM-DD.md`: un resumen por día, escrito a las 5 p. m. de Nueva York. Se abre con
  el Bloc de notas. Hay un ejemplo en `docs/ejemplo_resumen.md`.
- `bitacora.sqlite`: cada señal que vio (tomada o no, y por qué), cada operación y cada aviso.
- `calendario.xml`: las noticias de la semana.

Para ver el acumulado en cualquier momento:

```powershell
python -m fxbot.live.review practica\bitacora.sqlite
```

## 9. Cómo aprende de los errores

Al cierre de cada día el bot hace cuatro cosas:

1. **Lee cada pérdida.** Mira qué hizo el precio después de que saltó el stop. Si llegó al
   objetivo, el stop quedó apretado. Si siguió en contra, la dirección estaba mal. Si no hizo
   ninguna de las dos, no había movimiento que tomar.
2. **Evalúa sus filtros.** Las señales que no tomó (por noticia, por spread alto, por contexto en
   pausa) las simula para saber cómo les habría ido. Así se ve si cada filtro ayuda o estorba.
3. **Corrige el rumbo.** Lleva la cuenta por contexto: estrategia con par, con nivel y con hora.
   Cuando un contexto junta 30 señales o más y pierde con claridad, lo pone en pausa. Lo sigue en
   la sombra, y si sus siguientes 30 señales dejan de perder, lo reactiva.
4. **Actualiza el marcador** contra el criterio para pensar en dinero real: 300 operaciones o
   más, promedio positivo con el rango probable por encima de cero, y factor de ganancia de 1,3
   o más.

Un solo día malo no cambia reglas. Diez pérdidas seguidas le pasan también a una regla buena, así
que corregir sobre un día sería perseguir ruido. Por eso el umbral es de 30 señales por contexto.
Puedes bajarlo con `pausa_minimo_senales`, sabiendo que entre más bajo, más pausas por azar.

Pausar contextos no convierte una regla perdedora en ganadora: quita lo peor de lo que hay. Lo
que el marcador y los resúmenes muestren después de unas semanas es lo que vuelve al laboratorio
como hipótesis nueva.

## 10. Noticias

Cada 12 horas el bot baja el calendario económico de la semana y no abre operaciones desde 30
minutos antes hasta 30 minutos después de una noticia de alto impacto de alguna de las dos monedas
del par. Las operaciones ya abiertas se dejan con su stop.

Dos límites que conviene conocer:

- El archivo del calendario no dice en qué zona horaria vienen las horas. El bot las lee como
  UTC, deducido de una noticia de horario conocido. La primera semana compara dos o tres con el
  calendario de la página: `python -m fxbot.live.news practica\calendario.xml` las lista.
- Si no se puede bajar, el bot sigue operando sin ese filtro y el resumen del día lo avisa.

## 11. Practicar sobre historia

El mismo motor puede repasar meses pasados minuto a minuto, sin MetaTrader:

```powershell
python -m fxbot.live.run --replay --data datos --pairs EUR_USD,GBP_USD --start 2019-03-04 --end 2019-05-31 --out practica_2019
```

Tarda cerca de un minuto por mes y por par. Deja la misma bitácora y los mismos resúmenes.

## 12. Qué está comprobado y qué no

- **Comprobado.** El motor minuto a minuto decide igual que el simulador del laboratorio: al
  repasar tres meses de EUR/USD y GBP/USD de 2019 dio las mismas 316 operaciones, con el mismo
  resultado cada una. Hay una prueba automática que lo repite con datos sintéticos.
- **Sin comprobar contra un MetaTrader real.** El conector se escribió leyendo la librería
  oficial y se probó con un doble que la imita, porque esa librería solo corre en Windows. En la
  primera sesión mira que:
  1. `--check` termine con `Todo listo.`
  2. La primera operación aparezca en la pestaña **Operaciones** de MetaTrader con S/L y T/P.
  3. Al cerrarse, quede en la bitácora con su motivo (stop, objetivo u hora).
  4. A las 5 p. m. de Nueva York aparezca el resumen del día.

  Si algo de eso falla, copia el mensaje de error: se corrige rápido.
- **La demo es más amable que la realidad.** En demo las órdenes se llenan siempre y al precio
  pedido. Con dinero real hay deslizamiento y rechazos, sobre todo cerca de noticias.

Nada de esto es asesoría financiera.
