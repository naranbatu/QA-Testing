#!/usr/bin/env python3
"""Scan a runtime log (adb logcat / simctl log stream) for leaked secrets and PII.

Usage: python3 -I logcat_scan.py [FILE]   (reads stdin when FILE is omitted)
Prints a JSON array of {rule, severity, line_no, masked_sample}. Exit 0; 2 if FILE unreadable.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secret_rules import scan_text  # noqa: E402


def main(argv):
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if len(argv) > 1:
        try:
            with open(argv[1], encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            print("log файлыг уншиж чадсангүй: %s" % exc, file=sys.stderr)
            return 2
    else:
        text = sys.stdin.read()
    json.dump(scan_text(text), sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
