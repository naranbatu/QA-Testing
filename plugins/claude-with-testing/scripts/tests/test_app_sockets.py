import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import app_sockets  # noqa: E402

TCP6 = """  sl  local_address                         remote_address                        st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000000000000000000000000000:15B3 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000  2000        0 7134 1
   1: 0000000000000000FFFF00001002000A:C434 0000000000000000FFFF0000822D46CA:01BB 01 00000000:00000000 03:0000088B 00000000 10231        0 0 3
   2: 0000000000000000FFFF00001002000A:C435 0000000000000000FFFF0000AE47FA8E:01BB 01 00000000:00000000 03:0000088B 00000000 10099        0 0 3
"""
TCP4 = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0F02000A:A1B2 822D46CA:0050 01 00000000:00000000 00:00000000 00000000 10231        0 1 1
"""


class ParseTest(unittest.TestCase):
    def test_decode_ipv4_mapped_v6(self):
        self.assertEqual(app_sockets.decode_addr("0000000000000000FFFF0000822D46CA:01BB"),
                         ("202.70.45.130", 443))

    def test_decode_ipv4(self):
        self.assertEqual(app_sockets.decode_addr("822D46CA:0050"), ("202.70.45.130", 80))

    def test_remote_endpoints_for_uid(self):
        eps = app_sockets.remote_endpoints(TCP6 + TCP4, "10231")
        self.assertEqual(eps, {("202.70.45.130", 443), ("202.70.45.130", 80)})

    def test_summary_flags_cleartext_port(self):
        report = app_sockets.summarize({("202.70.45.130", 443): 3, ("202.70.45.130", 80): 1}, resolve=False)
        ports = {(e["ip"], e["port"]): e for e in report["endpoints"]}
        self.assertEqual(ports[("202.70.45.130", 80)]["note"], "cleartext?")
        self.assertEqual(report["findings"][0]["id"], "port-80-connection")


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        adb = os.path.join(self.tmp, "adb")
        with open(adb, "w") as fh:
            fh.write('#!/bin/bash\n'
                     'case "$*" in\n'
                     '  *dumpsys\\ package*) echo "    appId=10231" ;;\n'
                     '  *proc/net*) cat <<\'EOF\'\n' + TCP6 + 'EOF\n ;;\n'
                     'esac\n')
        os.chmod(adb, os.stat(adb).st_mode | stat.S_IEXEC)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_cli_samples_and_prints_json(self):
        env = {"PATH": self.tmp + ":/usr/bin:/bin", "HOME": self.tmp}
        out = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "app_sockets.py"),
                              "mn.demo.app", "--seconds", "1", "--no-resolve"],
                             capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        report = json.loads(out.stdout)
        self.assertEqual(report["uid"], "10231")
        self.assertEqual(report["endpoints"][0]["ip"], "202.70.45.130")


if __name__ == "__main__":
    unittest.main()
