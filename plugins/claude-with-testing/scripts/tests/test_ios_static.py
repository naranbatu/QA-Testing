import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(SCRIPTS, "ios_static.py")


def run(*args):
    out = subprocess.run([sys.executable, "-I", CHECK, *args], capture_output=True, text=True)
    return out.returncode, out.stdout, out.stderr


def make_app(root, name="Demo"):
    app = os.path.join(root, name + ".app")
    os.makedirs(app)
    with open(os.path.join(app, "Info.plist"), "wb") as fh:
        plistlib.dump({
            "CFBundleIdentifier": "mn.unitel.demo",
            "CFBundleShortVersionString": "1.2.3",
            "CFBundleExecutable": name,
            "NSAppTransportSecurity": {
                "NSAllowsArbitraryLoads": True,
                "NSExceptionDomains": {
                    "legacy.example.mn": {"NSExceptionAllowsInsecureHTTPLoads": True},
                    "secure.example.mn": {"NSIncludesSubdomains": True},
                },
            },
        }, fh, fmt=plistlib.FMT_BINARY)
    with open(os.path.join(app, "config.json"), "w") as fh:
        json.dump({"aws": "AKIAABCDEFGHIJKLMNOP", "support": "help@example.mn"}, fh)
    return app


def ids(report):
    return {f["id"]: f for f in report["findings"]}


class IosStaticTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.app = make_app(self.tmp)
        self.ent = os.path.join(self.tmp, "ent.plist")
        with open(self.ent, "wb") as fh:
            plistlib.dump({"get-task-allow": True}, fh)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def assert_core_findings(self, report):
        found = ids(report)
        self.assertEqual(report["bundle_id"], "mn.unitel.demo")
        self.assertEqual(report["version"], "1.2.3")
        self.assertEqual(found["get-task-allow"]["severity"], "critical")
        self.assertEqual(found["ats-arbitrary-loads"]["severity"], "high")
        insecure = [f for f in report["findings"] if f["id"] == "ats-insecure-exception"]
        self.assertEqual([f["evidence"] for f in insecure], ["legacy.example.mn"])
        secret = found["hardcoded-secret"]
        self.assertIn("config.json", secret["evidence"])
        self.assertNotIn("AKIAABCDEFGHIJKLMNOP", json.dumps(report))
        # PII (support email) is not a static secret finding
        self.assertNotIn("help@", json.dumps(report))

    def test_app_directory(self):
        code, out, err = run(self.app, "--entitlements", self.ent)
        self.assertEqual(code, 0, err)
        self.assert_core_findings(json.loads(out))

    def test_ipa_archive(self):
        ipa = os.path.join(self.tmp, "Demo.ipa")
        with zipfile.ZipFile(ipa, "w") as zf:
            for base, _, files in os.walk(self.app):
                for f in files:
                    full = os.path.join(base, f)
                    zf.write(full, os.path.join("Payload", os.path.relpath(full, self.tmp)))
        code, out, err = run(ipa, "--entitlements", self.ent)
        self.assertEqual(code, 0, err)
        self.assert_core_findings(json.loads(out))

    def test_missing_binary_skips_hardening(self):
        code, out, err = run(self.app, "--entitlements", self.ent)
        report = json.loads(out)
        self.assertIn("binary-hardening", [s["check"] for s in report["skipped"]])

    def test_zip_slip_is_rejected(self):
        ipa = os.path.join(self.tmp, "evil.ipa")
        with zipfile.ZipFile(ipa, "w") as zf:
            zf.writestr("../evil.txt", "x")
            zf.writestr("Payload/Demo.app/Info.plist", "x")
        code, _, err = run(ipa)
        self.assertEqual(code, 2)
        self.assertTrue(err)

    def test_nonexistent_input(self):
        code, _, _ = run(os.path.join(self.tmp, "nope.ipa"))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
