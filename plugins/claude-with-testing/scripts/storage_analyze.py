#!/usr/bin/env python3
"""Analyse an app storage snapshot (Android run-as tar / iOS simulator container).

Usage: python3 -I storage_analyze.py <snapshot_dir> [--before <dir>] [--logout]
Prints JSON {sizes, largest, diff, sqlite, http_cache, findings}. Exit 0; 2 if dir missing.
--logout: the snapshot was taken after logout, so any remaining credential is a finding.
Values are masked; file contents never appear in the output.
"""
import argparse
import collections
import json
import os
import fnmatch
import plistlib
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secret_rules import scan_line  # noqa: E402

TEXT_EXT = {".xml", ".json", ".txt", ".plist", ".prefs", ".properties", ".log", ".csv", ".conf", ""}
MAX_TEXT = 5 * 1024 * 1024
SQLITE_MAGIC = b"SQLite format 3\x00"
ROW_LIMIT = 200
TOP = 15
# Files written by common SDKs (Firebase, Google Play services, WorkManager). Their tokens are
# SDK-managed and low risk; report as info so QA focuses on the app's own storage.
SDK_FILES = ["*PersistedInstallation*.json", "*com.google.android.gms*", "*FirebaseHeartBeat*",
             "*com.google.firebase*", "*androidx.work.workdb*", "*com.crashlytics*",
             "*com.google.android.datatransport*"]
CREDENTIAL_RULES = {"private-key", "jwt", "bearer-token", "aws-access-key", "google-api-key",
                    "password", "otp"}


def walk(root):
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(base, name)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            yield os.path.relpath(full, root).replace(os.sep, "/"), full


def area_of(rel):
    parts = rel.split("/")
    if len(parts) == 1:
        return "(root)"
    if parts[0] == "Library" and len(parts) > 2:
        return "Library/" + parts[1]
    return parts[0]


def head(path, n=1024):
    with open(path, "rb") as fh:
        return fh.read(n)


def text_of(path, rel):
    if os.path.splitext(rel)[1].lower() not in TEXT_EXT or os.path.getsize(path) > MAX_TEXT:
        return None
    with open(path, "rb") as fh:
        data = fh.read()
    if data.startswith(b"bplist") or rel.endswith(".plist"):
        try:
            return json.dumps(plistlib.loads(data), default=str, ensure_ascii=False, indent=0)
        except Exception:
            pass
    if b"\x00" in data[:1024]:
        return None
    return data.decode("utf-8", errors="replace")


def sqlite_info(path):
    """Read tables from a copy (db + -wal/-shm) so un-checkpointed WAL data is included and the
    snapshot itself is never modified."""
    tables, texts = {}, []
    tmp = tempfile.mkdtemp(prefix="qa-sqlite-")
    copy = os.path.join(tmp, "db")
    shutil.copyfile(path, copy)
    for suffix in ("-wal", "-shm"):
        if os.path.isfile(path + suffix):
            shutil.copyfile(path + suffix, copy + suffix)
    try:
        con = sqlite3.connect(copy)
        try:
            names = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
            for name in names:
                q = '"%s"' % name.replace('"', '""')
                tables[name] = con.execute("select count(*) from %s" % q).fetchone()[0]
                for row in con.execute("select * from %s limit %d" % (q, ROW_LIMIT)):
                    texts.extend(v for v in row if isinstance(v, str))
        finally:
            con.close()
    except sqlite3.DatabaseError:
        return None, []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return tables, texts


class Findings:
    def __init__(self, logout):
        self.logout = logout
        self.counts = collections.OrderedDict()

    def scan(self, rel, lines):
        for line in lines:
            for _, rule_id, severity, masked in scan_line(line):
                if self.logout and rule_id in CREDENTIAL_RULES:
                    fid = "token-after-logout"
                    severity = "critical" if severity == "critical" else "high"
                elif rule_id in CREDENTIAL_RULES:
                    fid = "secret-in-storage"
                else:
                    fid = "pii-in-storage"
                if any(fnmatch.fnmatch(rel, pat) for pat in SDK_FILES):
                    fid, severity = "sdk-storage", "info"
                key = (fid, rel, rule_id)
                if key in self.counts:
                    self.counts[key]["n"] += 1
                else:
                    self.counts[key] = {"severity": severity, "masked": masked, "n": 1}

    def as_list(self):
        titles = {
            "secret-in-storage": "Нууц мэдээлэл шифрлэлтгүй хадгалагдсан (%s)",
            "pii-in-storage": "Хувийн мэдээлэл шифрлэлтгүй хадгалагдсан (%s)",
            "token-after-logout": "Logout хийсний дараа нэвтрэх мэдээлэл үлдсэн (%s)",
            "sdk-storage": "SDK (Firebase/Google) өөрийн хадгалсан утга (%s) — аппын код биш",
        }
        out = []
        for (fid, rel, rule_id), v in self.counts.items():
            evidence = "%s: %s" % (rel, v["masked"]) + (" (x%d)" % v["n"] if v["n"] > 1 else "")
            out.append({"id": fid, "severity": v["severity"], "title": titles[fid] % rule_id,
                        "evidence": evidence, "masvs": "MASVS-STORAGE-1"})
        return out


def file_sizes(root):
    return {rel: os.path.getsize(full) for rel, full in walk(root)}


def analyze(root, before, logout):
    sizes = collections.Counter()
    files = []
    sqlite_dbs, http_cache = [], []
    findings = Findings(logout)

    for rel, full in walk(root):
        size = os.path.getsize(full)
        sizes[area_of(rel)] += size
        files.append({"path": rel, "bytes": size})
        name = os.path.basename(rel)
        if name == "journal" or name == "Cache.db":
            d = os.path.dirname(full)
            http_cache.append({"path": os.path.dirname(rel),
                               "bytes": sum(os.path.getsize(f) for _, f in walk(d))})
        if head(full, 16) == SQLITE_MAGIC:
            tables, texts = sqlite_info(full)
            if tables is not None:
                sqlite_dbs.append({"file": rel, "tables": tables})
                findings.scan(rel, texts)
            continue
        text = text_of(full, rel)
        if text is not None:
            findings.scan(rel, text.splitlines())

    diff = None
    if before:
        old, new = file_sizes(before), {f["path"]: f["bytes"] for f in files}
        diff = {
            "added": sorted(p for p in new if p not in old)[:50],
            "removed": sorted(p for p in old if p not in new)[:50],
            "grown": sorted(({"path": p, "before": old[p], "after": new[p]}
                             for p in new if p in old and new[p] > old[p]),
                            key=lambda g: g["before"] - g["after"])[:50],
            "total_before": sum(old.values()),
            "total_after": sum(new.values()),
        }

    return {
        "sizes": dict(sizes.most_common()),
        "total_bytes": sum(sizes.values()),
        "largest": sorted(files, key=lambda f: -f["bytes"])[:TOP],
        "diff": diff,
        "sqlite": sqlite_dbs,
        "http_cache": http_cache,
        "findings": findings.as_list(),
    }


def main():
    parser = argparse.ArgumentParser(description="App storage snapshot analysis")
    parser.add_argument("snapshot")
    parser.add_argument("--before")
    parser.add_argument("--logout", action="store_true")
    args = parser.parse_args()
    for d in (args.snapshot, args.before):
        if d and not os.path.isdir(d):
            print("Хавтас олдсонгүй: %s" % d, file=sys.stderr)
            return 2
    json.dump(analyze(args.snapshot, args.before, args.logout), sys.stdout,
              ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
