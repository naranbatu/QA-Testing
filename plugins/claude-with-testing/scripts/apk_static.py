#!/usr/bin/env python3
"""Static security checks for an Android / TV APK without decompiling.

Used on its own or as the fallback when REA's JADX provider is not configured.
Manifest + network security config come from `aapt2 dump`; the signing certificate from
`apksigner`; secrets / http endpoints from printable strings in dex, assets and raw resources.

Usage: python3 -I apk_static.py <app.apk>
Env:   AAPT2, APKSIGNER (paths) — otherwise searched in ANDROID_HOME / ~/Library/Android/sdk / PATH.
Prints JSON {target, package, version, build_type, frameworks, findings[], skipped[]}. Exit 0; 2 on bad input.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secret_rules import scan_line  # noqa: E402

STRINGS_RE = re.compile(rb"[\x20-\x7e]{6,}")
HTTP_RE = re.compile(r"http://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.([A-Za-z]{2,}))(?![A-Za-z0-9-])")
# Only report hosts with a real-looking TLD; string fragments like "www.css" are dropped.
HTTP_TLDS = {"com", "net", "org", "mn", "io", "dev", "app", "co", "tv", "me", "info", "biz", "cloud",
             "kr", "jp", "cn", "ru", "uk", "de", "us", "asia", "xyz", "site", "online", "tech", "ai"}
# Spec / library hosts that appear in almost every APK and are not app traffic.
HTTP_IGNORE = {
    "schemas.android.com", "www.w3.org", "ns.adobe.com", "xmlpull.org", "schemas.xmlsoap.org",
    "java.sun.com", "www.apache.org", "xml.org", "json-schema.org", "purl.org", "xmlns.jcp.org",
    "www.example.com", "example.com", "localhost", "www.slf4j.org", "xml.apache.org",
    "www.google.com", "goo.gl", "g.co", "www.xml.org", "ns.google.com", "dashif.org",
    "schemas.microsoft.com", "scripts.sil.org", "jmdns.org", "www.youtube.com", "youtube.com",
    "www.facebook.com", "aomedia.org", "www.webmproject.org", "ns.useplus.org", "iptc.org",
    "cipa.jp", "www.npes.org", "www.aiim.org", "www.unicode.org", "www.ietf.org",
}
SCAN_PREFIXES = ("classes", "assets/", "res/raw/")
SCAN_SUFFIXES = (".dex", ".json", ".properties", ".txt", ".js", ".bundle", ".xml", ".conf")
MAX_SCAN_BYTES = 128 * 1024 * 1024
COMPONENTS = ("activity", "activity-alias", "service", "receiver", "provider")


class InputError(Exception):
    pass


def finding(fid, severity, title, evidence, masvs):
    return {"id": fid, "severity": severity, "title": title, "evidence": evidence, "masvs": masvs}


def find_tool(env_name, tool):
    explicit = os.environ.get(env_name)
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    roots = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
             os.path.expanduser("~/Library/Android/sdk"), os.path.expanduser("~/Android/Sdk")]
    for root in filter(None, roots):
        found = sorted(glob.glob(os.path.join(root, "build-tools", "*", tool)))
        if found:
            return found[-1]
    return shutil.which(tool)


# ---------- aapt2 xmltree parsing ----------

def _attr(line):
    body = line.split("A: ", 1)[1]
    name, _, value = body.partition("=")
    name = re.sub(r"\(0x[0-9a-f]+\)$", "", name.split(":")[-1] if "schemas.android.com" in name else name)
    value = value.strip()
    m = re.match(r'^"(.*?)"(?: \(Raw: .*\))?$', value)
    if m:
        value = m.group(1)
    elif value in ("true", "0xffffffff", "-1"):
        value = True
    elif value in ("false", "0x0", "0"):
        value = False
    return name, value


def parse_xmltree(text):
    """Return root node {tag, attrs, children, text} from `aapt2 dump xmltree` output."""
    root = {"tag": "#root", "attrs": {}, "children": [], "text": []}
    stack = [(-1, root)]
    for line in text.splitlines():
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if stripped.startswith("E: "):
            tag = stripped[3:].split(" ")[0]
            while stack[-1][0] >= indent:
                stack.pop()
            node = {"tag": tag, "attrs": {}, "children": [], "text": []}
            stack[-1][1]["children"].append(node)
            stack.append((indent, node))
        elif stripped.startswith("A: "):
            k, v = _attr(stripped)
            stack[-1][1]["attrs"][k] = v
        elif stripped.startswith("T: "):
            stack[-1][1]["text"].append(stripped[3:].strip().strip("'\""))
    return root


def iter_nodes(node, tag=None):
    for child in node["children"]:
        if tag is None or child["tag"] == tag:
            yield child
        yield from iter_nodes(child, tag)


def first(node, tag):
    return next(iter_nodes(node, tag), None)


def aapt2_dump(aapt2, apk, *args):
    out = subprocess.run([aapt2, "dump", *args, apk], capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else None


def resource_file(resources_text, res_id):
    lines = resources_text.splitlines()
    for i, line in enumerate(lines):
        if re.search(r"resource %s " % re.escape(res_id), line):
            for nxt in lines[i + 1:i + 4]:
                m = re.search(r"\(file\) (\S+)", nxt)
                if m:
                    return m.group(1)
    return None


# ---------- checks ----------

def check_manifest(manifest, build_type, package):
    out = []
    app = first(manifest, "application") or {"attrs": {}, "children": []}
    a = app["attrs"]
    sdk = first(manifest, "uses-sdk")
    min_sdk = int(sdk["attrs"].get("minSdkVersion", 1)) if sdk else 1
    target_sdk = int(sdk["attrs"].get("targetSdkVersion", min_sdk)) if sdk else min_sdk
    release = build_type != "debug"

    if a.get("debuggable") is True:
        out.append(finding("debuggable", "critical" if release else "info",
                           "android:debuggable=true" + ("" if release else " (debug build — release-д байх ёсгүй)"),
                           "AndroidManifest.xml <application>", "MASVS-RESILIENCE-2"))
    if a.get("usesCleartextTraffic") is True:
        out.append(finding("cleartext-traffic", "high", "Бүх домэйнд шифрлэлтгүй HTTP зөвшөөрсөн",
                           "usesCleartextTraffic=true", "MASVS-NETWORK-1"))
    if a.get("allowBackup") is not False and not (a.get("dataExtractionRules") or a.get("fullBackupContent")):
        out.append(finding("allow-backup", "medium", "Аппын өгөгдөл backup-аар гарч болно (allowBackup)",
                           "allowBackup=%s" % a.get("allowBackup", "default(true)"), "MASVS-STORAGE-2"))
    if min_sdk < 24:
        out.append(finding("min-sdk", "low", "minSdkVersion хуучин (%d < 24)" % min_sdk,
                           "uses-sdk minSdkVersion=%d" % min_sdk, "MASVS-CODE-3"))

    for comp in iter_nodes(app):
        if comp["tag"] not in COMPONENTS:
            continue
        ca = comp["attrs"]
        name = ca.get("name", "?")
        if isinstance(name, str) and name.startswith("."):
            name = package + name
        filters = list(iter_nodes(comp, "intent-filter"))
        exported = ca.get("exported")
        if exported is None:
            exported = bool(filters) and target_sdk < 31
        if exported is not True or ca.get("permission") or ca.get("readPermission"):
            continue
        actions = {n["attrs"].get("name") for f in filters for n in iter_nodes(f, "action")}
        cats = {n["attrs"].get("name") for f in filters for n in iter_nodes(f, "category")}
        if "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in cats:
            continue
        own = isinstance(name, str) and name.startswith(package)
        if not own:
            severity, note = "info", "сан (library) компонент"
        elif comp["tag"] == "provider" or not filters:
            severity, note = "high", "permission-гүй, intent-filter-гүй — гаднаас шууд дуудагдана"
        else:
            severity, note = "medium", "intent-filter-тэй, permission-гүй — зориулалтыг шалгах"
        out.append(finding("exported-component", severity,
                           "Exported %s (%s)" % (comp["tag"], note),
                           "%s %s" % (name, ",".join(sorted(a for a in actions if a)) or "-"),
                           "MASVS-PLATFORM-1"))
    return out, a.get("networkSecurityConfig")


def check_nsc(nsc, build_type):
    out = []
    base = first(nsc, "base-config")
    if base and base["attrs"].get("cleartextTrafficPermitted") is True:
        out.append(finding("nsc-base-cleartext", "high", "Network security config: бүх домэйнд HTTP",
                           "base-config cleartextTrafficPermitted=true", "MASVS-NETWORK-1"))
    for dc in iter_nodes(nsc, "domain-config"):
        if dc["attrs"].get("cleartextTrafficPermitted") is True:
            domains = [t for d in iter_nodes(dc, "domain") for t in d["text"]]
            out.append(finding("nsc-domain-cleartext", "medium", "Тодорхой домэйнд HTTP зөвшөөрсөн",
                               ", ".join(domains) or "domain-config", "MASVS-NETWORK-1"))
    user_outside_debug = False
    debug_user = False
    for section in nsc["children"][0]["children"] if nsc["children"] else []:
        users = [c for c in iter_nodes(section, "certificates") if c["attrs"].get("src") == "user"]
        if not users:
            continue
        if section["tag"] == "debug-overrides":
            debug_user = True
        else:
            user_outside_debug = True
    if user_outside_debug:
        release = build_type != "debug"
        out.append(finding("nsc-user-ca", "medium" if release else "info",
                           "User CA-д итгэдэг" + (" (release: MITM эрсдэл)" if release else " (debug: proxy-оор HTTPS харагдана)"),
                           "trust-anchors certificates src=user", "MASVS-NETWORK-2"))
    elif debug_user:
        out.append(finding("nsc-user-ca", "info", "debug-overrides-д user CA (debug build дээр HTTPS харагдана)",
                           "debug-overrides", "MASVS-NETWORK-2"))
    return out


def check_strings(apk):
    out, seen, hosts = [], set(), {}
    with zipfile.ZipFile(apk) as zf:
        for info in zf.infolist():
            name = info.filename
            if info.file_size > MAX_SCAN_BYTES:
                continue
            if not (name.startswith(SCAN_PREFIXES) or name.endswith(SCAN_SUFFIXES)):
                continue
            if name == "AndroidManifest.xml" or (name.startswith("res/") and not name.startswith("res/raw/")):
                continue
            data = zf.read(name)
            for chunk in STRINGS_RE.findall(data):
                s = chunk.decode("ascii")
                for m in HTTP_RE.finditer(s):
                    host, tld = m.group(1).lower(), m.group(2).lower()
                    if tld in HTTP_TLDS and host not in HTTP_IGNORE and not host.endswith(".w3.org"):
                        hosts.setdefault(host, name)
                for _, rule_id, severity, masked in scan_line(s, ("secret",)):
                    key = (name, rule_id, masked)
                    if key in seen:
                        continue
                    seen.add(key)
                    sev = "medium" if rule_id == "google-api-key" else severity
                    title = "Build дотор нууц түлхүүр (%s)" % rule_id
                    if rule_id == "google-api-key":
                        title += " — Firebase/Google key бол console дээр хязгаарласан эсэхийг шалгах"
                    out.append(finding("hardcoded-secret", sev, title, "%s: %s" % (name, masked),
                                       "MASVS-STORAGE-1"))
    if hosts:
        listed = sorted(hosts)[:10]
        out.append(finding("http-endpoint", "medium", "Build дотор http:// хаяг (%d host)" % len(hosts),
                           ", ".join(listed), "MASVS-NETWORK-1"))
    return out


def detect_frameworks(apk):
    found = []
    with zipfile.ZipFile(apk) as zf:
        names = set(zf.namelist())
        if any(n.endswith("libflutter.so") for n in names):
            found.append("flutter")
        if "assets/index.android.bundle" in names:
            head = zf.read("assets/index.android.bundle")[:4]
            found.append("react-native-hermes" if head == b"\xc6\x1f\xbc\x03" else "react-native-js")
        if any(n.startswith("lib/") and n.endswith("libreactnative.so") for n in names) and \
                not any(f.startswith("react-native") for f in found):
            found.append("react-native")
    return found


def signing_build_type(apk, skipped):
    apksigner = find_tool("APKSIGNER", "apksigner")
    if not apksigner:
        skipped.append({"check": "signature", "reason": "apksigner олдсонгүй (Android build-tools)"})
        return "unknown"
    out = subprocess.run([apksigner, "verify", "--print-certs", apk], capture_output=True, text=True)
    text = out.stdout + out.stderr
    if "CN=Android Debug" in text:
        return "debug"
    if "certificate DN" in text:
        return "release"
    skipped.append({"check": "signature", "reason": "Гарын үсэг уншигдсангүй"})
    return "unknown"


def analyze(apk):
    if not os.path.isfile(apk):
        raise InputError("Файл олдсонгүй: %s" % apk)
    if not zipfile.is_zipfile(apk):
        raise InputError("APK (zip) файл биш: %s" % apk)
    skipped, findings = [], []
    build_type = signing_build_type(apk, skipped)
    package = version = None

    aapt2 = find_tool("AAPT2", "aapt2")
    manifest_text = aapt2_dump(aapt2, apk, "xmltree", "--file", "AndroidManifest.xml") if aapt2 else None
    if manifest_text:
        manifest = parse_xmltree(manifest_text)
        root = first(manifest, "manifest") or {"attrs": {}}
        package = root["attrs"].get("package")
        version = root["attrs"].get("versionName")
        manifest_findings, nsc_ref = check_manifest(manifest, build_type, package or "")
        findings += manifest_findings
        if isinstance(nsc_ref, str) and nsc_ref.startswith("@"):
            resources = aapt2_dump(aapt2, apk, "resources") or ""
            path = resource_file(resources, nsc_ref[1:])
            nsc_text = aapt2_dump(aapt2, apk, "xmltree", "--file", path) if path else None
            if nsc_text:
                findings += check_nsc(parse_xmltree(nsc_text), build_type)
            else:
                skipped.append({"check": "network-security-config", "reason": "Файлыг олж уншиж чадсангүй"})
    else:
        skipped.append({"check": "manifest", "reason": "aapt2 олдсонгүй эсвэл manifest уншигдсангүй"})

    findings += check_strings(apk)
    return {
        "target": os.path.abspath(apk),
        "package": package,
        "version": version,
        "build_type": build_type,
        "frameworks": detect_frameworks(apk),
        "findings": findings,
        "skipped": skipped,
    }


def main(argv):
    if len(argv) != 2 or argv[1] in ("-h", "--help"):
        print(__doc__.strip(), file=sys.stderr if len(argv) != 2 else sys.stdout)
        return 0 if len(argv) == 2 else 2
    try:
        report = analyze(argv[1])
    except (InputError, zipfile.BadZipFile) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
