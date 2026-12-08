#!/usr/bin/env python3
"""List which servers an Android/TV app connects to, without a proxy.

Fallback for apps that ignore the system proxy (Ktor CIO, OkHttp with Proxy.NO_PROXY, Cronet/QUIC):
samples /proc/net/{tcp,tcp6,udp,udp6} on the device for the app's uid while the test runs.
Shows IP:port and reverse DNS only — no content. Works on release builds too.

Usage: python3 -I app_sockets.py <appId> [--device SERIAL] [--seconds 30] [--no-resolve]
Prints JSON {uid, samples, endpoints[{ip, port, proto, seen, host, note}], findings[]}. Exit 0; 2 if app not found.
"""
import argparse
import collections
import ipaddress
import json
import re
import socket
import subprocess
import sys
import time

PROC_FILES = "/proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6"


def decode_addr(field):
    hexaddr, hexport = field.split(":")
    port = int(hexport, 16)
    raw = bytes.fromhex(hexaddr)
    if len(raw) == 4:
        return str(ipaddress.IPv4Address(raw[::-1])), port
    # IPv6 is stored as four little-endian 32-bit words
    words = b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4))
    ip6 = ipaddress.IPv6Address(words)
    return str(ip6.ipv4_mapped or ip6), port


def remote_endpoints(text, uid):
    eps = set()
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 8 or not re.match(r"^\d+:$", parts[0]) or parts[7] != uid:
            continue
        ip, port = decode_addr(parts[2])
        if port == 0 or ip in ("0.0.0.0", "::", "127.0.0.1", "::1"):
            continue
        eps.add((ip, port))
    return eps


def adb(device, *args):
    cmd = ["adb"] + (["-s", device] if device else []) + list(args)
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def app_uid(device, app_id):
    m = re.search(r"\b(?:appId|userId)=(\d+)", adb(device, "shell", "dumpsys", "package", app_id))
    return m.group(1) if m else None


def summarize(counter, resolve=True):
    endpoints, findings = [], []
    for (ip, port), seen in sorted(counter.items(), key=lambda kv: -kv[1]):
        host = None
        if resolve:
            try:
                host = socket.gethostbyaddr(ip)[0]
            except OSError:
                host = None
        note = "cleartext?" if port == 80 else ("tls" if port == 443 else "")
        endpoints.append({"ip": ip, "port": port, "seen": seen, "host": host, "note": note})
        if port == 80:
            findings.append({"id": "port-80-connection", "severity": "medium",
                             "title": "Апп 80 порт руу холбогдсон (шифрлэлтгүй HTTP байж магадгүй)",
                             "evidence": "%s:%d%s" % (ip, port, " (%s)" % host if host else ""),
                             "masvs": "MASVS-NETWORK-1"})
    return {"endpoints": endpoints, "findings": findings}


def main():
    p = argparse.ArgumentParser(description="App socket endpoints (no proxy)")
    p.add_argument("app_id")
    p.add_argument("--device")
    p.add_argument("--seconds", type=float, default=30)
    p.add_argument("--no-resolve", action="store_true")
    args = p.parse_args()
    uid = app_uid(args.device, args.app_id)
    if not uid:
        print("Апп олдсонгүй: %s" % args.app_id, file=sys.stderr)
        return 2
    counter = collections.Counter()
    samples = 0
    deadline = time.time() + args.seconds
    while True:
        for ep in remote_endpoints(adb(args.device, "shell", "cat " + PROC_FILES), uid):
            counter[ep] += 1
        samples += 1
        if time.time() >= deadline:
            break
        time.sleep(0.5)
    report = {"uid": uid, "samples": samples}
    report.update(summarize(counter, resolve=not args.no_resolve))
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
