import json
import os
import plistlib
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANALYZE = os.path.join(SCRIPTS, "storage_analyze.py")
SNAPSHOT = os.path.join(SCRIPTS, "storage_snapshot.sh")
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"


def write(path, data, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as fh:
        fh.write(data)


def android_tree(root, token=True):
    prefs = '<?xml version="1.0"?>\n<map>\n  <string name="lang">mn</string>\n'
    if token:
        prefs += '  <string name="access_token">%s</string>\n' % JWT
    prefs += "</map>\n"
    write(os.path.join(root, "shared_prefs", "session.xml"), prefs)
    os.makedirs(os.path.join(root, "databases"), exist_ok=True)
    db = sqlite3.connect(os.path.join(root, "databases", "app.db"))
    db.execute("create table users (id integer, email text)")
    db.executemany("insert into users values (?, ?)", [(1, "bat@example.mn"), (2, "dorj@example.mn")])
    db.commit()
    db.close()
    write(os.path.join(root, "cache", "okhttp", "journal"), "libcore.io.DiskLruCache\n")
    write(os.path.join(root, "cache", "img", "poster.bin"), b"\x00" * 65536, "wb")


class AnalyzeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.after = os.path.join(self.tmp, "after")
        android_tree(self.after)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_analyze(self, *args):
        out = subprocess.run([sys.executable, "-I", ANALYZE, *args], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_sizes_and_largest(self):
        r = self.run_analyze(self.after)
        self.assertGreaterEqual(r["sizes"]["cache"], 4096)
        self.assertIn("shared_prefs", r["sizes"])
        self.assertEqual(r["largest"][0]["path"], "cache/img/poster.bin")

    def test_token_in_prefs_is_high_and_masked(self):
        r = self.run_analyze(self.after)
        f = [x for x in r["findings"] if x["id"] == "secret-in-storage"][0]
        self.assertEqual(f["severity"], "high")
        self.assertIn("shared_prefs/session.xml", f["evidence"])
        self.assertNotIn(JWT, json.dumps(r))

    def test_sqlite_tables_and_pii(self):
        r = self.run_analyze(self.after)
        self.assertEqual(r["sqlite"][0]["tables"], {"users": 2})
        pii = [x for x in r["findings"] if x["id"] == "pii-in-storage"]
        self.assertEqual(pii[0]["severity"], "medium")
        self.assertIn("databases/app.db", pii[0]["evidence"])
        self.assertNotIn("bat@example.mn", json.dumps(r))

    def test_http_cache_detected(self):
        r = self.run_analyze(self.after)
        self.assertEqual(r["http_cache"][0]["path"], "cache/okhttp")

    def test_binary_plist_is_scanned(self):
        path = os.path.join(self.after, "Library", "Preferences", "mn.demo.plist")
        os.makedirs(os.path.dirname(path))
        with open(path, "wb") as fh:
            plistlib.dump({"authToken": JWT}, fh, fmt=plistlib.FMT_BINARY)
        r = self.run_analyze(self.after)
        self.assertIn("Library/Preferences/mn.demo.plist",
                      " ".join(f["evidence"] for f in r["findings"]))
        self.assertIn("Library/Preferences", r["sizes"])

    def test_diff_against_before(self):
        before = os.path.join(self.tmp, "before")
        android_tree(before, token=False)
        os.remove(os.path.join(before, "cache", "img", "poster.bin"))
        r = self.run_analyze(self.after, "--before", before)
        self.assertIn("cache/img/poster.bin", r["diff"]["added"])
        self.assertIn("shared_prefs/session.xml", [g["path"] for g in r["diff"]["grown"]])

    def test_logout_mode_flags_remaining_token(self):
        r = self.run_analyze(self.after, "--logout")
        ids = [f["id"] for f in r["findings"]]
        self.assertIn("token-after-logout", ids)
        self.assertNotIn("secret-in-storage", ids)

    def test_sqlite_wal_is_read(self):
        path = os.path.join(self.after, "no_backup", "work.db")
        os.makedirs(os.path.dirname(path))
        db = sqlite3.connect(path)
        db.execute("pragma journal_mode=wal")
        db.execute("create table jobs (id integer)")
        db.executemany("insert into jobs values (?)", [(1,), (2,), (3,)])
        db.commit()
        # copy while the WAL is still un-checkpointed, as a device snapshot would be
        snap = os.path.join(self.tmp, "snap")
        shutil.copytree(self.after, snap)
        db.close()
        r = self.run_analyze(snap)
        tables = {d["file"]: d["tables"] for d in r["sqlite"]}
        self.assertEqual(tables["no_backup/work.db"], {"jobs": 3})
        self.assertFalse(os.path.exists(os.path.join(snap, "no_backup", "work.db-journal")))

    def test_known_sdk_token_files_are_info(self):
        write(os.path.join(self.after, "no_backup",
                           "PersistedInstallation.W0RFRkFVTFRd+MTo2OTIx.json"),
              json.dumps({"AuthToken": JWT}))
        r = self.run_analyze(self.after)
        sdk = [f for f in r["findings"] if "PersistedInstallation" in f["evidence"]][0]
        self.assertEqual(sdk["severity"], "info")
        self.assertIn("SDK", sdk["title"])

    def test_missing_dir_exits_2(self):
        out = subprocess.run([sys.executable, "-I", ANALYZE, os.path.join(self.tmp, "nope")],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        write(path, "#!/bin/bash\n" + body + "\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def run_snapshot(self, *args):
        env = {"PATH": self.bin + ":/usr/bin:/bin", "HOME": self.tmp}
        return subprocess.run(["/bin/bash", SNAPSHOT, *args], capture_output=True, text=True, env=env)

    def test_android_not_debuggable_skips(self):
        self.stub("adb", 'echo "run-as: package not debuggable: mn.demo" >&2; exit 1')
        out = self.run_snapshot("android", "mn.demo", os.path.join(self.tmp, "snap"))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("SKIP|"), out.stdout)

    def test_ios_copies_container(self):
        container = os.path.join(self.tmp, "container")
        write(os.path.join(container, "Library", "Preferences", "a.plist"), "x")
        write(os.path.join(container, "Documents", "d.txt"), "y")
        self.stub("xcrun", 'echo "%s"' % container)
        dest = os.path.join(self.tmp, "snap")
        out = self.run_snapshot("ios", "mn.demo", dest)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("OK|"), out.stdout)
        self.assertTrue(os.path.isfile(os.path.join(dest, "Library", "Preferences", "a.plist")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "Documents", "d.txt")))

    def test_bad_platform_exits_2(self):
        out = self.run_snapshot("windows", "mn.demo", os.path.join(self.tmp, "snap"))
        self.assertEqual(out.returncode, 2)


if __name__ == "__main__":
    unittest.main()
