"""
Grip Circle (g-g-Diagramm) getrennt je Reifensatz (Nutzerauftrag 30.11.2026).

Reifensaetze (Grenzen aus Logbuch/Memory "mx5-tires"):
  Nankang NS-R2 205/40 R17   bis candump-2026-10-01_142300
  Hankook i*cept RS3 195/50 R16 (abgefahren) bis candump-2026-11-18_155537
  Falken HS02 195/50 R16     ab candump-2026-11-21_112203

Methode (bewusst gleich fuer alle drei Saetze):
  - LateralAcc_CAN/LongitudinalAcc_CAN (RCM) ueber can_traction_circle.load_log, Schaltphasen
    (Kupplung + 1 s) und v < 20 km/h raus.
  - 0,5-s-Mittel (zentriert) wie die 0,5-s-Spitze im Fahrzeugmodell der Rundensimulation.
  - Huelle je 15-Grad-Sektor: 99,5-%-Perzentil der Radien (robust gegen Einzelspitzen) und Maximum;
    Anzahl Proben mit r >= 0,3 g je Sektor als Datenbasis.
  - Limit-Belege: Proben mit ABS_Active_CAN oder TCS_Active_CAN = 1 (0x211 Bit 42/40) getrennt.

EINSCHRAENKUNG: Die Huelle zeigt, wie hart gefahren wurde, nicht das Reifenlimit - ausser
dort, wo ABS/TCS eingreifen. Temperatur/Naesse unterscheiden sich zwischen den Saetzen
(NS-R2 Sommer, Winterreifen Oktober/November).

Aufruf: scripts/run_capped.sh .venv/bin/python scripts/grip_circle_by_tire.py
"""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
import memguard  # noqa: E402
from can_traction_circle import load_log, load_channel  # noqa: E402

DB_PATH = "data/datalake.duckdb"
OUT_PNG = "results/grip_circle_by_tire.png"
OUT_JSON = "results/grip_circle_by_tire.json"

TIRES = [  # (Name, erster Log inkl., letzter Log inkl.)
    ("Nankang NS-R2", "", "candump-2026-10-01_142300"),
    ("Hankook RS3 (abgefahren)", "candump-2026-10-01_142301", "candump-2026-11-18_155537"),
    ("Falken HS02", "candump-2026-11-21_112203", "candump-9999"),
]
COLORS = ["#d62728", "#1f77b4", "#2ca02c"]
N_SECT = 24
SMOOTH_S = 0.5
V_MIN_KMH = 20.0
R_KEEP_G = 0.3     # nur Proben ab hier werden fuer die Perzentile behalten (spart RAM)
PCTL = 99.5
MIN_N_SECTOR = 50  # darunter gilt der Sektor als zu duenn belegt


def tire_of(log_id):
    for i, (_, a, b) in enumerate(TIRES):
        if a <= log_id <= b:
            return i
    return None


def smooth(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same") if n > 1 else x


def one_log(log_id):
    con = memguard.connect(DB_PATH, read_only=True)
    d = load_log(con, log_id)
    if d is None:
        return None
    t = d["t"]
    dt = np.median(np.diff(t)) if len(t) > 1 else 0.02
    n = max(1, int(round(SMOOTH_S / dt)))
    lat, lon = smooth(d["a_lat_g"], n), smooth(d["a_lon_g"], n)
    flags = np.zeros(len(t), dtype=bool)
    for ch in ("ABS_Active_CAN", "TCS_Active_CAN"):
        f = load_channel(con, log_id, ch)
        if not f.empty:  # Flag als "zuletzt bekannter Wert"
            i = np.clip(np.searchsorted(f["t"].values, t, side="right") - 1, 0, len(f) - 1)
            flags |= f["value"].values[i] > 0.5
    amb = load_channel(con, log_id, "AmbientTemp_CAN")
    con.close()
    ok = (~d["shifting"]) & (d["v_kmh"] > V_MIN_KMH)
    r = np.hypot(lat, lon)
    keep = ok & (r >= R_KEEP_G)
    return {
        "log_id": log_id, "drive_s": float(ok.sum() * dt),
        "lat": lat[keep].astype(np.float32), "lon": lon[keep].astype(np.float32),
        "lim_lat": lat[ok & flags].astype(np.float32), "lim_lon": lon[ok & flags].astype(np.float32),
        "amb_c": float(amb["value"].median()) if not amb.empty else None,
    }


def envelope(lat, lon):
    ang = np.arctan2(lon, lat)
    r = np.hypot(lat, lon)
    idx = np.clip(((ang + np.pi) / (2 * np.pi) * N_SECT).astype(int), 0, N_SECT - 1)
    p, mx, cnt = np.full(N_SECT, np.nan), np.full(N_SECT, np.nan), np.zeros(N_SECT, int)
    for i in range(N_SECT):
        ri = r[idx == i]
        cnt[i] = len(ri)
        if len(ri):
            p[i], mx[i] = np.percentile(ri, PCTL), ri.max()
    return p, mx, cnt


def main():
    import duckdb
    con = duckdb.connect(DB_PATH, read_only=True)
    logs = con.execute("SELECT DISTINCT log_id FROM logs WHERE log_id LIKE 'candump-%' ORDER BY 1").fetchdf()["log_id"]
    con.close()
    logs = [l for l in logs if tire_of(l) is not None]
    print(f"{len(logs)} CAN-Logs")
    parts = [p for p in memguard.bounded_map(one_log, logs) if p and p["drive_s"] > 0]

    centers = -np.pi + (np.arange(N_SECT) + 0.5) * 2 * np.pi / N_SECT
    res = []
    for k, (name, _, _) in enumerate(TIRES):
        ps = [p for p in parts if tire_of(p["log_id"]) == k]
        lat = np.concatenate([p["lat"] for p in ps]); lon = np.concatenate([p["lon"] for p in ps])
        llat = np.concatenate([p["lim_lat"] for p in ps]); llon = np.concatenate([p["lim_lon"] for p in ps])
        p, mx, cnt = envelope(lat, lon)
        amb = [p_["amb_c"] for p_ in ps if p_["amb_c"] is not None]
        sec = lambda deg: int(np.argmin(np.abs(np.degrees(centers) - deg)))  # noqa: E731
        # Kennwerte: quer = Mittel der Sektoren um +-0/180 Grad (links/rechts), Bremsen -90, Beschl. +90
        e = {
            "reifen": name, "logs": len(ps), "fahrzeit_h": round(sum(x["drive_s"] for x in ps) / 3600, 2),
            "aussentemp_median_c": round(float(np.median(amb)), 1) if amb else None,
            # je Achsrichtung das groessere der beiden angrenzenden 15-Grad-Sektoren
            "quer_minus_g": round(float(max(p[sec(-172.5)], p[sec(172.5)])), 3),
            "quer_plus_g": round(float(max(p[sec(-7.5)], p[sec(7.5)])), 3),
            "bremsen_g": round(float(max(p[sec(-97.5)], p[sec(-82.5)])), 3),
            "beschleunigen_g": round(float(max(p[sec(82.5)], p[sec(97.5)])), 3),
            "n_abs_tcs_proben": int(len(llat)),
            "abs_tcs_r_median_g": round(float(np.median(np.hypot(llat, llon))), 3) if len(llat) else None,
            "sektoren_grad": np.degrees(centers).round(1).tolist(),
            f"p{PCTL}_g": np.round(p, 3).tolist(), "max_g": np.round(mx, 3).tolist(), "n_ab_0_3g": cnt.tolist(),
        }
        res.append((e, p, mx, cnt, llat, llon))
        print(f"{name}: {e['logs']} Logs, {e['fahrzeit_h']} h, Aussen {e['aussentemp_median_c']} C | "
              f"P{PCTL}: quer - {e['quer_minus_g']} / + {e['quer_plus_g']}, Bremsen {e['bremsen_g']}, "
              f"Beschl. {e['beschleunigen_g']} g | ABS/TCS-Proben {e['n_abs_tcs_proben']} "
              f"(Median r {e['abs_tcs_r_median_g']}) | duenne Sektoren {int((cnt < MIN_N_SECTOR).sum())}/{N_SECT}")

    fig, axes = plt.subplots(1, 4, figsize=(22, 6), sharex=True, sharey=True)
    ring = np.append(np.arange(N_SECT), 0)
    for k, (e, p, mx, cnt, llat, llon) in enumerate(res):
        for ax in (axes[k], axes[3]):
            ax.plot(p[ring] * np.cos(centers[ring]), p[ring] * np.sin(centers[ring]), "-", color=COLORS[k],
                    lw=2, label=f"{e['reifen']} (P{PCTL})")
        ax = axes[k]
        ax.plot(mx[ring] * np.cos(centers[ring]), mx[ring] * np.sin(centers[ring]), ":", color=COLORS[k], lw=1,
                label="Maximum")
        thin = cnt < MIN_N_SECTOR
        ax.plot((p * np.cos(centers))[thin], (p * np.sin(centers))[thin], "o", mfc="none", mec="k", ms=8,
                label=f"Sektor < {MIN_N_SECTOR} Proben")
        if len(llat):
            ax.plot(llat, llon, ".", color="orange", ms=2, alpha=0.5, label=f"ABS/TCS aktiv (n={len(llat)})")
        ax.set_title(f"{e['reifen']}\n{e['logs']} Logs, {e['fahrzeit_h']} h, Aussen ~{e['aussentemp_median_c']} °C",
                     fontsize=10)
    axes[3].set_title("Überlagert (P%.1f-Hülle)" % PCTL, fontsize=10)
    for ax in axes:
        for rr in (0.25, 0.5, 0.75, 1.0):
            ax.add_patch(plt.Circle((0, 0), rr, fill=False, color="0.8", lw=0.6))
        ax.axhline(0, color="0.6", lw=0.5); ax.axvline(0, color="0.6", lw=0.5)
        ax.set_aspect("equal"); ax.set_xlim(-1.15, 1.15); ax.set_ylim(-1.15, 1.15)
        ax.set_xlabel("a_quer [g]"); ax.legend(fontsize=7, loc="lower left")
    axes[0].set_ylabel("a_längs [g] (+ Beschleunigen, − Bremsen)")
    fig.suptitle("Grip Circle je Reifensatz, CAN (RCM), 0,5-s-Mittel, ohne Schalten und < 20 km/h. "
                 "Hülle = wie hart gefahren wurde, Reifenlimit nur an ABS/TCS-Punkten belegt", fontsize=10)
    plt.tight_layout(rect=(0, 0, 1, 0.94))
    plt.savefig(OUT_PNG, dpi=120)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump([r[0] for r in res], f, ensure_ascii=False, indent=1)
    print(f"Plot: {OUT_PNG}\nDetails: {OUT_JSON}")


if __name__ == "__main__":
    main()
