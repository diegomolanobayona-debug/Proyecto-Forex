"""Prueba de la estrategia del video "HF AI Bot" (pedido del 5 dic 2026).

Idea que se prueba: varias posiciones chicas abiertas a la vez; cada una se cierra apenas gana una meta
fija en USD (1-1,5 USD); las perdedoras se aguantan (sin stop o con stop lejano) esperando que vuelva;
al cerrar, se reabre en la vela siguiente. Cuenta chica (33-50 USD) y mucho apalancamiento.

Como se simula
- n_pos "cadenas" independientes; la cadena k abre por primera vez en la vela k de la ventana.
- Entrada a la apertura: compra al ask, venta al bid. Direccion: "momento" (color de la vela anterior)
  o "azar" (moneda al aire, semilla fija).
- Meta y stop en precio = USD / (contrato * lote). Compra cierra en bid, venta en ask.
- Misma vela toca meta y stop: "conservador" = stop primero; "optimista" = meta primero.
- Hueco: si la vela abre pasada el stop, se cierra a la apertura (peor que el stop).
- Cierre de cuenta (stop out): en cada vela se mira el peor precio de la vela para todas las posiciones
  abiertas a la vez (compras en bid minimo, ventas en ask maximo). Si el capital <= 0 o el nivel de margen
  < stop_out %, se cierra todo a esos precios y la cuenta queda quemada (no se repone).
- Lo que siga abierto al final de la ventana se cierra al cierre de la ultima vela (resultado a fin de mes).
- Ventanas: desde el primer dia con datos de cada mes, N dias habiles (por defecto 20). Cada ventana es
  una cuenta nueva con el capital inicial.

Datos (solo guardados, sin MetaTrader): oro H1 de historia_mt5.zip (precio bid, hora del servidor; ask =
bid + spread del archivo o un spread fijo); EURUSD y US500 M1 bid/ask de los caches de auditoria_tmp/.
Con H1 el orden dentro de la vela no se ve: por eso el oro se corre con las dos reglas de orden.

Uso: python scripts/prueba_metas_chicas.py [--mercados xauusd eurusd usa500idxusd] [--dias 20]
"""
from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
TMP = RAIZ / "auditoria_tmp"

CONTRATO = {"xauusd": 100.0, "eurusd": 100_000.0, "usa500idxusd": 1.0}
# lev y stop_out generosos a proposito: el video muestra nivel de margen 5,85 % sin cierre.
CONFIG = {
    "xauusd": dict(fuente="h1", E0=33.0, n_pos=10, q=0.02, lev=2000, stop_out=5.0,
                   spreads=["archivo", 0.30], ordenes=["conservador", "optimista"]),
    "eurusd": dict(fuente="m1", E0=50.0, n_pos=10, q=0.02, lev=500, stop_out=5.0,
                   spreads=["archivo"], ordenes=["conservador"]),
    "usa500idxusd": dict(fuente="m1", E0=50.0, n_pos=10, q=0.1, lev=200, stop_out=5.0,
                         spreads=["archivo"], ordenes=["conservador"]),
}
METAS = [0.5, 1.0, 1.5, 3.0]
STOPS = [None, 1.0, 3.0, 10.0]          # multiplo de la meta; None = sin stop
SEMILLA = 42


# ---------------------------------------------------------------- datos
def cargar(mercado: str, spread) -> dict:
    if CONFIG[mercado]["fuente"] == "h1":
        with zipfile.ZipFile(RAIZ / "historia_mt5.zip") as z:
            d = pd.read_csv(z.open(f"{mercado.upper()}_H1.csv"))
        t = pd.to_datetime(d["time_servidor"]).to_numpy()          # hora del servidor, sin zona
        sp = d["spread"].to_numpy(float) * 0.01 if spread == "archivo" else np.full(len(d), float(spread))
        bo, bh, bl, bc = (d[c].to_numpy(float) for c in ("open", "high", "low", "close"))
        return dict(t=t, bo=bo, bh=bh, bl=bl, bc=bc, ao=bo + sp, ah=bh + sp, al=bl + sp, ac=bc + sp)
    d = pd.read_parquet(TMP / f"{mercado}_m1.parquet")
    t = pd.to_datetime(d["timestamp"], unit="ms").to_numpy()
    out = {"t": t}
    for k, c in (("bo", "open_b"), ("bh", "high_b"), ("bl", "low_b"), ("bc", "close_b"),
                 ("ao", "open_a"), ("ah", "high_a"), ("al", "low_a"), ("ac", "close_a")):
        out[k] = d[c].to_numpy(float)
    return out


def ventanas(t: np.ndarray, dias: int) -> list[tuple[int, int]]:
    """[ini, fin) en indices: del primer dia con datos de cada mes, `dias` dias habiles."""
    dias_t = t.astype("datetime64[D]")
    res = []
    for m in np.unique(t.astype("datetime64[M]")):
        i0 = np.searchsorted(t, m.astype("datetime64[ns]"))
        if i0 >= len(t):
            continue
        fin = np.busday_offset(dias_t[i0], dias, roll="forward")      # primer dia habil fuera
        i1 = int(np.searchsorted(dias_t, fin))
        if i1 < len(t):                                                # solo ventanas completas
            res.append((int(i0), i1))
    return res


# ---------------------------------------------------------------- una cadena
def _primer_toque(x: dict, s: int, n: int, lado: int, tp: float, sl: float, orden: str):
    """Primera vela >= s donde se toca meta o stop. Devuelve (vela, precio, gano) o None."""
    paso = 64
    i = s
    while i < n:
        j = min(n, i + paso)
        if lado == 1:
            g = x["bh"][i:j] >= tp
            p = x["bl"][i:j] <= sl if sl == sl else np.zeros(j - i, bool)
        else:
            g = x["al"][i:j] <= tp
            p = x["ah"][i:j] >= sl if sl == sl else np.zeros(j - i, bool)
        a = g | p
        if a.any():
            r = int(np.argmax(a))
            v = i + r
            gano = bool(g[r]) and not (p[r] and orden == "conservador")
            if gano:
                return v, tp, True
            if lado == 1:
                return v, min(sl, x["bo"][v]), False                    # hueco: abre por debajo
            return v, max(sl, x["ao"][v]), False
        i = j
        paso = min(paso * 4, 1 << 16)
    return None


def cadena(x: dict, i0: int, n: int, cq: float, meta: float, stop, direc: str, orden: str,
           rng) -> list[tuple]:
    """Operaciones de una cadena: (entrada, salida, lado, precio_ent, precio_sal, forzada)."""
    ops = []
    mp = meta / cq
    sp = stop / cq if stop is not None else np.nan
    i = i0
    while i < n:
        if direc == "momento":
            lado = 1 if i == 0 or x["bc"][i - 1] >= x["bo"][i - 1] else -1
        else:
            lado = 1 if rng.random() < 0.5 else -1
        ep = x["ao"][i] if lado == 1 else x["bo"][i]
        tp, sl = ep + lado * mp, ep - lado * sp
        r = _primer_toque(x, i, n, lado, tp, sl, orden)
        if r is None:
            xp = x["bc"][n - 1] if lado == 1 else x["ac"][n - 1]
            ops.append((i, n - 1, lado, ep, xp, True))
            break
        v, xp, _ = r
        ops.append((i, v, lado, ep, xp, False))
        i = v + 1
    return ops


# ---------------------------------------------------------------- una cuenta (ventana)
def cuenta(x: dict, cfg: dict, cq: float, meta: float, stop, direc: str, orden: str, rng) -> dict:
    n = len(x["t"])
    ops = []
    for k in range(min(cfg["n_pos"], n)):
        ops += cadena(x, k, n, cq, meta, stop, direc, orden, rng)
    ops.sort(key=lambda o: o[1])
    e = np.array([o[0] for o in ops]); s = np.array([o[1] for o in ops])
    lado = np.array([o[2] for o in ops]); ep = np.array([o[3] for o in ops])
    xp = np.array([o[4] for o in ops]); forz = np.array([o[5] for o in ops])
    pnl = lado * (xp - ep) * cq

    def acum(ini, fin, val):                         # suma de val sobre velas [ini, fin]
        d = np.zeros(n + 1)
        np.add.at(d, ini, val); np.add.at(d, fin + 1, -val)
        return np.cumsum(d[:-1])

    L, S = lado == 1, lado == -1
    # peor capital de cada vela: abiertas valuadas al peor precio de la vela. Conservador: la que sale en
    # la vela cuenta como abierta en esa vela (el extremo pudo ser antes de la salida). Optimista: sale
    # antes del extremo (cuenta como cerrada en su vela de salida).
    opt = 1 if orden == "optimista" else 0
    sv = s - opt
    nL, eL = acum(e[L], sv[L], 1.0), acum(e[L], sv[L], ep[L])
    nS, eS = acum(e[S], sv[S], 1.0), acum(e[S], sv[S], ep[S])
    margen = acum(e, sv, ep * cq / cfg["lev"])
    real_antes = acum(sv + 1, np.full(len(s), n - 1), pnl) if len(s) else np.zeros(n)
    peor = cfg["E0"] + real_antes + cq * (nL * x["bl"] - eL + eS - nS * x["ah"])
    with np.errstate(divide="ignore", invalid="ignore"):
        nivel = np.where(margen > 0, peor / margen * 100, np.inf)
    quema = np.flatnonzero((peor <= 0) | (nivel < cfg["stop_out"]))

    quemada = len(quema) > 0
    if quemada:
        b = int(quema[0])
        vivas = (e <= b) & (sv >= b)
        cerradas = sv < b
        xp = np.where(vivas, np.where(L, x["bl"][b], x["ah"][b]), xp)
        pnl = np.where(vivas, lado * (xp - ep) * cq, pnl)
        usar = cerradas | vivas
        forz = np.where(vivas, True, forz)
        e, s, lado, ep, pnl, forz = e[usar], np.where(vivas, b, s)[usar], lado[usar], ep[usar], pnl[usar], forz[usar]
        L, S = lado == 1, lado == -1
        fin_cuenta = b
    else:
        fin_cuenta = n - 1

    # capital al cierre de cada vela (para la caida maxima): abiertas en [entrada, salida-1]
    m = s > e
    nLc, eLc = acum(e[L & m], s[L & m] - 1, 1.0), acum(e[L & m], s[L & m] - 1, ep[L & m])
    nSc, eSc = acum(e[S & m], s[S & m] - 1, 1.0), acum(e[S & m], s[S & m] - 1, ep[S & m])
    real = acum(s, np.full(len(s), n - 1), pnl)
    cap = cfg["E0"] + real + cq * (nLc * x["bc"] - eLc + eSc - nSc * x["ac"])
    cap = cap[: fin_cuenta + 1]
    if quemada:
        cap[-1] = cfg["E0"] + pnl.sum()
    pico = np.maximum.accumulate(np.maximum(cap, cfg["E0"]))
    caida = pico - cap

    norm = ~forz
    pn = pnl[np.argsort(s, kind="stable")]
    racha = mx = 0
    for p in pn:
        racha = racha + 1 if p <= 0 else 0
        mx = max(mx, racha)
    return dict(
        ops=len(pnl), ops_normales=int(norm.sum()), ganadas=int((pnl > 0).sum()),
        pnl_total=float(pnl.sum()), pnl_normales=float(pnl[norm].sum()),
        resultado=float(cap[-1] - cfg["E0"]), quemada=quemada,
        dias_hasta_quemar=float((x["t"][fin_cuenta] - x["t"][0]) / np.timedelta64(1, "D")) if quemada else np.nan,
        caida_max=float(caida.max()), caida_max_pct=float((caida / pico).max() * 100),
        peor_racha=int(mx), cap_min=float(peor[: fin_cuenta + 1].min()),
    )


# ---------------------------------------------------------------- barrido
def barrer(mercado: str, dias: int, direcciones: list[str]) -> pd.DataFrame:
    cfg = CONFIG[mercado]
    filas = []
    for spread in cfg["spreads"]:
        x = cargar(mercado, spread)
        vs = ventanas(x["t"], dias)
        cq = CONTRATO[mercado] * cfg["q"]
        print(f"{mercado} spread={spread}: {len(vs)} ventanas de {dias} dias habiles", flush=True)
        for orden in cfg["ordenes"]:
            for direc in direcciones:
                for meta in METAS:
                    for mult in STOPS:
                        stop = None if mult is None else meta * mult
                        rng = np.random.default_rng(SEMILLA)
                        rs = []
                        for i0, i1 in vs:
                            xs = {k: v[i0:i1] for k, v in x.items()}
                            r = cuenta(xs, cfg, cq, meta, stop, direc, orden, rng)
                            r["mes"] = str(x["t"][i0])[:7]
                            rs.append(r)
                        d = pd.DataFrame(rs)
                        ops = d["ops"].sum()
                        filas.append(dict(
                            mercado=mercado, spread=spread, orden=orden, direccion=direc, meta_usd=meta,
                            stop_usd="sin stop" if stop is None else stop, ventanas=len(d),
                            pct_quemadas=round(d["quemada"].mean() * 100, 1),
                            dias_med_quemar=round(d["dias_hasta_quemar"].median(), 1),
                            resultado_mediana=round(d["resultado"].median(), 2),
                            resultado_medio=round(d["resultado"].mean(), 2),
                            resultado_p10=round(d["resultado"].quantile(0.10), 2),
                            meses_ganadores_pct=round((d["resultado"] > 0).mean() * 100, 1),
                            ops_por_mes=round(ops / len(d), 1),
                            acierto_pct=round(d["ganadas"].sum() / ops * 100, 1) if ops else np.nan,
                            expect_usd_op=round(d["pnl_total"].sum() / ops, 4) if ops else np.nan,
                            caida_max_med_pct=round(d["caida_max_pct"].median(), 1),
                            peor_racha_max=int(d["peor_racha"].max()),
                        ))
                        f = filas[-1]
                        print(f"  {orden[:5]} {direc[:5]} meta {meta} stop {f['stop_usd']}: quemadas "
                              f"{f['pct_quemadas']}%  mediana {f['resultado_mediana']}  "
                              f"acierto {f['acierto_pct']}%  E/op {f['expect_usd_op']}", flush=True)
    return pd.DataFrame(filas)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mercados", nargs="+", default=list(CONFIG), choices=list(CONFIG))
    ap.add_argument("--dias", type=int, default=20)
    ap.add_argument("--direcciones", nargs="+", default=["momento", "azar"], choices=["momento", "azar"])
    a = ap.parse_args()
    TMP.mkdir(exist_ok=True)
    for mk in a.mercados:
        df = barrer(mk, a.dias, a.direcciones)
        df.to_csv(TMP / f"metas_chicas_{mk}.csv", index=False)
        print(f"guardado {TMP / f'metas_chicas_{mk}.csv'}", flush=True)


if __name__ == "__main__":
    main()
