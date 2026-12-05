"""Calendario economico: el bot no abre operaciones alrededor de noticias de alto impacto.

Fuente: el archivo semanal que publica Forex Factory (XML). El archivo no declara zona
horaria; aqui se lee como UTC. Eso se dedujo de un dato conocido (la inflacion de China sale a
las 09:30 de Pekin y el archivo la trae a la 1:30am), asi que conviene confirmarlo la primera
semana comparando un par de eventos con la pagina del calendario.

    python -m fxbot.live.news --update calendario.xml      descarga la semana actual
    python -m fxbot.live.news calendario.xml               muestra los eventos de alto impacto
"""
from __future__ import annotations

import argparse
import os
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"


@dataclass(frozen=True)
class NewsEvent:
    when: np.datetime64       # UTC
    currency: str
    impact: str               # "High", "Medium", "Low", "Holiday"
    title: str


def parse_xml(text: str | bytes) -> list[NewsEvent]:
    root = ET.fromstring(text)
    out = []
    for ev in root.iter("event"):
        get = lambda tag: (ev.findtext(tag) or "").strip()      # noqa: E731
        date, hour = get("date"), get("time").lower()
        if not date or not hour or hour[0].isalpha():           # "All Day", "Tentative"
            continue
        try:
            ts = pd.to_datetime(f"{date} {hour}", format="%m-%d-%Y %I:%M%p")
        except (ValueError, TypeError):
            continue
        out.append(NewsEvent(ts.to_datetime64().astype("datetime64[ns]"), get("country").upper(),
                             get("impact").capitalize(), get("title")))
    return sorted(out, key=lambda e: e.when)


class Calendar:
    def __init__(self, events: list[NewsEvent] | None = None, loaded_at: float | None = None):
        self.events = events or []
        self.loaded_at = loaded_at

    @classmethod
    def from_file(cls, path: str | Path) -> "Calendar":
        path = Path(path)
        if not path.exists():
            return cls([], None)
        return cls(parse_xml(path.read_bytes()), os.path.getmtime(path))

    def stale(self, now) -> bool:
        """True si no hay ningun evento de hoy en adelante: el archivo es de una semana vieja."""
        now = pd.Timestamp(now).to_datetime64()
        return not any(e.when >= now - np.timedelta64(1, "D") for e in self.events)

    def blocking(self, pair: str, now, before_min: int = 30, after_min: int = 30,
                 impact: str = "High") -> NewsEvent | None:
        """Devuelve la noticia que bloquea abrir en `pair` ahora, o None."""
        now = pd.Timestamp(now).to_datetime64().astype("datetime64[ns]")
        ccy = set(pair.split("_"))
        lo, hi = now - np.timedelta64(after_min, "m"), now + np.timedelta64(before_min, "m")
        for e in self.events:
            if e.impact == impact and e.currency in ccy and lo <= e.when <= hi:
                return e
        return None


def update(path: str | Path, url: str = FEED_URL, timeout: int = 20) -> int:
    """Descarga el calendario de la semana. Devuelve cuantos eventos trae."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 fxbot"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    events = parse_xml(data)                      # si no se puede leer, no se pisa el archivo anterior
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)
    return len(events)


def update_if_old(path: str | Path, max_age_hours: float = 12.0) -> str:
    """Refresca el archivo si tiene mas de `max_age_hours`. Nunca lanza error: devuelve el estado."""
    path = Path(path)
    if path.exists() and (time.time() - os.path.getmtime(path)) < max_age_hours * 3600:
        return "vigente"
    try:
        return f"actualizado ({update(path)} eventos)"
    except Exception as exc:                      # sin internet, pagina caida, formato distinto...
        return f"no se pudo actualizar: {exc}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args()
    if a.update:
        print("eventos descargados:", update(a.path))
    cal = Calendar.from_file(a.path)
    for e in cal.events:
        if e.impact == "High":
            print(pd.Timestamp(e.when).strftime("%Y-%m-%d %H:%M UTC"), e.currency, e.title)


if __name__ == "__main__":
    main()
