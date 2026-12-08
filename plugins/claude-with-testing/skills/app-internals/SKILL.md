---
name: app-internals
description: Use when QA wants to see what the app does behind the screen — capturing or importing network traffic (HAR via mitmproxy, Charles, Proxyman), finding failed/slow/duplicate/uncached API calls and insecure traffic, or inspecting the app's cache and local storage (SharedPreferences, SQLite, plist, HTTP cache) on Android/TV debuggable builds and the iOS simulator, including "token left after logout" checks.
---

# App internals: network and storage

Reply in Mongolian. Everything shown to QA or sent to Jira is masked by the scripts; never paste raw HAR bodies, cookies, prefs or DB rows.

Scripts (all print JSON or `STATUS|…` lines):
- `${CLAUDE_PLUGIN_ROOT}/scripts/network_capture.sh start|stop <platform> <har> [port] [device]`
- `${CLAUDE_PLUGIN_ROOT}/scripts/har_analyze.py <har> [--slow-ms N]`
- `${CLAUDE_PLUGIN_ROOT}/scripts/storage_snapshot.sh <platform> <appId> <out_dir> [device]`
- `${CLAUDE_PLUGIN_ROOT}/scripts/storage_analyze.py <dir> [--before <dir>] [--logout]`
Run Python with `python3 -I`.

## Build type decides what is visible
Detect once per run:
- Android/TV: `adb shell run-as <appId> true` succeeds → debuggable. Also `adb shell dumpsys package <appId> | grep -i flags` shows `DEBUGGABLE`.
- iOS simulator: storage always readable; HTTPS readable after the CA is added to the simulator.

| | Debug/staging build | Release build |
|---|---|---|
| Storage (Android/TV) | full snapshot | SKIP — say "release build: storage харагдахгүй" |
| Storage (iOS sim) | full | full |
| HTTPS content | yes, if app trusts user CAs (debug network_security_config) | no — only host names (CONNECT); report "HTTPS агуулга харагдсангүй" |

Never treat "not visible" as "no problem". List it under "Шалгагдаагүй".

## Network capture during /qa-run
1. One-time CA setup — see `references/proxy-setup.md`. Check it is done before the first run; if not, guide the QA.
2. `network_capture.sh start <platform> qa-reports/<KEY>/<platform>/network.har <port> <device>` **before** Maestro.
3. Run Maestro.
4. **Always** `network_capture.sh stop …` afterwards — also when Maestro failed or was interrupted. A device left pointing at a dead proxy has no internet; if you are unsure whether stop ran, run it again (it is idempotent and resets to the saved previous proxy, or `:0`).
5. iOS: the script answers `MANUAL|…`. Ask the QA before changing the macOS proxy:
   `networksetup -setwebproxy Wi-Fi 127.0.0.1 <port>` and `-setsecurewebproxy`; after the run `networksetup -setwebproxystate Wi-Fi off` and `-setsecurewebproxystate Wi-Fi off`. Or let the QA record with Proxyman and import the HAR.

## Apps that ignore the proxy (important)
Many apps never use the system proxy (Ktor CIO engine, OkHttp with `Proxy.NO_PROXY`, Cronet/QUIC, Flutter's `HttpClient`). Then the HAR has **0 requests** although the app is online. Never report "no network problems" from an empty HAR:
1. Always run the socket sampler in parallel with Maestro (works on release builds too, no CA needed):
   `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/app_sockets.py" <appId> --device <serial> --seconds <run length>` → `sockets.json`.
2. HAR has 0 requests but `sockets.json` shows remote endpoints → report: "Апп системийн proxy-г ашигладаггүй — HTTPS агуулга харагдсангүй", list endpoints (IP, port, reverse DNS), and add a developer request: support the system proxy in debug builds.
3. Both empty → the app made no network calls during the run (say so).
To prove the proxy path itself works, open a page in Chrome on the device during a short capture; Chrome traffic in the HAR = proxy OK.

## Network analysis
`har_analyze.py` → write `qa-reports/<KEY>/<platform>/network.json` and a Mongolian `network.md`:
- Ерөнхий: total requests, per host, tunnels-only hosts (HTTPS not decrypted).
- Алдаа: 4xx/5xx with endpoint (group same endpoint+status). Map them to the AC steps where they happened if timing allows.
- Удаан: > 2000 ms (top 20). Том: > 1 MB.
- Cache: duplicate identical GETs (same screen loading the same data repeatedly), static files without cache headers.
- Аюулгүй байдал: `findings` → merge into `security.json` (same severity policy as the mobile-security skill).
A 5xx/4xx that matches a failed AC is strong bug evidence: add the method, path and status (no bodies) to the bug's "Нотолгоо".

## Storage snapshot during /qa-run
1. `storage_snapshot.sh … qa-reports/<KEY>/<platform>/storage-before` before Maestro.
2. `storage_snapshot.sh … storage-after` after Maestro.
3. If the ticket/flows include logout: after the logout flow take `storage-logout` and run `storage_analyze.py storage-logout --logout`.
4. `storage_analyze.py storage-after --before storage-before` → `storage.json` + Mongolian `storage.md`:
   - Хэмжээ: per area (cache, databases, shared_prefs, Library/Caches, Documents…), largest files, growth during the run.
   - HTTP cache present? (OkHttp `journal`, iOS `Cache.db`) — absence plus duplicate GETs in the HAR suggests caching is off.
   - SQLite tables and row counts.
   - Findings: credentials/PII stored in plain text (MASVS-STORAGE-1); `token-after-logout` is High.
5. Snapshots contain user data: keep them only under `qa-reports/` (git-ignored), never attach them to Jira.

## Imported captures (/qa-inspect)
HAR from Charles/Proxyman/Chrome DevTools: run `har_analyze.py` directly. A storage folder the QA exported manually: run `storage_analyze.py`.
