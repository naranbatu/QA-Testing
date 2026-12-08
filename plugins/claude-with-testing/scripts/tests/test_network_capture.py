import os
import shutil
import stat
import subprocess
import tempfile
import time
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAPTURE = os.path.join(SCRIPTS, "network_capture.sh")


class NetworkCaptureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.adb_log = os.path.join(self.tmp, "adb.log")
        # fake adb: records calls, reports a previous proxy value
        self.stub("adb", 'echo "$@" >> "%s"\n'
                         'if [[ "$*" == *"settings get global http_proxy"* ]]; then echo "10.1.1.1:3128"; fi'
                  % self.adb_log)
        # fake mitmdump: writes the har path on SIGINT/SIGTERM, otherwise sleeps
        self.stub("mitmdump", 'har=""\nfor a in "$@"; do case "$a" in hardump=*) har="${a#hardump=}";; esac; done\n'
                              'trap \'echo "{\\"log\\":{\\"entries\\":[]}}" > "$har"; exit 0\' INT TERM\n'
                              'while true; do sleep 0.1; done')
        self.stub("ipconfig", 'echo 192.168.1.20')
        self.har = os.path.join(self.tmp, "out", "network.har")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as fh:
            fh.write("#!/bin/bash\n" + body + "\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def capture(self, *args):
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.tmp}
        return subprocess.run(["/bin/bash", CAPTURE, *args], capture_output=True, text=True,
                              env=env, timeout=20)

    def adb_calls(self):
        with open(self.adb_log) as fh:
            return fh.read()

    def test_android_start_stop_restores_previous_proxy(self):
        out = self.capture("start", "android", self.har, "8080", "R58N123")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("OK|", out.stdout)
        self.assertIn("settings put global http_proxy 192.168.1.20:8080", self.adb_calls())
        time.sleep(0.3)
        out = self.capture("stop", "android", self.har, "R58N123")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("settings put global http_proxy 10.1.1.1:3128", self.adb_calls())
        self.assertTrue(os.path.isfile(self.har))

    def test_emulator_uses_host_alias(self):
        self.capture("start", "android", self.har, "8080", "emulator-5554")
        self.assertIn("http_proxy 10.0.2.2:8080", self.adb_calls())
        self.capture("stop", "android", self.har, "emulator-5554")

    def test_stop_without_start_still_resets_proxy(self):
        out = self.capture("stop", "tv", self.har, "192.168.1.50:5555")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("settings put global http_proxy :0", self.adb_calls())

    def test_ios_start_reports_manual_proxy(self):
        out = self.capture("start", "ios", self.har, "8080")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("MANUAL|", out.stdout)
        self.capture("stop", "ios", self.har)

    def test_missing_mitmdump(self):
        os.remove(os.path.join(self.bin, "mitmdump"))
        out = self.capture("start", "android", self.har, "8080", "R58N123")
        self.assertEqual(out.returncode, 0)
        self.assertTrue(out.stdout.startswith("SKIP|"))


if __name__ == "__main__":
    unittest.main()
