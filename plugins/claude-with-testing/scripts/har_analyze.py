#!/usr/bin/env python3
"""Analyse a HAR capture (mitmproxy hardump, Charles, Proxyman, Chrome) for QA.

Usage: python3 -I har_analyze.py <file.har> [--slow-ms 2000] [--big-bytes 1048576]
Prints JSON {summary, errors, slow, big, duplicates, cache_missing, findings}. Exit 0; 2 on bad HAR.
Secrets are masked; raw bodies never appear in the output.
"""
import argparse
import collections
import json
import os
import re
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secret_rules import mask, scan_line  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "10.0.2.2"}
STATIC_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js",
              ".woff", ".woff2", ".ttf", ".otf", ".ico"}
CACHE_HEADERS = {"cache-control", "etag", "expires", "last-modified"}
SENSITIVE_PARAM = re.compile(
    r"(?i)^(.*token.*|api[_-]?key|key|secret|client[_-]?secret|password|passwd|pwd|session|sid|auth|otp|pin)$")
SERVER_LEAK_RULES = {"private-key", "aws-access-key", "google-api-key"}
TOP = 20


def headers(obj):
    return [(h.get("name", ""), h.get("value", "")) for h in obj.get("headers") or []]


def header_names(obj):
    return {n.lower() for n, _ in headers(obj)}


def short(url):
    p = urlsplit(url)
    return "%s://%s%s" % (p.scheme, p.netloc, p.path)


def secret_hits(text, rules=None):
    out = []
    for line in (text or "").splitlines():
        for _, rule_id, severity, masked in scan_line(line):
            if rules is None or rule_id in rules:
                out.append((rule_id, severity, masked))
    return out


def analyze(data, slow_ms, big_bytes):
    entries = data["log"]["entries"]
    findings, seen = [], set()

    def add(fid, severity, title, evidence, masvs):
        key = (fid, evidence)
        if key not in seen:
            seen.add(key)
            findings.append({"id": fid, "severity": severity, "title": title,
                             "evidence": evidence, "masvs": masvs})

    hosts = collections.Counter()
    tunnels = collections.Counter()
    errors, slow, big, cache_missing = [], [], [], []
    gets = collections.Counter()

    for e in entries:
        req, resp = e.get("request", {}), e.get("response", {})
        method = req.get("method", "GET").upper()
        url = req.get("url", "")
        parts = urlsplit(url)
        host = parts.hostname or url
        if method == "CONNECT":
            tunnels[host] += 1
            continue
        hosts[host] += 1
        status = resp.get("status", 0)
        elapsed = e.get("time") or 0
        content = resp.get("content") or {}
        size = max(content.get("size") or 0, resp.get("bodySize") or 0)

        if status >= 400 or status == 0:
            errors.append({"method": method, "url": short(url), "status": status})
        if elapsed > slow_ms:
            slow.append({"method": method, "url": short(url), "ms": round(elapsed)})
        if size > big_bytes:
            big.append({"method": method, "url": short(url), "bytes": size})
        if method == "GET" and status == 200:
            gets[short(url) if not parts.query else url.split("#")[0]] += 1
            ext = os.path.splitext(parts.path)[1].lower()
            if ext in STATIC_EXT and not (header_names(resp) & CACHE_HEADERS):
                cache_missing.append({"url": short(url)})

        cleartext = parts.scheme == "http" and host not in LOCAL_HOSTS
        if cleartext:
            add("cleartext-request", "high", "Шифрлэлтгүй HTTP хүсэлт", "%s %s" % (method, short(url)),
                "MASVS-NETWORK-1")

        for name, value in parse_qsl(parts.query, keep_blank_values=False):
            if SENSITIVE_PARAM.match(name) and len(value) >= 6:
                add("token-in-url", "high", "URL дотор нууц параметр (log, history-д үлдэнэ)",
                    "%s?%s=%s" % (short(url), name, mask(value)), "MASVS-NETWORK-1")
        for rule_id, severity, masked in secret_hits(parts.path + " " + parts.query):
            add("token-in-url", "high", "URL дотор нууц утга (%s)" % rule_id,
                "%s: %s" % (short(url), masked), "MASVS-NETWORK-1")

        req_body = (req.get("postData") or {}).get("text", "")
        resp_body = content.get("text", "")
        if cleartext:
            for rule_id, severity, masked in secret_hits(req_body) + secret_hits(resp_body):
                add("secret-over-cleartext", "high",
                    "HTTP-ээр нууц/хувийн мэдээлэл дамжсан (%s)" % rule_id,
                    "%s: %s" % (short(url), masked), "MASVS-NETWORK-1")
        for rule_id, severity, masked in secret_hits(resp_body, SERVER_LEAK_RULES):
            add("secret-in-body", severity, "Серверийн хариунд нууц түлхүүр (%s)" % rule_id,
                "%s: %s" % (short(url), masked), "MASVS-STORAGE-1")

        for name, value in headers(resp):
            if name.lower() != "set-cookie":
                continue
            attrs = {a.strip().split("=")[0].lower() for a in value.split(";")[1:]}
            missing = [a for a in ("secure", "httponly") if a not in attrs]
            if missing:
                cookie_name = value.split("=", 1)[0].strip()
                add("insecure-cookie", "medium", "Cookie-д %s тохиргоо дутуу" % "/".join(missing),
                    "%s: cookie '%s'" % (short(url), cookie_name), "MASVS-NETWORK-1")

    duplicates = [{"url": u, "count": n} for u, n in gets.most_common() if n >= 2]
    return {
        "summary": {
            "requests": sum(hosts.values()),
            "hosts": dict(hosts.most_common()),
            "tunnels_only": dict(tunnels.most_common()),
            "errors": len(errors),
            "duplicates": len(duplicates),
        },
        "errors": errors[:TOP * 5],
        "slow": sorted(slow, key=lambda x: -x["ms"])[:TOP],
        "big": sorted(big, key=lambda x: -x["bytes"])[:TOP],
        "duplicates": duplicates[:TOP],
        "cache_missing": cache_missing[:TOP * 2],
        "findings": findings,
    }


def main():
    parser = argparse.ArgumentParser(description="HAR analysis for mobile QA")
    parser.add_argument("har")
    parser.add_argument("--slow-ms", type=int, default=2000)
    parser.add_argument("--big-bytes", type=int, default=1024 * 1024)
    args = parser.parse_args()
    try:
        with open(args.har, encoding="utf-8") as fh:
            data = json.load(fh)
        data["log"]["entries"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("HAR файлыг уншиж чадсангүй: %s" % exc, file=sys.stderr)
        return 2
    json.dump(analyze(data, args.slow_ms, args.big_bytes), sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
