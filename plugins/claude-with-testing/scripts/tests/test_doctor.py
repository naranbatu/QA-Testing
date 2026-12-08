import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCTOR = os.path.join(SCRIPTS, "doctor.sh")


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.bin)
        os.makedirs(self.home)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def stub(self, name, output):
        path = os.path.join(self.bin, name)
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\necho '%s'\n" % output)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def run_doctor(self):
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.home}
        out = subprocess.run(["/bin/bash", DOCTOR], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = out.stdout.strip().splitlines()
        return lines, {l.split("|")[1]: l.split("|")[0] for l in lines if "|" in l}

    def node_status(self, version):
        self.stub("node", version)
        return self.run_doctor()[1]["node"]

    def test_node_floor(self):
        self.assertEqual(self.node_status("v24.20.0"), "OLD")
        self.assertEqual(self.node_status("v24.22.1"), "OK")
        self.assertEqual(self.node_status("v22.23.4"), "OK")
        self.assertEqual(self.node_status("v22.23.3"), "OLD")
        self.assertEqual(self.node_status("v26.12.1"), "OK")
        self.assertEqual(self.node_status("v26.12.0"), "OLD")
        self.assertEqual(self.node_status("v28.0.0"), "OK")
        self.assertEqual(self.node_status("v20.1.0"), "OLD")

    def test_missing_maestro(self):
        _, status = self.run_doctor()
        self.assertEqual(status["maestro"], "MISSING")

    def test_present_maestro(self):
        self.stub("maestro", "2.0.1")
        _, status = self.run_doctor()
        self.assertEqual(status["maestro"], "OK")

    def test_maestro_in_home_dir_is_found(self):
        os.makedirs(os.path.join(self.home, ".maestro", "bin"))
        path = os.path.join(self.home, ".maestro", "bin", "maestro")
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\necho 2.13.0\n")
        os.chmod(path, 0o755)
        lines, status = self.run_doctor()
        self.assertEqual(status["maestro"], "OK")
        self.assertIn("PATH", [l for l in lines if l.startswith("OK|maestro")][0])

    def test_rea_jadx_jar(self):
        _, status = self.run_doctor()
        self.assertEqual(status["rea-jadx"], "WARN")
        jar = os.path.join(self.tmp, "jadx-headless-mcp-0.8.0-all.jar")
        open(jar, "w").close()
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.home, "REA_JADX_MCP_JAR": jar}
        out = subprocess.run(["/bin/bash", DOCTOR], capture_output=True, text=True, env=env)
        self.assertIn("OK|rea-jadx", out.stdout)

    def test_duplicate_rea_warning(self):
        with open(os.path.join(self.home, ".claude.json"), "w") as fh:
            json.dump({"mcpServers": {"rea": {"command": "rea"}}}, fh)
        _, status = self.run_doctor()
        self.assertEqual(status["rea-duplicate"], "WARN")

    def test_summary_is_last_line(self):
        lines, _ = self.run_doctor()
        self.assertTrue(lines[-1].startswith("SUMMARY|ok="))


if __name__ == "__main__":
    unittest.main()
