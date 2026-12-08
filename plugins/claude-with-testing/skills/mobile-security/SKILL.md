---
name: mobile-security
description: Use when running or interpreting a security check on the QA team's mobile builds — static analysis of an APK (Android / TV-STB, via the REA MCP server) or IPA (iOS, via ios_static.py), scanning runtime logs for leaked tokens/PII, assigning severities, masking secrets, and writing security.md / security.json for a Jira ticket.
---

# Mobile build security checks

Reply in Mongolian. Write findings in Mongolian with the MASVS id.

## Authorization
Only analyse builds of the company's own apps that the QA received for testing. If the artifact's package/bundle id does not match `.qa/config.yaml`, stop and ask. (REA's DISCLAIMER: lawful analysis of software you own or are authorized to examine.)

## Masking
Never print, store or send a full secret, token, password or personal value. Use the scripts' `masked_sample` (first 4 chars + `****`). When you quote code or manifest lines as evidence, mask the value the same way.

## Android / TV (APK)
**Always run the baseline first** — it needs only Android build-tools (aapt2, apksigner):
```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/apk_static.py" <app.apk>
```
It covers manifest (debuggable, cleartext, backup, minSdk, exported components with launcher/permission/library filtering), network security config (incl. user CA / debug-overrides), signing certificate → `build_type` (debug cert = debug build), hard-coded secrets and `http://` hosts in dex/assets, and framework detection. If both a debug and a release APK are available, run it on both and say which findings exist only in debug.

**Then REA** (MCP server `rea`, `rea-agents@7.0.0`) for what needs deeper analysis. Verified REA 7.0.0 CLI names: `inspect-apk-signature`, `inspect-android-package`, `search-android-classes`, `inspect-android-class`, `inspect-android-method`, `decode-android-resources`, `identify-flutter-build`, `inspect-binary-hardening` (native `.so`), `inspect-sqlite-database`. List the MCP tools at runtime and use the matching ones.
- `inspect-apk-signature`, `inspect-binary-hardening`, `identify-flutter-build` work without extra setup.
- Everything that decompiles (`inspect-android-package`, class/method inspection, code search for TrustManager/WebView checks A8–A10) needs **`REA_JADX_MCP_JAR`** pointing at the jadx-headless-mcp 0.8.0 JAR (Homebrew `jadx` is not enough; REA does not download it). Without it, list A8–A10 under "Шалгагдаагүй" with that reason — do not claim they passed.

## iOS (IPA)
```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/ios_static.py" <build.ipa>
```
Then, if REA is available, run its binary-hardening capability on `Payload/<App>.app/<executable>` to confirm the script's PIE/canary/ARC result. Checks and meaning: `references/ios-checks.md`.

## Runtime logs (all platforms)
Logs captured by `/qa-run` (`qa-reports/<KEY>/<platform>/device.log`). On Android the log must be the **app's uid only** (`adb logcat --uid=<uid>`): a full-device log is dominated by other processes — in testing, Maestro's own driver produced thousands of false "password" hits.
```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/logcat_scan.py" qa-reports/<KEY>/<platform>/device.log
```
Group identical (rule, masked_sample) hits; report first line number and count.

## Severity and outcome
Follow `references/severity.md`. Then write:
- `qa-reports/<KEY>/security.json`:
  ```json
  {"target": "...", "platform": "android|ios|tv", "build": {"id": "...", "version": "...", "debuggable": true},
   "findings": [{"id": "...", "severity": "high", "title": "...", "evidence": "...", "masvs": "MASVS-NETWORK-1", "fix": "..."}],
   "skipped": [{"check": "...", "reason": "..."}],
   "counts": {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}}
  ```
- `qa-reports/<KEY>/security.md`: Mongolian summary — counts, table of findings (severity, title, evidence, fix), then "Шалгагдаагүй" list. Never claim a check passed if it was skipped.

Debug/staging builds legitimately have `debuggable` / `get-task-allow`: still report it, but mark it **"Release build-д байх ёсгүй"** and lower to Info when `build_type` is explicitly debug/staging. Report it as Critical only for release/production builds.
