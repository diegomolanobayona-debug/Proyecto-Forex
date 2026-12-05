"""Calendario de ganancias y pérdidas (P&L) del bot, como el de las apps de los brokers.

Lee la bitácora (`practica/bitacora.sqlite`) y escribe `practica/calendario_pyg.html`: un mes por
bloque, lunes a viernes, cada día en verde si cerró en ganancia y en rojo si cerró en pérdida, con el
dinero, las R y el número de operaciones. Arriba van los totales del mes y del total.

El día de cada operación es su día de trading (`plan_day`): el día de forex que cierra a las 17:00 NY.
Solo cuentan las operaciones cerradas.

Uso manual:   python -m fxbot.live.calendario [carpeta_practica]
El bot lo regenera solo después de cada resumen diario (ver run.py).
"""
from __future__ import annotations

import calendar as _cal
import html
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from ..sessions import day_to_date

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def daily_pnl(db_path: str | Path) -> pd.DataFrame:
    """Una fila por día de trading con operaciones cerradas: fecha, dinero, R, operaciones, ganadas."""
    with sqlite3.connect(str(db_path)) as c:
        t = pd.read_sql("SELECT plan_day, pnl_money, r FROM trades WHERE t_out IS NOT NULL", c)
    if t.empty:
        return pd.DataFrame(columns=["fecha", "dinero", "r", "ops", "ganadas"])
    t["pnl_money"] = pd.to_numeric(t["pnl_money"], errors="coerce").fillna(0.0)
    t["r"] = pd.to_numeric(t["r"], errors="coerce").fillna(0.0)
    g = t.groupby("plan_day").agg(dinero=("pnl_money", "sum"), r=("r", "sum"), ops=("r", "size"),
                                  ganadas=("r", lambda x: int((x > 0).sum())))
    g["fecha"] = [day_to_date(int(d)).normalize().tz_localize(None) for d in g.index]
    return g.reset_index(drop=True).sort_values("fecha")


def _money(x: float) -> str:
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("+" if x > 0 else "−" if x < 0 else "") + s


def render(daily: pd.DataFrame, titulo: str = "Bot de práctica (demo)") -> str:
    hoy = pd.Timestamp.now().normalize()
    por_fecha = {r.fecha.date(): r for r in daily.itertuples(index=False)}
    if daily.empty:
        meses = [(hoy.year, hoy.month)]
    else:
        a, b = daily["fecha"].min(), max(daily["fecha"].max(), hoy)
        meses = sorted({(d.year, d.month) for d in pd.date_range(a.replace(day=1), b, freq="MS")}, reverse=True)

    def resumen(df):
        if df.empty:
            return "sin operaciones cerradas"
        dg = int((df["dinero"] > 0).sum())
        return (f"<b class='{'pos' if df.dinero.sum() >= 0 else 'neg'}'>{_money(df.dinero.sum())} USD</b>"
                f" · {df.r.sum():+.2f} R · {int(df.ops.sum())} operaciones · {dg} de {len(df)} días en verde")

    bloques = []
    for (y, m) in meses:
        dm = daily[(daily.fecha.dt.year == y) & (daily.fecha.dt.month == m)] if not daily.empty else daily
        filas = []
        for semana in _cal.Calendar(firstweekday=0).monthdatescalendar(y, m):
            if all(d.month != m for d in semana[:5]):
                continue                       # semana con lunes a viernes en otro mes
            celdas = []
            for d in semana[:5]:
                if d.month != m:
                    celdas.append("<td class='fuera'></td>")
                    continue
                r = por_fecha.get(d)
                es_hoy = " hoy" if d == hoy.date() else ""
                if r is None:
                    celdas.append(f"<td class='vacio{es_hoy}'><span class='n'>{d.day}</span></td>")
                    continue
                cls = "pos" if r.dinero > 0 else "neg" if r.dinero < 0 else "cero"
                celdas.append(f"<td class='{cls}{es_hoy}' title='{r.ganadas} de {r.ops} ganadas'>"
                              f"<span class='n'>{d.day}</span><span class='v'>{_money(r.dinero)}</span>"
                              f"<span class='d'>{r.r:+.1f} R · {r.ops} op</span></td>")
            filas.append("<tr>" + "".join(celdas) + "</tr>")
        bloques.append(f"<section><h2>{MESES[m - 1].capitalize()} {y}</h2><p class='res'>{resumen(dm)}</p>"
                       "<table><thead><tr><th>Lun</th><th>Mar</th><th>Mié</th><th>Jue</th><th>Vie</th></tr></thead>"
                       f"<tbody>{''.join(filas)}</tbody></table></section>")

    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Calendario P&amp;G</title>
<style>
:root{{--bg:#0f1420;--card:#171e2d;--txt:#e6ebf5;--mut:#8b95a8;--pos:#1f8a6b;--posb:#0f3b33;--neg:#d2416c;--negb:#4a1a2b}}
body{{margin:0;background:var(--bg);color:var(--txt);font:15px/1.4 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:760px;margin:0 auto;padding:24px 16px}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:var(--mut);margin:0 0 20px}}
section{{background:var(--card);border-radius:14px;padding:16px;margin-bottom:18px}}
h2{{font-size:18px;margin:0 0 4px}} .res{{color:var(--mut);margin:0 0 12px}}
b.pos{{color:#3fd3a5}} b.neg{{color:#ff6b93}}
table{{width:100%;border-collapse:separate;border-spacing:6px;table-layout:fixed}}
th{{color:var(--mut);font-weight:500;font-size:13px}}
td{{height:70px;border-radius:8px;text-align:center;vertical-align:middle;padding:4px}}
td.vacio{{background:#121826}} td.fuera{{background:transparent}}
td.pos{{background:var(--posb);color:#3fd3a5}} td.neg{{background:var(--negb);color:#ff6b93}} td.cero{{background:#222a3a}}
td.hoy{{outline:2px solid #4c8dff}}
.n{{display:block;color:var(--txt);font-size:15px}} .v{{display:block;font-weight:600;font-variant-numeric:tabular-nums}}
.d{{display:block;font-size:11px;opacity:.8}}
</style></head><body><main>
<h1>Calendario de ganancias y pérdidas</h1>
<p class="sub">{html.escape(titulo)} · Total: {resumen(daily)} · actualizado {pd.Timestamp.now():%Y-%m-%d %H:%M}</p>
{''.join(bloques)}
</main></body></html>"""


def write(out_dir: str | Path, titulo: str = "Bot de práctica (demo)") -> Path:
    out_dir = Path(out_dir)
    dest = out_dir / "calendario_pyg.html"
    dest.write_text(render(daily_pnl(out_dir / "bitacora.sqlite"), titulo), encoding="utf-8")
    return dest


if __name__ == "__main__":
    carpeta = sys.argv[1] if len(sys.argv) > 1 else "practica"
    print("Calendario escrito en:", write(carpeta).resolve())
