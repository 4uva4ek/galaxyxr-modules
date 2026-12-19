"""Exercise the AZJ2 gates without Android services, mounts or device access."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash") if os.name != "nt" else "C:/Program Files/Git/bin/bash.exe"


def script(name):
    return (ROOT / "modules" / name).read_text(encoding="utf8")


def shell(code):
    with tempfile.TemporaryDirectory() as work:
        return subprocess.run([BASH, "-c", code], cwd=work, text=True, capture_output=True)


class Azj2(unittest.TestCase):
    def test_apk_allowlist(self):
        source = script("haptic-main/module/action.sh")
        check = source[source.index('case "$(getprop ro.build.display.id)'):].split("esac", 1)[0] + "esac"
        azj = "1915453c179e3dd6a7f131b92c38f3a38f22a73299fc5186dacd52236bddc425"
        original = "8130b5542c36235eb1e951b9245684299d6a7ddd1a8c95f231e8241e477673cb"
        build = "UML2.260301.001.I610UES3AZJ2"
        for fw, digest, ok in [(build, azj, True), ("other", azj, False),
                               ("other", original, True), (build, "0"*64, False)]:
            result = shell(f'getprop() {{ echo {fw}; }}; sha256sum() {{ echo {digest}; }}; '
                           'fail() { exit 1; }; ' + check)
            self.assertEqual(result.returncode, int(not ok), result.stderr)

    def test_lock_retry(self):
        source = script("controller-whitening/module/auto.sh")
        query = source[source.index("query() {"):].split("\n}", 1)[0] + "\n}"
        busy = "ERROR: Transaction/owner lock busy"
        for error, failures, attempts in [(busy, 2, 3), (busy, 4, 3), ("calibration failure", 1, 1)]:
            result = shell(query + f"""
sleep() {{ :; }}
timeout() {{
 echo x >> calls
 if [ "$(wc -l < calls)" -le {failures} ]; then echo '{error}' >&2; return 7; fi
 echo WHITENING_ACTIVE
}}
query 42 preflight
rc=$?
wc -l < calls
exit "$rc"
""")
            self.assertEqual(result.returncode, 0 if failures < attempts else 7, result.stderr)
            self.assertEqual(int(result.stdout.splitlines()[-1]), attempts)


if __name__ == "__main__":
    unittest.main()
