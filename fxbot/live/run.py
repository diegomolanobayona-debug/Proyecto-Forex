"""Arranca el bot de practica.

    python -m fxbot.live.run --config config.toml --check     solo revisa la conexion, no opera
    python -m fxbot.live.run --config config.toml             opera en la cuenta demo
    python -m fxbot.live.run --replay --data datos --pairs EUR_USD --start 2019-01-01 --end 2019-03-31
                                                              practica sobre datos historicos

Para detenerlo: Ctrl+C, o crear en la carpeta de trabajo un archivo llamado PARAR (deja de abrir
operaciones y sale; las abiertas conservan su stop y su objetivo en el broker) o CERRAR_TODO
(cierra todo y sale).
"""
from __future__ import annotations

import argparse
import time
from dataclasses import fields
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..data import load_parquet
from . import news
from .broker import PaperBroker
from .engine import Engine, EngineConfig, clock  # noqa: F401  (clock tambien lo usa live)
from .journal import Journal
from .review import daily_summary, run_postmortems, run_shadows, update_pauses

try:
    import tomllib
except ImportError:                       # Python 3.10
    import tomli as tomllib

KEYS = {   # nombres en la configuracion -> campos del motor
    "pares": "pairs", "estrategias": "strategies", "riesgo_por_operacion_pct": "risk_pct",
    "permitir_lote_minimo": "allow_min_lot", "spread_maximo_veces": "max_spread_mult",
    "noticias_minutos_antes": "news_before_min", "noticias_minutos_despues": "news_after_min",
    "frenos": "brakes", "freno_perdida_diaria_r": "daily_loss_r", "freno_perdidas_seguidas": "max_losing_streak",
    "freno_caida_r": "max_drawdown_r", "pausa_automatica": "auto_pause",
}


def keep_awake(on: bool, display: bool = True) -> bool:
    """Le pide a Windows que no suspenda el equipo mientras el bot corre.

    Es lo mismo que hacen los reproductores de video. Con `display=True` tambien mantiene la
    pantalla encendida, porque en muchos portatiles con Windows 11 apagar la pantalla los manda a
    suspension aunque la configuracion diga "Nunca". No evita la suspension por cerrar la tapa.
    Devuelve False si no se pudo (por ejemplo, fuera de Windows).
    """
    import sys
    if sys.platform != "win32":
        return False
    import ctypes
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
    flags = ES_CONTINUOUS
    if on:
        flags |= ES_SYSTEM_REQUIRED | (ES_DISPLAY_REQUIRED if display else 0)
    return bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))


def load_config(path: str | Path) -> tuple[EngineConfig, dict]:
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    valid = {f.name for f in fields(EngineConfig)}
    kw = {}
    for k, v in raw.items():
        if KEYS.get(k) in valid:
            kw[KEYS[k]] = v
    if "pairs" not in kw:
        raise ValueError("Falta 'pares' en la configuracion.")
    if kw.get("brakes", "registrar") not in ("registrar", "frenar"):
        raise ValueError("'frenos' debe ser \"registrar\" o \"frenar\".")
    return EngineConfig(**kw), raw


def notifier(raw: dict):
    """Alertas al celular con ntfy (app gratuita). Se activa poniendo `ntfy_tema = "algo-dificil-de-adivinar"`
    en la configuracion y suscribiendose a ese tema en la app. Sin tema, no hace nada. Nunca frena al bot."""
    topic = str(raw.get("ntfy_tema", "")).strip()
    server = str(raw.get("ntfy_servidor", "https://ntfy.sh")).rstrip("/")

    def send(title: str, text: str) -> bool:
        print(f"[alerta] {title}: {text}")
        if not topic:
            return False
        import urllib.request
        try:
            req = urllib.request.Request(f"{server}/{topic}", data=text.encode("utf-8"),
                                         headers={"Title": title.encode("ascii", "replace").decode()})
            urllib.request.urlopen(req, timeout=5).close()
            return True
        except Exception as exc:
            print("no se pudo enviar la alerta:", exc)
            return False
    return send


def pending_days(out_dir: Path, today: int, lookback: int = 7) -> list[int]:
    """Dias habiles recientes sin resumen (por ejemplo, porque MetaTrader estuvo desconectado a las 17:00).
    Solo desde el primer resumen que existe: no inventa dias de antes de que el bot corriera."""
    from ..sessions import day_to_date
    folder = Path(out_dir) / "resumenes"
    done = {p.stem for p in folder.glob("*.md")}
    if not done:
        return []
    first = min(done)
    out = []
    for d in range(today - lookback, today):
        date = day_to_date(d)
        name = str(date.date())
        if date.dayofweek < 5 and name >= first and name not in done:
            out.append(d)
    return out


class DayEnd:
    """Lo que pasa al cerrar cada dia de trading (17:00 de Nueva York)."""

    def __init__(self, broker, journal: Journal, cfg: EngineConfig, out_dir: Path, raw: dict | None = None,
                 calendar_status=lambda: ""):
        self.broker, self.journal, self.cfg, self.out = broker, journal, cfg, Path(out_dir)
        raw = raw or {}
        self.min_n = int(raw.get("pausa_minimo_senales", 30))
        self.t_pause = float(raw.get("pausa_umbral_t", -2.0))
        self.calendar_status = calendar_status
        self.tz = raw.get("zona_horaria", "UTC")
        (self.out / "resumenes").mkdir(parents=True, exist_ok=True)

    def __call__(self, day: int) -> None:
        bars = {p: self.broker.bars(p, self.cfg.buffer_bars) for p in self.cfg.pairs}
        run_postmortems(self.journal, day, bars)
        run_shadows(self.journal, day, bars)
        now = self.broker.now()
        changes = update_pauses(self.journal, now, self.min_n, self.t_pause) if self.cfg.auto_pause else []
        try:                                   # sin conexion con MetaTrader el resumen sale igual, sin capital
            equity = self.broker.equity()
        except Exception as exc:
            equity = None
            self.journal.event(now, "aviso", f"resumen sin capital: {exc!r}")
        if equity is not None:
            self.journal.mark_equity(now, equity)
        text = daily_summary(self.journal, day, equity, changes, self.calendar_status(), tz=self.tz)
        from ..sessions import day_to_date
        (self.out / "resumenes" / f"{day_to_date(day).date()}.md").write_text(text, encoding="utf-8")
        try:                                   # calendario de ganancias y pérdidas (no debe frenar al bot)
            from .calendario import write as write_calendar
            write_calendar(self.out)
        except Exception as exc:
            print("no se pudo actualizar el calendario:", exc)


# ------------------------------------------------------------------ practica sobre historia
def replay(data: dict[str, pd.DataFrame], cfg: EngineConfig, out_dir: str | Path, start=None,
           balance: float = 10_000.0, calendar=None, progress: bool = False, raw: dict | None = None) -> Journal:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    journal = Journal(out_dir / "bitacora.sqlite")
    broker = PaperBroker(data, balance=balance)
    cfg.use_real_spread = False
    day_end = DayEnd(broker, journal, cfg, out_dir, raw)
    engine = Engine(broker, journal, cfg, calendar=calendar, on_day_end=day_end)
    if start is not None:
        broker.seek(start)
    last_print = None
    while not broker.done():
        engine.step()
        broker.process_bar()
        if progress:
            month = str(broker.now())[:7]
            if month != last_print:
                print("  ", month, flush=True)
                last_print = month
        if not broker.advance():
            break
    engine._record_closed()
    if engine._day is not None:
        broker._k = min(broker._k, len(broker._clock) - 1)
        day_end(engine._day)
    return journal


# ------------------------------------------------------------------ cuenta demo
def check(broker, cfg: EngineConfig, cal_path: Path, raw: dict | None = None) -> bool:
    ok = True
    info = broker.account_summary()
    print("Cuenta:", info)
    if not info["trading_algoritmico"]:
        print("  FALTA: activar 'Trading algoritmico' en MetaTrader 5 (boton de la barra superior).")
        ok = False
    if not info["cuenta_tipo_hedge"]:
        print("  AVISO: la cuenta no es de tipo Hedge. Con dos estrategias en el mismo par se mezclarian las "
              "operaciones. Abre la demo como cuenta Hedge.")
        ok = False
    for pair in cfg.pairs:
        sym, spec = broker.symbol(pair), broker.spec(pair)
        rule = broker.detect_offset(pair)
        q = broker.quote(pair)
        bars = broker.bars(pair, cfg.buffer_bars) if rule is not None else []
        spread = f"{(q.ask - q.bid) / spec.pip:.1f} pips" if q else "sin precio"
        print(f"{pair}: simbolo {sym}, lote minimo {spec.min_lot}, spread {spread}, "
              f"horario del servidor {rule}, velas disponibles {len(bars)}")
        if rule is None:
            print("  AVISO: mercado cerrado, no se pudo detectar el horario del servidor. Repite con el mercado abierto.")
            ok = False
        elif len(bars) < 1500:
            print("  FALTA: historial de velas de 1 minuto (abre el grafico M1 del par y desplazate hacia atras).")
            ok = False
    for pair in raw.get("indices", []) if raw else []:
        try:
            sym, spec = broker.symbol(pair), broker.spec(pair)
        except Exception as exc:
            print(f"{pair}: {exc}")
            ok = False
            continue
        closes = broker.daily_closes(pair)
        q = broker.quote(pair)
        price = (q.bid + q.ask) / 2 if q else float("nan")
        lot_value = price * spec.money_per_price_unit * spec.min_lot
        print(f"{pair}: simbolo {sym}, lote minimo {spec.min_lot} (vale unos {lot_value:,.0f} {info['moneda']}), "
              f"dias de historia {len(closes)}")
        if len(closes) < 205:
            print("  FALTA: historia diaria. Abre el grafico H1 de ese simbolo y desplazate hacia atras.")
            ok = False
        tope = info["capital"] * float(raw.get("indices_exposicion_pct", 50.0)) / 100.0
        if lot_value == lot_value and lot_value > tope:
            print(f"  AVISO: el lote minimo ({lot_value:,.0f}) supera la exposicion maxima ({tope:,.0f}). "
                  "Las senales de compra quedaran omitidas.")
    print("Calendario de noticias:", news.update_if_old(cal_path))
    cal = news.Calendar.from_file(cal_path)
    high = [e for e in cal.events if e.impact == "High"]
    print(f"  {len(high)} noticias de alto impacto esta semana" + (f"; la proxima leida: {high[0].title}" if high else ""))
    print("\nTodo listo." if ok else "\nHay cosas por arreglar antes de operar.")
    return ok


def live(config_path: str, check_only: bool = False, mt5=None, max_minutes: int | None = None) -> None:
    from .mt5 import MT5Broker
    cfg, raw = load_config(config_path)
    work = Path(raw.get("carpeta", "practica"))
    work.mkdir(parents=True, exist_ok=True)
    cal_path = work / "calendario.xml"
    broker = MT5Broker(mt5=mt5, symbols=raw.get("simbolos"),
                       server_offset=raw.get("desfase_servidor_horas", "auto"))
    broker.connect(raw.get("ruta_terminal"))
    try:
        if check_only:
            check(broker, cfg, cal_path, raw)
            return
        journal = Journal(work / "bitacora.sqlite")
        state = {"cal": news.Calendar.from_file(cal_path), "status": news.update_if_old(cal_path)}

        def calendar_status() -> str:
            return state["status"] + (" (sin eventos vigentes: el filtro de noticias no esta actuando)"
                                      if state["cal"].stale(broker.now()) else "")

        notify = notifier(raw)
        day_end = DayEnd(broker, journal, cfg, work, raw, calendar_status)
        engine = Engine(broker, journal, cfg, calendar=state["cal"], on_day_end=day_end)
        dips = None
        if raw.get("indices"):
            from .indices import IndexDips
            dips = IndexDips(broker, journal, raw["indices"], raw.get("indices_exposicion_pct", 50.0),
                             raw.get("indices_stop_pct", 10.0), notify=notify)
        conn = {"caida": None, "intentos": 0, "proximo": 0, "recuperar": True}
        broker.adopt(journal.open_tickets())
        display_on = bool(raw.get("mantener_pantalla_encendida", True))
        if keep_awake(True, display_on):
            print("Windows no va a suspender el equipo mientras el bot este corriendo"
                  + (" (la pantalla queda encendida; puedes bajarle el brillo)." if display_on else "."))
        resumen = {k: v for k, v in broker.account_summary().items() if k != "cuenta"}   # sin numero de cuenta
        journal.event(broker.now(), "arranque", str(resumen))
        print(f"Bot de practica en marcha. Bitacora y resumenes en: {work.resolve()}")
        minutes = 0
        while max_minutes is None or minutes < max_minutes:
            if (work / "CERRAR_TODO").exists():
                for pos in broker.positions():
                    tr = broker.close(pos.ticket, "manual")
                    if tr is not None:
                        journal.close_trade(tr)
                journal.event(broker.now(), "parada", "CERRAR_TODO")
                break
            if (work / "PARAR").exists():
                journal.event(broker.now(), "parada", "PARAR")
                break
            if minutes % 60 == 0:
                state["status"] = news.update_if_old(cal_path)
                state["cal"] = engine.calendar = news.Calendar.from_file(cal_path)
            # latido: archivo con la hora de la ultima vuelta (si deja de cambiar, el bot esta colgado o apagado)
            try:
                (work / "latido.txt").write_text(f"{datetime.now(timezone.utc).isoformat()} "
                                                 f"conectado={conn['caida'] is None}\n", encoding="utf-8")
            except OSError:
                pass
            if not broker.alive():                         # MetaTrader no responde (4 dic: 23 h sin datos)
                if conn["caida"] is None:
                    conn.update(caida=broker.now(), intentos=0, proximo=minutes)
                    journal.event(broker.now(), "desconectado", "MetaTrader 5 no responde; se intenta reconectar")
                    notify("fxbot: MetaTrader desconectado", "El bot no recibe datos. Intentando reconectar.")
                if minutes >= conn["proximo"]:
                    conn["intentos"] += 1
                    broker.reconnect(raw.get("ruta_terminal"))
                    conn["proximo"] = minutes + min(2 ** conn["intentos"], 15)   # 2, 4, 8, 15, 15... minutos
            if conn["caida"] is not None and broker.alive():
                journal.event(broker.now(), "reconectado", f"sin conexion desde {conn['caida']}")
                notify("fxbot: MetaTrader reconectado", f"Sin conexion desde {conn['caida']} (UTC).")
                conn.update(caida=None, recuperar=True)
            if conn["caida"] is None:
                try:
                    if broker.detect_offset(cfg.pairs[0]) is not None:
                        engine.step()
                        if conn["recuperar"]:              # resumenes de dias que quedaron sin hacer
                            conn["recuperar"] = False
                            for d in pending_days(work, clock(broker.now())[1]):
                                try:
                                    day_end(d)
                                    journal.event(broker.now(), "aviso", f"resumen recuperado del dia {d}")
                                except Exception as exc:
                                    journal.event(broker.now(), "error", f"resumen pendiente {d}: {exc!r}")
                except Exception as exc:                   # un fallo de un minuto no tumba el bot
                    if type(exc).__name__ == "NotDemoError":
                        raise
                    journal.event(broker.now(), "error", repr(exc))
                    print("error:", exc)
                if dips is not None:                       # aparte: un error del forex no le quita su minuto
                    try:
                        dips.step(broker.now())
                    except Exception as exc:
                        if type(exc).__name__ == "NotDemoError":
                            raise
                        journal.event(broker.now(), "error", f"compra de caidas: {exc!r}")
                        print("error en la compra de caidas:", exc)
            if minutes % 30 == 0:
                print(datetime.now().strftime("%H:%M"), "en marcha;", len(broker.positions()), "operaciones abiertas")
            minutes += 1
            if minutes % 10 == 0:
                keep_awake(True, display_on)                  # se renueva por si Windows lo olvido
            if mt5 is None:
                now = datetime.now(timezone.utc)
                time.sleep(max(1.0, 61.0 - now.second - now.microsecond / 1e6))   # 1 s despues de cada minuto
                if datetime.now(timezone.utc).minute % 5 == 0:                    # esperar el primer precio
                    t0 = time.time()
                    while time.time() - t0 < 20 and not all(broker.fresh(p) for p in cfg.pairs):
                        time.sleep(1.0)
    finally:
        keep_awake(False)
        broker.shutdown()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--data", default="datos")
    ap.add_argument("--pairs", default="EUR_USD")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--out", default="practica_historica")
    a = ap.parse_args()
    if a.replay:
        pairs = a.pairs.split(",")
        cfg, raw = load_config(a.config) if a.config else (EngineConfig(pairs=pairs), {})
        cfg.pairs = pairs
        warm = str((pd.Timestamp(a.start) - pd.Timedelta(days=10)).date()) if a.start else None
        data = {p: load_parquet(Path(a.data) / f"{p}_M1.parquet", warm, a.end) for p in pairs}
        j = replay(data, cfg, a.out, start=a.start, progress=True, raw=raw,
                   balance=float(raw.get("capital_practica", 1000.0)))
        from .review import scorecard, scorecard_text
        print(scorecard_text(scorecard(j)))
        print(f"Bitacora y resumenes en: {Path(a.out).resolve()}")
    else:
        if not a.config:
            ap.error("falta --config")
        live(a.config, check_only=a.check)


if __name__ == "__main__":
    main()
