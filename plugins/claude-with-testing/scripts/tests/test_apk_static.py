import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(SCRIPTS, "apk_static.py")
NS = "http://schemas.android.com/apk/res/android:"

MANIFEST = """N: android=http://schemas.android.com/apk/res/android (line=2)
  E: manifest (line=2)
    A: {ns}versionName(0x0101021c)="1.0.0" (Raw: "1.0.0")
    A: package="mn.demo.app" (Raw: "mn.demo.app")
      E: uses-sdk (line=7)
        A: {ns}minSdkVersion(0x0101020c)=21
        A: {ns}targetSdkVersion(0x01010270)=35
      E: application (line=40)
        A: {ns}name(0x01010003)="mn.demo.app.App" (Raw: "mn.demo.app.App")
        A: {ns}debuggable(0x0101000f)=true
        A: {ns}usesCleartextTraffic(0x010104ec)=true
        A: {ns}networkSecurityConfig(0x01010527)=@0x7f140002
          E: activity (line=52)
            A: {ns}name(0x01010003)="mn.demo.app.MainActivity" (Raw: "mn.demo.app.MainActivity")
            A: {ns}exported(0x01010010)=true
              E: intent-filter (line=55)
                  E: action (line=56)
                    A: {ns}name(0x01010003)="android.intent.action.MAIN" (Raw: "android.intent.action.MAIN")
                  E: category (line=57)
                    A: {ns}name(0x01010003)="android.intent.category.LAUNCHER" (Raw: "android.intent.category.LAUNCHER")
          E: activity (line=60)
            A: {ns}name(0x01010003)="mn.demo.app.debug.FixtureActivity" (Raw: "mn.demo.app.debug.FixtureActivity")
            A: {ns}exported(0x01010010)=true
          E: service (line=70)
            A: {ns}name(0x01010003)="mn.demo.app.player.PlaybackService" (Raw: "mn.demo.app.player.PlaybackService")
            A: {ns}exported(0x01010010)=true
              E: intent-filter (line=72)
                  E: action (line=73)
                    A: {ns}name(0x01010003)="androidx.media3.session.MediaSessionService" (Raw: "androidx.media3.session.MediaSessionService")
          E: service (line=80)
            A: {ns}name(0x01010003)="mn.demo.app.SafeService" (Raw: "mn.demo.app.SafeService")
            A: {ns}permission(0x01010006)="android.permission.BIND_JOB_SERVICE" (Raw: "android.permission.BIND_JOB_SERVICE")
            A: {ns}exported(0x01010010)=true
          E: receiver (line=90)
            A: {ns}name(0x01010003)="androidx.profileinstaller.ProfileInstallReceiver" (Raw: "androidx.profileinstaller.ProfileInstallReceiver")
            A: {ns}exported(0x01010010)=true
          E: provider (line=95)
            A: {ns}name(0x01010003)="mn.demo.app.DataProvider" (Raw: "mn.demo.app.DataProvider")
            A: {ns}exported(0x01010010)=true
""".format(ns=NS)

RESOURCES = """Package name=mn.demo.app id=7f
  type xml id=14 entryCount=3
    resource 0x7f140001 xml/data_extraction_rules
      () (file) res/4j.xml type=XML
    resource 0x7f140002 xml/network_security_config
      () (file) res/8G.xml type=XML
"""

NSC = """E: network-security-config (line=2)
    E: base-config (line=3)
      A: cleartextTrafficPermitted=true
        E: trust-anchors (line=4)
            E: certificates (line=5)
              A: src="system" (Raw: "system")
            E: certificates (line=6)
              A: src="user" (Raw: "user")
    E: domain-config (line=8)
      A: cleartextTrafficPermitted=true
        E: domain (line=9)
          A: includeSubdomains=true
          T: 'legacy.example.mn'
"""

AAPT2_STUB = r"""#!/bin/bash
dir="$(dirname "$0")"
case "$*" in
  *"--file AndroidManifest.xml"*) cat "$dir/manifest.txt" ;;
  *"dump resources"*) cat "$dir/resources.txt" ;;
  *"--file res/8G.xml"*) cat "$dir/nsc.txt" ;;
  *) echo "error: failed to find file." >&2; exit 1 ;;
esac
"""


class ApkStaticTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        for name, body in (("manifest.txt", MANIFEST), ("resources.txt", RESOURCES), ("nsc.txt", NSC)):
            with open(os.path.join(self.bin, name), "w") as fh:
                fh.write(body)
        self.make_exec("aapt2", AAPT2_STUB)
        self.make_exec("apksigner", '#!/bin/bash\necho "Signer #1 certificate DN: C=US, O=Android, CN=Android Debug"\n')
        self.apk = os.path.join(self.tmp, "demo.apk")
        with zipfile.ZipFile(self.apk, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"\x03\x00binary")
            zf.writestr("classes.dex", b"dex\n035\x00junk\x00http://api.legacy.example.mn/v1\x00"
                                       b"http://schemas.android.com/apk/res/android\x00AKIAABCDEFGHIJKLMNOP\x00"
                                       b"see http://www.css for details\x00http://dashif.org/guidelines\x00")
            zf.writestr("assets/index.android.bundle", b"\xc6\x1f\xbc\x03hermes")
            zf.writestr("res/raw/config.json", '{"maps":"AIzaSyA1234567890abcdefghijklmnopqrstuv"}')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def make_exec(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as fh:
            fh.write(body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def run_check(self, *extra, env_extra=None):
        env = {"PATH": "/usr/bin:/bin", "HOME": self.tmp,
               "AAPT2": os.path.join(self.bin, "aapt2"), "APKSIGNER": os.path.join(self.bin, "apksigner")}
        env.update(env_extra or {})
        out = subprocess.run([sys.executable, "-I", CHECK, self.apk, *extra],
                             capture_output=True, text=True, env=env)
        return out

    def report(self):
        out = self.run_check()
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def by_id(self, report, fid):
        return [f for f in report["findings"] if f["id"] == fid]

    def test_identity_and_build_type(self):
        r = self.report()
        self.assertEqual(r["package"], "mn.demo.app")
        self.assertEqual(r["version"], "1.0.0")
        self.assertEqual(r["build_type"], "debug")
        self.assertIn("react-native-hermes", r["frameworks"])

    def test_debuggable_is_info_on_debug_build(self):
        f = self.by_id(self.report(), "debuggable")[0]
        self.assertEqual(f["severity"], "info")

    def test_debuggable_is_critical_on_release_build(self):
        self.make_exec("apksigner", '#!/bin/bash\necho "Signer #1 certificate DN: CN=Company, O=unitel"\n')
        f = self.by_id(self.report(), "debuggable")[0]
        self.assertEqual(f["severity"], "critical")

    def test_cleartext_and_network_config(self):
        r = self.report()
        self.assertEqual(self.by_id(r, "cleartext-traffic")[0]["severity"], "high")
        nsc = {f["id"]: f for f in r["findings"] if f["id"].startswith("nsc-")}
        self.assertEqual(nsc["nsc-base-cleartext"]["severity"], "high")
        self.assertIn("legacy.example.mn", nsc["nsc-domain-cleartext"]["evidence"])
        self.assertEqual(nsc["nsc-user-ca"]["severity"], "info")  # debug build: proxy-friendly

    def test_exported_components(self):
        r = self.report()
        exported = {f["evidence"].split(" ")[0]: f for f in self.by_id(r, "exported-component")}
        self.assertNotIn("mn.demo.app.MainActivity", exported)          # launcher
        self.assertNotIn("mn.demo.app.SafeService", exported)           # permission protected
        self.assertEqual(exported["mn.demo.app.debug.FixtureActivity"]["severity"], "high")
        self.assertEqual(exported["mn.demo.app.DataProvider"]["severity"], "high")
        self.assertEqual(exported["mn.demo.app.player.PlaybackService"]["severity"], "medium")
        self.assertEqual(exported["androidx.profileinstaller.ProfileInstallReceiver"]["severity"], "info")

    def test_backup_default_and_min_sdk(self):
        r = self.report()
        self.assertEqual(self.by_id(r, "allow-backup")[0]["severity"], "medium")
        self.assertEqual(self.by_id(r, "min-sdk")[0]["severity"], "low")

    def test_secrets_and_http_endpoints(self):
        r = self.report()
        secrets = self.by_id(r, "hardcoded-secret")
        rules = {f["title"] for f in secrets}
        self.assertTrue(any("aws-access-key" in t for t in rules))
        google = [f for f in secrets if "google-api-key" in f["title"]][0]
        self.assertEqual(google["severity"], "medium")
        self.assertNotIn("AKIAABCDEFGHIJKLMNOP", json.dumps(r))
        http = self.by_id(r, "http-endpoint")[0]
        self.assertIn("api.legacy.example.mn", http["evidence"])
        self.assertNotIn("schemas.android.com", http["evidence"])
        self.assertNotIn("www.css", http["evidence"])
        self.assertNotIn("dashif.org", http["evidence"])
        self.assertIn("(1 host)", http["title"])

    def test_missing_aapt2_skips_manifest_checks(self):
        out = self.run_check(env_extra={"AAPT2": "/nonexistent/aapt2", "ANDROID_HOME": self.tmp})
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        self.assertIn("manifest", [s["check"] for s in r["skipped"]])
        self.assertTrue(self.by_id(r, "hardcoded-secret"))

    def test_not_an_apk(self):
        bad = os.path.join(self.tmp, "x.apk")
        with open(bad, "w") as fh:
            fh.write("nope")
        out = subprocess.run([sys.executable, "-I", CHECK, bad], capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)


if __name__ == "__main__":
    unittest.main()
