"""
Pi-Grunddaten fuer den Pi-Screen in Dash 2 (Wischen nach links, Nutzerwunsch 15.12.2026):
CPU-Temperatur/-Takt/-Last, RAM, Drosselung, WLAN, Bluetooth, Laufzeit, freier Platz.

Alles offline: nur /proc, /sys und lokale Werkzeuge (vcgencmd, nmcli, bluetoothctl). Gesammelt wird in
einem Hintergrund-Thread (PiInfo.start), der GUI-Thread liest nur PiInfo.data - Unterprozesse duerfen das
Renncockpit nicht bremsen.

Selbsttest ohne Pi: python3 scripts/pi_info.py --selftest
"""
import os
import shutil
import subprocess
import threading
import time

CANLOGS = "/home/pi/canlogs"
THROTTLE_BITS = {0: "Unterspannung", 1: "Takt begrenzt", 2: "gedrosselt", 3: "Temp.-Grenze"}


def _read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def _run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_cpu_times(stat_text):
    """/proc/stat -> {"cpu": (busy, total), "cpu0": ...}"""
    out = {}
    for line in stat_text.splitlines():
        if not line.startswith("cpu"):
            continue
        name, *vals = line.split()
        vals = [int(v) for v in vals[:8]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)  # idle + iowait
        out[name] = (sum(vals) - idle, sum(vals))
    return out


def cpu_usage(prev, cur):
    """Last in % je CPU aus zwei /proc/stat-Staenden."""
    usage = {}
    for name, (busy, total) in cur.items():
        if name in prev and total > prev[name][1]:
            usage[name] = 100.0 * (busy - prev[name][0]) / (total - prev[name][1])
    return usage


def parse_meminfo(text):
    """/proc/meminfo -> {Feld: kB}"""
    out = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if rest.split():
            out[key] = int(rest.split()[0])
    return out


def parse_throttled(text):
    """'throttled=0x50005' -> (aktuell [Texte], seit Boot [Texte]); ohne Wert (None, None)."""
    try:
        val = int(text.strip().split("=")[1], 16)
    except (IndexError, ValueError):
        return None, None
    now = [t for bit, t in THROTTLE_BITS.items() if val & (1 << bit)]
    ever = [t for bit, t in THROTTLE_BITS.items() if val & (1 << (bit + 16))]
    return now, ever


def parse_wifi(list_text, show_text):
    """nmcli 'dev wifi list' (ACTIVE,SSID,SIGNAL,FREQ) + 'dev show wlan0' -> dict oder None (nicht verbunden)."""
    ip = ""
    for line in show_text.splitlines():
        if line.startswith("IP4.ADDRESS"):
            ip = line.split(":", 1)[1].split("/")[0]
            break
    for line in list_text.splitlines():
        # SSID darf ':' enthalten (nmcli maskiert als '\:'), darum von hinten zerlegen
        parts = line.replace("\\:", "\x00").split(":")
        if len(parts) >= 4 and parts[0] == "yes":
            return {"ssid": parts[1].replace("\x00", ":"), "signal": int(parts[2] or 0),
                    "freq": parts[3], "ip": ip}
    return None


def parse_bt_connected(text):
    """'Device AA:BB:.. Name' je Zeile -> [Name]"""
    names = []
    for line in text.splitlines():
        parts = line.split(" ", 2)
        if len(parts) >= 2 and parts[0] == "Device":
            names.append(parts[2] if len(parts) == 3 else parts[1])
    return names


class PiInfo:
    def __init__(self, interval=1.0, slow_every=3):
        self.interval = interval
        self.slow_every = slow_every  # Unterprozesse (WLAN/BT/Drosselung) nur jede n-te Runde
        self.data = {}
        self._prev_cpu = {}
        self._thread = None

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="pi_info", daemon=True)
            self._thread.start()

    def _loop(self):
        n = 0
        while True:
            try:
                self.data = self.collect(slow=n % self.slow_every == 0)
            except Exception as exc:  # nie den Thread verlieren
                print(f"pi_info: {exc!r}", flush=True)
            n += 1
            time.sleep(self.interval)

    def collect(self, slow=True):
        d = dict(self.data)  # langsame Werte der letzten Runde behalten
        temp = _read("/sys/class/thermal/thermal_zone0/temp").strip()
        d["temp_c"] = int(temp) / 1000 if temp else None
        cpufreq = "/sys/devices/system/cpu/cpu0/cpufreq/"
        cur, mx = _read(cpufreq + "scaling_cur_freq").strip(), _read(cpufreq + "cpuinfo_max_freq").strip()
        d["freq_mhz"] = int(cur) / 1000 if cur else None
        d["freq_max_mhz"] = int(mx) / 1000 if mx else None
        times = parse_cpu_times(_read("/proc/stat"))
        usage = cpu_usage(self._prev_cpu, times)
        self._prev_cpu = times
        d["cpu_pct"] = usage.get("cpu")
        d["core_pct"] = [usage[k] for k in sorted(usage, key=lambda k: int(k[3:] or -1)) if k != "cpu"]
        d["load"] = _read("/proc/loadavg").split()[:3]
        mem = parse_meminfo(_read("/proc/meminfo"))
        if mem.get("MemTotal"):
            d["ram_total_mb"] = mem["MemTotal"] / 1024
            d["ram_used_mb"] = (mem["MemTotal"] - mem.get("MemAvailable", 0)) / 1024
            d["swap_used_mb"] = (mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)) / 1024
        up = _read("/proc/uptime").split()
        d["uptime_s"] = float(up[0]) if up else None
        try:
            du = shutil.disk_usage(CANLOGS if os.path.isdir(CANLOGS) else "/")
            d["disk_free_gb"], d["disk_total_gb"] = du.free / 1e9, du.total / 1e9
        except OSError:
            pass
        if slow:
            d["throttled"] = parse_throttled(_run("vcgencmd", "get_throttled"))
            d["wifi"] = parse_wifi(_run("nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,FREQ", "dev", "wifi", "list",
                                        "--rescan", "no"),
                                   _run("nmcli", "-t", "-f", "IP4.ADDRESS", "dev", "show", "wlan0"))
            d["bt_powered"] = "Powered: yes" in _run("bluetoothctl", "show")
            d["bt_devices"] = parse_bt_connected(_run("bluetoothctl", "devices", "Connected"))
        d["at"] = time.time()
        return d


def _selftest():
    a = parse_cpu_times("cpu  100 0 100 800 0 0 0 0\ncpu0 50 0 50 400 0 0 0 0\n")
    b = parse_cpu_times("cpu  150 0 150 900 0 0 0 0\ncpu0 50 0 50 500 0 0 0 0\n")
    u = cpu_usage(a, b)
    assert round(u["cpu"]) == 50 and u["cpu0"] == 0, u
    assert cpu_usage({}, b) == {}
    m = parse_meminfo("MemTotal:  948000 kB\nMemAvailable: 474000 kB\n")
    assert m == {"MemTotal": 948000, "MemAvailable": 474000}
    assert parse_throttled("throttled=0x0") == ([], [])
    assert parse_throttled("throttled=0x50005") == (["Unterspannung", "gedrosselt"], ["Unterspannung", "gedrosselt"])
    assert parse_throttled("") == (None, None)
    w = parse_wifi("no:Nachbar:80:2412 MHz\nyes:my\\:net:68:5520 MHz\n", "IP4.ADDRESS[1]:192.168.0.64/24\n")
    assert w == {"ssid": "my:net", "signal": 68, "freq": "5520 MHz", "ip": "192.168.0.64"}, w
    assert parse_wifi("no:x:1:2\n", "") is None
    assert parse_bt_connected("Device 7C:F0:E5:BD:31:56 OnePlus Nord CE5\n") == ["OnePlus Nord CE5"]
    d = PiInfo().collect()  # laeuft auch ohne Pi (fehlende Werte -> None/leer)
    assert "cpu_pct" in d and "wifi" in d
    print("pi_info selftest ok")


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        _selftest()
    else:
        import pprint
        p = PiInfo()
        p.collect()
        time.sleep(1)
        pprint.pprint(p.collect())
