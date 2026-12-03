"""Ergebnis-Cache je Log fuer die Modellskripte (02.10.2026).

Die Modellskripte rechneten bei jedem Lauf ALLE Logs neu (Volllast 17 min, Vmax 11 min, ...),
obwohl ein neues Log nur sein eigenes Ergebnis beisteuert. cached() rechnet ein Log nur neu, wenn
sich etwas geaendert hat, das sein Ergebnis beeinflusst:
  - das Log selbst (content_fingerprint + schema_version aus der Datalake-Tabelle `logs`),
  - der Code (Inhalt der uebergebenen deps-Dateien, z.B. das Skript selbst + datalake_channels.py),
  - die Abdeckung durch CAN-Logs (dlg-Samples dort verwirft datalake_channels.load_channel),
  - log-spezifische Eingaben (`extra`, z.B. die Masse aus data/log_mass_overrides.json).
Die Zusammenfassung ueber alle Logs bleibt in den Skripten und ist billig.

Ablage: data/cache/<name>/<log_id>.pkl (nicht im Repo). Komplett neu rechnen: Ordner loeschen.
"""
import functools
import hashlib
import os
import pickle
import re

from datalake_channels import can_covered_intervals

CACHE_DIR = "data/cache"


@functools.lru_cache(maxsize=None)
def _file_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _key(con, log_id, deps, extra):
    row = con.execute("SELECT content_fingerprint, schema_version FROM logs WHERE log_id = ?",
                      [log_id]).fetchone()
    coverage = [(round(a, 3), round(b, 3), c) for a, b, c in can_covered_intervals(con).get(log_id, [])]
    raw = repr((row, [(d, _file_hash(d)) for d in sorted(deps)], coverage, extra))
    return hashlib.sha256(raw.encode()).hexdigest()


@functools.lru_cache(maxsize=None)
def _dir_files(dirs):
    return tuple(sorted(os.path.join(root, f) for d in dirs for root, _, files in os.walk(d) for f in files))


# Kachelname -> (e_km, n_km): als_/dgm_33EEE-NNNN.* (Brandenburg, UTM33) und EEE_NNNN.* (npz UTM33,
# Bayern/Thueringen UTM32). Die Zone steht nicht immer im Namen; die Wertebereiche beider Zonen
# ueberschneiden sich bei uns nicht, und eine Verwechslung koennte nur zu viel neu rechnen lassen.
_TILE_NAME = re.compile(r"^(?:(?:als|dgm)_\d{2}(\d{3})-(\d{4})|(\d{3})_(\d{4}))\.")


def _tiles_touching(files, cells):
    """Dateien aus files, deren Kachel in cells liegt; Namen ohne Kachelschema immer (vorsichtig)."""
    out = []
    for path in files:
        m = _TILE_NAME.match(os.path.basename(path))
        if not m or (int(m[1] or m[3]), int(m[2] or m[4])) in cells:
            out.append(path)
    return out


def _log_tile_cells(con, log_id, margin_km=1):
    """km-Zellen (UTM32 und UTM33), die die GPS-Spur des Logs beruehrt, +- margin_km."""
    import numpy as np
    import pyproj
    from datalake_channels import load_channel
    lat, lon = load_channel(con, log_id, "Breite"), load_channel(con, log_id, "Länge")
    if lat.empty or lon.empty:
        return frozenset()
    la = lat["value"].to_numpy(float)
    lo = np.interp(lat["t"].to_numpy(float), lon["t"].to_numpy(float), lon["value"].to_numpy(float))
    ok = np.isfinite(la) & np.isfinite(lo) & (np.abs(la) > 1) & (np.abs(lo) > 1)
    cells = set()
    for epsg in ("EPSG:25832", "EPSG:25833"):
        e, n = pyproj.Transformer.from_crs("EPSG:4326", epsg, always_xy=True).transform(lo[ok], la[ok])
        for ek, nk in set(zip((e // 1000).astype(int), (n // 1000).astype(int))):
            cells.update((ek + de, nk + dn) for de in range(-margin_km, margin_km + 1)
                         for dn in range(-margin_km, margin_km + 1))
    return frozenset(cells)


def tile_inventory_for_log(con, log_id, dirs):
    """Hash der Hoehenkachel-Dateien in dirs, die die Fahrt beruehrt - fuer `extra`. Eine neue
    Kachel laesst so nur die Logs in ihrer Naehe neu rechnen statt aller (03.12.: zwei neue Zips
    machten alle ~293 Logs ungueltig, Volllastpruefung ~31 min, Timeout in der Pipeline)."""
    cells = cached(con, "log_tile_cells", log_id, lambda: _log_tile_cells(con, log_id), [__file__])
    return hashlib.sha256("\n".join(_tiles_touching(_dir_files(tuple(dirs)), cells)).encode()).hexdigest()


def cached(con, name, log_id, compute, deps, extra=None):
    """Ergebnis von compute() fuer log_id - aus dem Cache, solange der Schluessel passt."""
    key = _key(con, log_id, deps, extra)
    path = os.path.join(CACHE_DIR, name, log_id.replace("/", "_") + ".pkl")
    try:
        with open(path, "rb") as f:
            stored_key, value = pickle.load(f)
        if stored_key == key:
            return value
    except (OSError, EOFError, pickle.UnpicklingError):
        pass
    value = compute()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        pickle.dump((key, value), f)
    os.replace(tmp, path)  # atomar: ein Abbruch hinterlaesst keinen halben Eintrag
    return value


if __name__ == "__main__":
    import shutil
    import tempfile
    import duckdb
    tmp = tempfile.mkdtemp()
    CACHE_DIR = os.path.join(tmp, "cache")
    dep = os.path.join(tmp, "dep.py")
    open(dep, "w").write("a = 1\n")
    con = duckdb.connect()
    con.execute("CREATE TABLE logs (log_id VARCHAR, source_format VARCHAR, start_time_local TIMESTAMP, "
                "duration_s DOUBLE, content_fingerprint VARCHAR, schema_version VARCHAR)")
    con.execute("INSERT INTO logs VALUES ('x', 'can', '2026-10-02 12:00:00', 10, 'fp1', '10')")
    calls = []
    compute = lambda: calls.append(1) or len(calls)  # noqa: E731
    assert cached(con, "t", "x", compute, [dep]) == 1
    assert cached(con, "t", "x", compute, [dep]) == 1 and len(calls) == 1  # Treffer
    assert cached(con, "t", "x", compute, [dep], extra=1180.0) == 2         # andere Masse
    con.execute("UPDATE logs SET content_fingerprint = 'fp2'")
    assert cached(con, "t", "x", compute, [dep], extra=1180.0) == 3         # Log geaendert
    open(dep, "w").write("a = 2\n")
    _file_hash.cache_clear()
    assert cached(con, "t", "x", compute, [dep], extra=1180.0) == 4         # Code geaendert
    files = ["h/als_33376-5844.zip", "h/als_33380-5833.laz", "t/376_5845.npz", "b/664_5276.tif", "h/readme.txt"]
    assert _tiles_touching(files, {(376, 5844), (376, 5845)}) == [
        "h/als_33376-5844.zip", "t/376_5845.npz", "h/readme.txt"]                # nur Kacheln der Fahrt
    assert _tiles_touching(files, set()) == ["h/readme.txt"]                 # ohne GPS: nur Unbekanntes
    shutil.rmtree(tmp)
    print("per_log_cache: Selbsttest OK")
