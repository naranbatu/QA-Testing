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

## Android / TV (APK) — REA
The plugin starts REA as MCP server `rea` (`rea-agents@7.0.0`). First list the tools it exposes (or `npx -y rea-agents@7.0.0 capabilities --json`) and map them to the checks in `references/android-checks.md`; names in that file are REA capability names, confirm the exact tool names from the live list.
- APK decompile needs JADX + JDK. If `rea doctor --provider jadx` fails, run the manifest/signature checks only and list decompile-based checks under "Шалгагдаагүй".
- Fallback for the manifest when REA is unavailable: `apkanalyzer manifest print <apk>` (Android SDK cmdline-tools) or `aapt2 dump xmltree --file AndroidManifest.xml <apk>`.

## iOS (IPA)
```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/ios_static.py" <build.ipa>
```
Then, if REA is available, run its binary-hardening capability on `Payload/<App>.app/<executable>` to confirm the script's PIE/canary/ARC result. Checks and meaning: `references/ios-checks.md`.

## Runtime logs (all platforms)
Logs captured by `/qa-run` (`qa-reports/<KEY>/<platform>/device.log`):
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
