"""Selbsttest der Parser: .venv/bin/python scripts/test_ras5_kernel_update.py"""
import ras5_kernel_update as k

PKGS = """Package: linux-image-6.12.115+rpt-rpi-v8
Version: 1:6.12.115-1+rpt1
Filename: alt.deb
SHA256: aa

Package: linux-image-6.12.119+rpt-rpi-v8
Version: 1:6.12.119-1+rpt1
Depends: kmod, linux-base (>= 4.3~)
Filename: neu.deb
SHA256: bb

Package: linux-image-rpi-v8
Version: 1:6.12.119-1+rpt1
Depends: linux-image-6.12.119+rpt-rpi-v8 (= 1:6.12.119-1+rpt1)
Filename: meta.deb
SHA256: cc
"""
assert k.parse_packages(PKGS) == ("1:6.12.119-1+rpt1", "neu.deb", "bb", "linux-image-6.12.119+rpt-rpi-v8")

A, B = "a" * 40, "b" * 40
LOG = "linux (2) bookworm\n\n  * x{}\n\n -- S <s@x>  Fri\n\nlinux (1) bookworm\n\n  * Linux commit: " + B + "\n\n -- S\n"
assert k.parse_commit(LOG.format("\n  * Linux commit: " + A)) == A
try:
    k.parse_commit(LOG.format(""))  # darf nicht den Commit des aelteren Eintrags nehmen
    raise SystemExit("Fehler nicht erkannt")
except RuntimeError:
    pass
assert k.series("1:6.12.119-1+rpt1") == "6.12" and k.series("1:6.18.65-1+rpt1") == "6.18"
assert set(k.CRITICAL) <= set(k.config_values(k.CONFIG))
print("ok")
