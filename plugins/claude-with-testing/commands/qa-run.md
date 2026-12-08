---
description: Maestro flow-уудыг Android/iOS/TV дээр ажиллуулж, log, network, storage-ийг зэрэг цуглуулна
argument-hint: "<JIRA-KEY|flow-path> [--platform android|ios|tv|all] [--no-network] [--no-storage]"
---

Run QA flows for `$ARGUMENTS`. Reply in Mongolian. Skills: `maestro-flows`, `app-internals`, `mobile-security`.

For each requested platform (default: all in `.qa/config.yaml` that have flows), with `R=qa-reports/<KEY>/<platform>`:

1. **Device**: Android — `adb devices`; TV — `adb connect <config device>`; iOS — booted simulator. None available → report and skip that platform. Install the build from the config artifact glob if the QA asks (`adb install -r`, `xcrun simctl install booted`).
2. **Build type**: detect debuggable (app-internals skill) and note app version (`adb shell dumpsys package <appId> | grep versionName` / Info.plist).
3. **Before** (unless disabled in args or config):
   - `storage_snapshot.sh <platform> <appId> $R/storage-before <device>`
   - `network_capture.sh start <platform> $R/network.har <port> <device>` (iOS: ask before changing macOS proxy).
   - Start log capture in the background: Android/TV `adb -s <device> logcat -c` then `adb -s <device> logcat -v time > $R/device.log`; iOS `xcrun simctl spawn booted log stream --level debug --predicate 'subsystem CONTAINS "<appId>" OR process == "<executable>"' > $R/device.log`.
4. **Run**: `maestro --device <device> test <flows> --format junit --output $R/junit.xml --test-output-dir $R/artifacts` (env credentials from the QA, not files).
5. **After — always, even if Maestro failed**: stop log capture; `network_capture.sh stop <platform> $R/network.har <device>`; restore macOS proxy if it was changed; `storage_snapshot.sh … $R/storage-after`.
6. **Analyse**:
   - `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/logcat_scan.py" $R/device.log`; also grep `FATAL EXCEPTION|ANR in` for crashes.
   - `har_analyze.py $R/network.har` → `network.json/md`.
   - `storage_analyze.py $R/storage-after --before $R/storage-before` → `storage.json/md`.
   - Classify each failed flow (maestro-flows skill table) after looking at its screenshot.
7. Write `qa-reports/<KEY>/summary.md`: AC × platform table (PASS / FAIL / FLOW / Тестлээгүй), crashes, top network errors and slow calls, storage growth, security findings from log/network/storage, FRAGILE selectors, things not checked and why.
8. End with the next step: `/qa-security` (if the build was not scanned yet) and `/qa-report <KEY>`.
