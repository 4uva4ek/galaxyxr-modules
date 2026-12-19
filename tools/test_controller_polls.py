"""Regression tests for the Controller Suite worker loops. No device access."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from build_suites import controller_polls

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / 'modules/controller-suite'
BASH = 'C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else shutil.which('bash')
WORKERS = ('controller-whitening', 'controller-timestamp-precision', 'hal-cache-bypass')


class ControllerPolls(unittest.TestCase):
    def test_only_specialize_the_steady_state_loop(self):
        for component in WORKERS:
            source = (ROOT / 'modules' / component / 'module/auto.sh').read_bytes().replace(b'\r\n', b'\n')
            worker = controller_polls(component, source)
            self.assertTrue(worker.startswith(source.split(b'  ticks=0\n')[0]))
            self.assertEqual(worker.split(b'   if [ "$ticks" = 0 ]')[1],
                             source.split(b'   if [ "$ticks" = 0 ]')[1])
            self.assertEqual(worker.count(b'poll_owner ||'), 1)
            self.assertEqual(worker.count(b'poll_controller ||'), 1)
            self.assertEqual(worker.count(b'poll_gate ||'), int(component == 'hal-cache-bypass'))
            with self.assertRaises(ValueError):
                controller_polls(component, worker)
            subprocess.run([BASH, '-n'], input=worker, check=True)

    def test_identity_and_restart(self):
        helper = (SUITE / 'module/controller-poll.sh').read_text()
        supervisor = (ROOT / 'tools/suite-auto.sh').read_text()
        checks = supervisor[supervisor.index('restart_started()'):supervisor.index('settings()')]
        self.assertLess(supervisor.index('sha256sum -c'), supervisor.index('nohup sh "$MODDIR/auto.sh" _guard'))
        script = (helper + checks).replace('/proc/', 'proc/').replace('/dev/ksu-restart-stage', 'stage')
        script += r"""
set -u
OWNER=11 OWNER_START=432 BIN=/bin/owner SERVICE=controller SERVICE_PATH=/vendor/bin/hw/controller
EXPECTED_TARGET=22:987 TP=22 TS=987 START_GENERATION=gen1 BOOT_GEN=gen1 START_GEN=gen1
readlink() { echo "$exe"; }
pidof() { [ "$1" = controller ] && [ -n "$pids" ] && echo "$pids"; }
getprop() { echo "$boot"; }
timeout() {
 [ "$1" = 2 ] && [ "$ok" = yes ] || return 124
 printf 'extra\nlate_load: %s\nruntime_mode: %s\n' "$late" "$mode"
 if [ -n "$change" ]; then echo changed > "stage/$change"; fi
}
statfile() { printf '%s (a) * tricky cmd) %s 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 %s 99\n' "$1" "$2" "$3" > "proc/$1/stat"; }
reset_fixture() {
 rm -f stage/busy stage/error stage/ready stage/generation
 exe=$BIN pids=22 boot=1 ok=yes late=true mode=late-load change=
 echo ready > stage/ready
 echo gen1 > stage/generation
 statfile 11 S 432
 statfile 22 R 987
 printf '%s\000extra\000' "$SERVICE_PATH" >proc/22/cmdline
}
all_checks() {
 poll_owner && poll_controller && poll_gate && ! restart_started &&
 [ "$TP:$TS" = "$EXPECTED_TARGET" ]
}
"""
        bad = [
            'statfile 11 Z 432', 'statfile 22 Z 987', 'statfile 11 S 433', 'statfile 22 S 988',
            'echo wrong >proc/11/stat', 'echo "22 (x) S 2" >proc/22/stat', 'statfile 22 S abc',
            'cp proc/11/stat proc/22/stat', 'exe=wrong', 'pids=', 'pids="11 22"', 'pids=11',
            'printf %s "$SERVICE_PATH" >proc/22/cmdline', r"printf 'other\000' >proc/22/cmdline",
            'boot=0', 'touch stage/busy', 'touch stage/error', 'echo gen2 >stage/generation',
            'echo wrong >stage/ready', 'echo extra >>stage/ready', 'printf x >>stage/generation',
            'rm stage/ready', 'late=false', 'late=trueX', 'mode=other', 'ok=no',
            'change=generation', 'change=ready', 'change=busy', 'change=error',
        ]
        if os.name != 'nt':
            bad.append('ln -s missing stage/error')
        script += 'reset_fixture\nall_checks || exit 1\ncase $- in *f*) exit 2;; esac\n'
        script += '(set -f; all_checks && case $- in *f*) exit 0;; esac; exit 1) || exit 3\n'
        for i, cmd in enumerate(bad, 1):
            script += f'(reset_fixture; {cmd}; if all_checks; then exit 1; fi) || exit {10+i}\n'
        for cmd in ['boot=0', 'touch stage/busy', 'echo changed >stage/generation',
                    'BOOT_GEN=old', 'rm stage/ready', 'touch stage/error']:
            script += f'(reset_fixture; {cmd}; restart_started) || exit 60\n'
        script += 'reset_fixture\nSTART_GEN=\nif restart_started; then exit 61; fi\n'
        script += 'touch stage/busy\nrestart_started || exit 62\n'
        with tempfile.TemporaryDirectory() as tmp:
            for d in ('proc/11', 'proc/22', 'stage'):
                (Path(tmp) / d).mkdir(parents=True)
            subprocess.run([BASH, '-s'], cwd=tmp, input=script.encode(), check=True)


if __name__ == '__main__':
    unittest.main()
