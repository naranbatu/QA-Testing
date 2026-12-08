#!/usr/bin/env python3
"""Static security checks for an iOS build (.ipa or .app). REA does not parse IPAs.

Usage: python3 -I ios_static.py <path.ipa|path.app> [--entitlements FILE]
Prints JSON {target, bundle_id, version, findings[], skipped[]}. Exit 0; 2 on bad input.
"""
import argparse
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secret_rules import scan_line  # noqa: E402

MAX_SCAN_BYTES = 256 * 1024 * 1024
STRINGS_RE = re.compile(rb"[\x20-\x7e]{6,}")


class InputError(Exception):
    pass


def finding(fid, severity, title, evidence, masvs):
    return {"id": fid, "severity": severity, "title": title, "evidence": evidence, "masvs": masvs}


def safe_extract_ipa(ipa, dest):
    try:
        zf = zipfile.ZipFile(ipa)
    except (OSError, zipfile.BadZipFile) as exc:
        raise InputError("IPA файлыг нээж чадсангүй: %s" % exc)
    with zf:
        for name in zf.namelist():
            parts = name.replace("\\", "/").split("/")
            if name.startswith(("/", "\\")) or ".." in parts:
                raise InputError("IPA доторх аюултай зам татгалзлаа: %s" % name)
        zf.extractall(dest)
    payload = os.path.join(dest, "Payload")
    apps = [d for d in os.listdir(payload) if d.endswith(".app")] if os.path.isdir(payload) else []
    if not apps:
        raise InputError("IPA дотор Payload/*.app олдсонгүй")
    return os.path.join(payload, apps[0])


def load_plist_bytes(data):
    start, end = data.find(b"<?xml"), data.rfind(b"</plist>")
    if start == -1 or end == -1:
        return None
    try:
        return plistlib.loads(data[start:end + len(b"</plist>")])
    except Exception:
        return None


def read_profile(app):
    path = os.path.join(app, "embedded.mobileprovision")
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        return load_plist_bytes(fh.read())


def read_entitlements(app, ent_file, profile):
    if ent_file:
        with open(ent_file, "rb") as fh:
            return plistlib.load(fh), "--entitlements"
    if shutil.which("codesign"):
        out = subprocess.run(["codesign", "-d", "--entitlements", ":-", app],
                             capture_output=True)
        ents = load_plist_bytes(out.stdout) if out.returncode == 0 else None
        if ents is not None:
            return ents, "codesign"
    if profile and isinstance(profile.get("Entitlements"), dict):
        return profile["Entitlements"], "embedded.mobileprovision"
    return None, None


def check_ats(info):
    out = []
    ats = info.get("NSAppTransportSecurity") or {}
    if ats.get("NSAllowsArbitraryLoads") is True:
        out.append(finding("ats-arbitrary-loads", "high",
                           "ATS идэвхгүй: бүх домэйнд HTTP зөвшөөрсөн",
                           "Info.plist NSAllowsArbitraryLoads = true", "MASVS-NETWORK-1"))
    for domain, cfg in sorted((ats.get("NSExceptionDomains") or {}).items()):
        if isinstance(cfg, dict) and (cfg.get("NSExceptionAllowsInsecureHTTPLoads")
                                      or cfg.get("NSTemporaryExceptionAllowsInsecureHTTPLoads")):
            out.append(finding("ats-insecure-exception", "medium",
                               "Домэйнд HTTP (шифрлэлтгүй) зөвшөөрсөн", domain, "MASVS-NETWORK-1"))
    return out


def check_profile(profile):
    if not profile:
        return []
    ents = profile.get("Entitlements") or {}
    if profile.get("ProvisionedDevices") and ents.get("get-task-allow"):
        return [finding("dev-provisioning-profile", "medium",
                        "Development provisioning profile-тэй build",
                        profile.get("Name", "embedded.mobileprovision"), "MASVS-RESILIENCE-1")]
    return []


def check_secrets(app):
    out, seen = [], set()
    for base, _, files in os.walk(app):
        for name in sorted(files):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, app)
            try:
                if os.path.getsize(path) > MAX_SCAN_BYTES:
                    continue
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            for chunk in STRINGS_RE.findall(data):
                for _, rule_id, severity, masked in scan_line(chunk.decode("ascii"), ("secret",)):
                    key = (rel, rule_id, masked)
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append(finding("hardcoded-secret", severity,
                                       "Build дотор нууц түлхүүр (%s)" % rule_id,
                                       "%s: %s" % (rel, masked), "MASVS-STORAGE-1"))
    return out


def check_hardening(app, info, skipped):
    binary = os.path.join(app, info.get("CFBundleExecutable", ""))
    if not info.get("CFBundleExecutable") or not os.path.isfile(binary):
        skipped.append({"check": "binary-hardening", "reason": "Үндсэн binary олдсонгүй"})
        return []
    if not shutil.which("otool"):
        skipped.append({"check": "binary-hardening", "reason": "otool суугаагүй (Xcode CLT)"})
        return []
    header = subprocess.run(["otool", "-hv", binary], capture_output=True, text=True).stdout
    symbols = subprocess.run(["otool", "-Iv", binary], capture_output=True, text=True).stdout
    out = []
    if "PIE" not in header:
        out.append(finding("no-pie", "low", "PIE (ASLR) идэвхгүй", binary, "MASVS-CODE-4"))
    if "___stack_chk_guard" not in symbols and "___stack_chk_fail" not in symbols:
        out.append(finding("no-stack-canary", "low", "Stack canary байхгүй", binary, "MASVS-CODE-4"))
    if "_objc_release" not in symbols and "_swift_release" not in symbols:
        out.append(finding("no-arc", "low", "ARC ашиглаагүй", binary, "MASVS-CODE-4"))
    return out


def analyze(target, ent_file):
    if not os.path.exists(target):
        raise InputError("Файл олдсонгүй: %s" % target)
    workdir = None
    try:
        if os.path.isdir(target) and target.rstrip("/").endswith(".app"):
            app = target
        elif target.endswith(".ipa"):
            workdir = tempfile.mkdtemp(prefix="qa-ipa-")
            app = safe_extract_ipa(target, workdir)
        else:
            raise InputError("Зөвхөн .ipa эсвэл .app дэмжинэ: %s" % target)
        info_path = os.path.join(app, "Info.plist")
        try:
            with open(info_path, "rb") as fh:
                info = plistlib.load(fh)
        except Exception as exc:
            raise InputError("Info.plist уншиж чадсангүй: %s" % exc)

        skipped, findings = [], []
        profile = read_profile(app)
        ents, source = read_entitlements(app, ent_file, profile)
        if ents is None:
            skipped.append({"check": "entitlements", "reason": "Entitlements олдсонгүй (гарын үсэггүй build?)"})
        elif ents.get("get-task-allow") is True:
            findings.append(finding("get-task-allow", "critical",
                                    "Debug build: get-task-allow = true (debugger холбогдож болно)",
                                    "entitlements (%s)" % source, "MASVS-RESILIENCE-2"))
        findings += check_ats(info)
        findings += check_profile(profile)
        findings += check_secrets(app)
        findings += check_hardening(app, info, skipped)
        return {
            "target": os.path.abspath(target),
            "bundle_id": info.get("CFBundleIdentifier"),
            "version": info.get("CFBundleShortVersionString"),
            "findings": findings,
            "skipped": skipped,
        }
    finally:
        if workdir:
            shutil.rmtree(workdir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="iOS build static security checks")
    parser.add_argument("target")
    parser.add_argument("--entitlements")
    args = parser.parse_args()
    try:
        report = analyze(args.target, args.entitlements)
    except InputError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
