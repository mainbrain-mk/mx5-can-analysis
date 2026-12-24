"""Test: session_logger-Statemachine gegen echte KeyState-Frames aus dem Testlog."""
import glob
import os
import sys
from unittest.mock import MagicMock

sys.path.insert(0, "scripts")
from can_log_parser import load_db, parse_candump
from session_logger import SessionLogger


def test_start_stop_matches_known_session():
    db = load_db()
    keystate_msg = db.get_message_by_frame_id(0x50)

    popen_calls = []

    def fake_popen(cmd, *a, **kw):
        popen_calls.append(cmd[0])
        return MagicMock(pid=1234)

    run_calls = []
    session = SessionLogger(keystate_msg, popen=fake_popen, run=lambda *a, **kw: run_calls.append("gzip"))

    df = parse_candump("data/can/candump-2026-09-11_180456.log")
    df = df[df.can_id == 0x50].copy()
    df["t"] = df.t - df.t.min()

    events = []
    for _, row in df.iterrows():
        was_active = session.logging_active
        session.on_frame(row.can_id, row.data)
        if session.logging_active and not was_active:
            events.append(("start", round(row.t, 2)))
        elif was_active and not session.logging_active:
            events.append(("stop", round(row.t, 2)))

    print("Events:", events)
    assert events == [
        ("start", 0.0),
        ("stop", 16.34),
        ("start", 18.7),
        ("stop", 62.53),
    ], f"unerwartete Events: {events}"
    n_candump = sum(1 for c in popen_calls if c == "candump")
    n_tpms = len(popen_calls) - n_candump
    assert n_candump == 2, f"erwartet 2 candump-Starts, bekommen {n_candump}"
    assert n_tpms == 2, f"erwartet 2 TPMS-Poller-Starts (einer pro Fahrt), bekommen {n_tpms}"
    print("OK")


def test_probe_runs_once_and_only_with_flag():
    """Die Einmal-Erhebung darf ohne Flag-Datei gar nicht starten und mit Flag genau
    einmal - sie laeuft unbeaufsichtigt waehrend einer Fahrt, ein Dauerfeuer bei jeder
    Fahrt waere unnoetige Buslast."""
    import tempfile
    import session_logger as sl

    with tempfile.TemporaryDirectory() as tmp:
        started = []

        def fake_popen(cmd, **kwargs):
            started.append(os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0])
            class P:
                pid = 1
                def terminate(self): pass
                def wait(self, timeout=None): pass
            return P()

        orig_flag = sl.PROBE_FLAG_PATH
        try:
            sl.PROBE_FLAG_PATH = os.path.join(tmp, "RUN_PROBE")
            session = sl.SessionLogger(keystate_msg=None, log_dir=tmp,
                                       popen=fake_popen, run=lambda *a, **k: None)

            # ohne Flag: nichts
            session.maybe_start_probe()
            assert started == [], f"ohne Flag gestartet: {started}"

            # mit Flag: genau einmal, Flagge danach umbenannt
            open(sl.PROBE_FLAG_PATH, "w").close()
            session.maybe_start_probe()
            assert started == ["uds_did_sweep.py"], started
            assert not os.path.exists(sl.PROBE_FLAG_PATH), "Flagge nicht entfernt"
            assert any(f.startswith("RUN_PROBE.gestartet-") for f in os.listdir(tmp))

            # zweiter Aufruf (naechste Fahrt): nicht erneut
            session.maybe_start_probe()
            assert started == ["uds_did_sweep.py"], f"erneut gestartet: {started}"

            # Flagge mit "--discover": Discovery statt Probe
            args = []
            session._popen = lambda cmd, **k: (args.append(cmd), fake_popen(cmd))[1]
            with open(sl.PROBE_FLAG_PATH, "w") as fh:
                fh.write("--discover\n")
            session.maybe_start_probe()
            assert "--discover" in args[0] and "--probe" not in args[0], args
            assert any(a.endswith(".csv") and "discover-" in a for a in args[0]), args
        finally:
            sl.PROBE_FLAG_PATH = orig_flag
    print("Probe-Test OK")


def test_probe_failure_does_not_break_logging():
    """Ein Fehler in der Erhebung darf das Loggen nicht verhindern."""
    import tempfile
    import session_logger as sl

    with tempfile.TemporaryDirectory() as tmp:
        def exploding_popen(cmd, **kwargs):
            raise OSError("kaputt")
        orig_flag = sl.PROBE_FLAG_PATH
        try:
            sl.PROBE_FLAG_PATH = os.path.join(tmp, "RUN_PROBE")
            open(sl.PROBE_FLAG_PATH, "w").close()
            session = sl.SessionLogger(keystate_msg=None, log_dir=tmp,
                                       popen=exploding_popen, run=lambda *a, **k: None)
            session.maybe_start_probe()   # darf NICHT werfen
        finally:
            sl.PROBE_FLAG_PATH = orig_flag
    print("Probe-Fehlertoleranz OK")


def test_clock_restore_cases():
    """Die vier Faelle, die im Auto auftreten koennen. Die Uhr darf NUR gestellt werden,
    wenn sie nachweislich falsch geht - ein unnoetiger Zeitsprung waere schlimmer als eine
    leicht nachlaufende Uhr."""
    import tempfile
    from datetime import datetime, timedelta
    import session_logger as sl

    calls = []

    def run_stub(cmd, **kwargs):
        calls.append(cmd)
        class R: stdout = "no"
        if cmd[0] == "timedatectl":
            R.stdout = run_stub.ntp
        return R

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "last_known_time")
        rtc = os.path.join(tmp, "keine_rtc")
        now = datetime(2026, 9, 16, 8, 0, 0)

        # 1) NTP synchron -> nichts anfassen
        run_stub.ntp = "yes"; calls.clear()
        state, _ = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "ntp", state
        assert not any(c[0] == "date" for c in calls), calls

        # 2) kein NTP, keine gespeicherte Zeit -> nichts stellen, aber als unsicher melden
        run_stub.ntp = "no"; calls.clear()
        state, _ = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "kein_anker", state
        assert not any(c[0] == "date" for c in calls), calls

        # 3) kein NTP, gespeicherte Zeit AELTER -> Uhr laeuft plausibel weiter, nicht stellen
        with open(path, "w") as fh:
            fh.write((now - timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S"))
        calls.clear()
        state, _ = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "plausibel", state
        assert not any(c[0] == "date" for c in calls), calls

        # 4) kein NTP, gespeicherte Zeit NEUER -> Uhr ist nachweislich falsch, stellen
        with open(path, "w") as fh:
            fh.write((now + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))
        calls.clear()
        state, _ = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "korrigiert", state
        date_calls = [c for c in calls if c[0] == "date"]
        assert len(date_calls) == 1 and date_calls[0][2] == "2026-09-19 08:00:00", date_calls

        # 5) RTC glaubwuerdig und gleich der Systemzeit -> "rtc", nichts stellen
        now = datetime(2026, 10, 1, 8, 0, 0)
        with open(path, "w") as fh:
            fh.write((now - timedelta(hours=9)).strftime("%Y-%m-%d %H:%M:%S"))
        rtc = os.path.join(tmp, "since_epoch")
        with open(rtc, "w") as fh:
            fh.write(str(int(now.timestamp())))
        calls.clear()
        state, _ = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "rtc", state
        assert not any(c[0] == "date" for c in calls), calls

        # 6) RTC glaubwuerdig, Systemzeit falsch -> auf RTC stellen
        calls.clear()
        state, _ = sl.restore_clock(path, run_stub, now - timedelta(days=2), rtc)
        assert state == "rtc", state
        date_calls = [c for c in calls if c[0] == "date"]
        assert len(date_calls) == 1 and date_calls[0][2] == "2026-10-01 08:00:00", date_calls

        # 7) Zelle leer: RTC auf 2000-01-01 -> Anker-Logik wie ohne RTC, mit Hinweis
        with open(rtc, "w") as fh:
            fh.write("946685210")
        calls.clear()
        state, note = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "plausibel" and "RTC unglaubwuerdig" in note, (state, note)

        # 8) RTC aelter als der Anker (Zelle war leer, danach falsch gestellt) -> nicht trauen
        with open(rtc, "w") as fh:
            fh.write(str(int((now - timedelta(days=1)).timestamp())))
        state, _ = sl.restore_clock(path, run_stub, now, rtc)
        assert state == "plausibel", state
    print("Uhr-Test OK")


def test_save_clock_roundtrip():
    import tempfile
    import session_logger as sl
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "last_known_time")
        sl.save_clock(path)
        assert os.path.exists(path)
        assert not os.path.exists(path + ".tmp"), "Temporaerdatei nicht aufgeraeumt"
        from datetime import datetime
        datetime.strptime(open(path).read().strip(), "%Y-%m-%d %H:%M:%S")   # parsebar?
    print("save_clock OK")


def _no_candump(cmd, *a, **kw):
    """run-Stub: pgrep findet kein candump, alles andere laeuft echt (gzip)."""
    import subprocess
    if cmd[0] == "pgrep":
        return subprocess.CompletedProcess(cmd, 1)
    return subprocess.run(cmd, *a, **kw)


def test_pack_logs_success():
    """Erfolgsfall: Rohdatei wird durch eine verifizierte .gz ersetzt, andere *.log bleiben."""
    import subprocess
    import tempfile
    import session_logger as sl
    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, "candump-test.log")
        with open(log_path, "w") as f:
            f.write("(1234.5) can0 123#0011223344556677\n" * 100)
        other = os.path.join(tmp, "boot_timing.log")   # bis 10.10. mitgepackt
        open(other, "w").close()
        open(log_path + ".gz.tmp", "w").write("Rest eines abgebrochenen Laufs")

        sl.pack_logs(tmp, run=_no_candump)

        assert not os.path.exists(log_path), "Rohdatei sollte nach Erfolg weg sein"
        gz_path = log_path + ".gz"
        assert os.path.exists(gz_path), ".gz sollte existieren"
        assert not os.path.exists(gz_path + ".tmp"), "Temporaerdatei nicht aufgeraeumt"
        subprocess.run(["gzip", "-t", gz_path], check=True)  # wirft, wenn kaputt
        assert os.path.exists(other) and not os.path.exists(other + ".gz"), "fremdes .log gepackt"
    print("pack_logs Erfolgsfall OK")


def test_pack_logs_keeps_raw_on_failure():
    """Bricht die Kompression ab (hier simuliert), muss die Rohdatei erhalten
    bleiben statt verloren zu gehen - genau die Luecke, die am 2026-09-16
    candump-...-090826.log unkomprimierbar zurueckliess (Stromausfall
    mitten im alten `gzip -f`, das die Rohdatei schon beim Start loeschte)."""
    import subprocess
    import tempfile
    import session_logger as sl
    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, "candump-test.log")
        with open(log_path, "w") as f:
            f.write("(1234.5) can0 123#0011223344556677\n")

        def failing_run(cmd, *a, **kw):
            if cmd[0] == "pgrep":
                return subprocess.CompletedProcess(cmd, 1)
            raise subprocess.CalledProcessError(1, cmd)

        sl.pack_logs(tmp, run=failing_run)

        assert os.path.exists(log_path), "Rohdatei muss bei fehlgeschlagener Kompression erhalten bleiben"
        assert not os.path.exists(log_path + ".gz"), "keine .gz bei fehlgeschlagener Kompression"
        assert not os.path.exists(log_path + ".gz.tmp"), "keine Tmp-Leiche zurücklassen"
    print("pack_logs Fehlerfall OK")


def test_pack_logs_never_while_logging():
    """Laeuft candump (Fahrt), wird nichts angefasst - Packen nur zu Hause/geparkt (10.10.)."""
    import subprocess
    import tempfile
    import session_logger as sl
    with tempfile.TemporaryDirectory() as tmp:
        log_path = os.path.join(tmp, "candump-alt.log")
        open(log_path, "w").write("(1234.5) can0 123#00\n")
        calls = []

        def candump_runs(cmd, *a, **kw):
            calls.append(cmd[0])
            return subprocess.CompletedProcess(cmd, 0 if cmd[0] == "pgrep" else 1)

        sl.pack_logs(tmp, run=candump_runs)
        assert calls == ["pgrep"], calls
        assert os.path.exists(log_path) and not os.path.exists(log_path + ".gz")
    print("pack_logs waehrend Fahrt OK")


def test_start_logging_stops_packing():
    """Fahrtbeginn bricht ein laufendes Packen ab, und zwar erst NACH dem candump-Start."""
    import tempfile
    import session_logger as sl
    with tempfile.TemporaryDirectory() as tmp:
        order = []
        session = SessionLogger(MagicMock(), log_dir=tmp,
                                popen=lambda cmd, *a, **k: order.append(cmd[0]) or MagicMock(pid=1),
                                run=lambda cmd, *a, **k: order.append(" ".join(cmd)) or MagicMock(stdout="no"))
        session.start_logging()
        stop = f"systemctl stop --no-block {sl.PACK_UNIT}"
        assert stop in order and order.index("candump") < order.index(stop), order
    print("Packen-Abbruch bei Fahrtbeginn OK")


def test_clock_jump_recorded():
    """RTC -> NTP-Sprung waehrend einer Fahrt: genau eine clockjump-Datei mit exaktem Sprung,
    Zeit davor/danach und dem laufenden Log; Slew-Drift (< 0,1 s) loest nichts aus."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        session = SessionLogger(MagicMock(), log_dir=tmp)
        session.candump_proc = MagicMock()
        open(os.path.join(tmp, "candump-2026-09-28_140000.log"), "w").close()
        session.check_clock_jump(1790600000.000000, 100.000000)
        session.check_clock_jump(1790600000.001000, 100.001050)  # 50 us Slew -> nichts
        session.check_clock_jump(1790599998.765432, 100.002000)  # NTP stellt zurueck: Offset 1790599899,999950 -> ...898,763432
        session.check_clock_jump(1790599998.766432, 100.003000)
        files = glob.glob(os.path.join(tmp, "clockjump-*.txt"))
        assert len(files) == 1, files
        rec = dict(l.split("=", 1) for l in open(files[0]).read().split())
        assert rec["jump_us"] == "-1236518", rec
        assert rec["wall_before"] == "1790600000.001000" and rec["wall_after"] == "1790599998.765432", rec
        assert rec["log"] == "candump-2026-09-28_140000.log", rec
    print("Uhrsprung-Protokoll OK")


def test_marker_picks_up_late_ntp():
    """28.09.: Dienststart ohne NTP ("korrigiert"), NTP kommt vor der Fahrt -> Marker muss "ntp" sagen."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        ntp = MagicMock(stdout="no")
        session = SessionLogger(MagicMock(), log_dir=tmp, popen=lambda *a, **k: MagicMock(pid=1),
                                run=lambda *a, **k: ntp)
        session.clock_state, session.clock_note = "korrigiert", "vorgestellt"
        session.start_logging()
        assert open(glob.glob(os.path.join(tmp, "clockstate-*.txt"))[0]).readline().strip() == "korrigiert"
        for f in glob.glob(os.path.join(tmp, "clockstate-*.txt")):
            os.remove(f)
        session.candump_proc = None
        ntp.stdout = "yes"
        session.start_logging()
        assert open(glob.glob(os.path.join(tmp, "clockstate-*.txt"))[0]).readline().strip() == "ntp"
    print("Spaetes NTP im Marker OK")


def test_poweroff_after_ignition_off():
    """Zuendung aus -> nach SHUTDOWN_GRACE_S poweroff; ein OFF-Frame zwischen ON-Frames und stiller Bus."""
    import tempfile
    db = load_db()
    keystate_msg = db.get_message_by_frame_id(0x50)
    df = parse_candump("data/can/candump-2026-09-11_180456.log")
    df = df[df.can_id == 0x50].copy()
    df["t"] = df.t - df.t.min()
    with tempfile.TemporaryDirectory() as tmp:
        poweroffs = []
        run = lambda cmd, *a, **k: (poweroffs.append(cmd) if "poweroff" in cmd else None) or MagicMock(stdout="no")
        session = SessionLogger(keystate_msg, log_dir=tmp, popen=lambda *a, **k: MagicMock(pid=1), run=run)
        for _, row in df.iterrows():
            session.on_frame(row.can_id, row.data, mono=row.t)
            session.tick(row.t)
            if poweroffs:
                break
        # erstes Aus bei 16,34 s (2,4 s spaeter wieder an, Bedienfehler) -> poweroff nach 0,5 s
        assert poweroffs and abs(row.t - 16.84) < 0.2, (poweroffs, row.t)
        assert open(os.path.join(tmp, "shutdown.log")).read().endswith("poweroff\n")

        # Bus wird mitten in der Fahrt still: nach KEYSTATE_SILENCE_S Fahrtende, danach poweroff
        poweroffs.clear()
        on = df.data.iloc[0]
        session.on_frame(0x50, on, mono=100.0)
        assert session.logging_active
        session.tick(101.0)
        assert session.logging_active
        session.tick(102.5)
        assert not session.logging_active and not poweroffs
        session.tick(103.1)
        assert poweroffs == [["systemctl", "poweroff"]], poweroffs

        # einzelner OFF-Frame mitten in der Fahrt: kein poweroff, solange ON-Frames weiterkommen
        poweroffs.clear()
        off = df.data[[keystate_msg.decode(d, allow_truncated=True).get("KeyState") == "OFF"
                       for d in df.data]].iloc[0]
        session.on_frame(0x50, on, mono=200.0)
        session.on_frame(0x50, off, mono=200.1)
        session.on_frame(0x50, on, mono=200.2)
        session.tick(201.0)
        assert not poweroffs and session.logging_active, poweroffs
    print("Herunterfahren bei Zuendung aus OK")


if __name__ == "__main__":
    test_marker_picks_up_late_ntp()
    test_clock_jump_recorded()
    test_start_stop_matches_known_session()
    test_clock_restore_cases()
    test_save_clock_roundtrip()
    test_probe_runs_once_and_only_with_flag()
    test_probe_failure_does_not_break_logging()
    test_pack_logs_success()
    test_pack_logs_keeps_raw_on_failure()
    test_pack_logs_never_while_logging()
    test_start_logging_stops_packing()
    test_poweroff_after_ignition_off()
