# Android / TV APK checks

| # | Check | How (REA capability → fallback) | Severity | MASVS |
|---|---|---|---|---|
| A1 | Release signed with debug certificate (`CN=Android Debug`) | inspect-apk-signature | Critical | RESILIENCE-2 |
| A2 | Only v1 (JAR) signature | inspect-apk-signature | Medium | RESILIENCE-2 |
| A3 | `android:debuggable="true"` | manifest | Critical (release) / Info (debug build) | RESILIENCE-2 |
| A4 | `usesCleartextTraffic="true"` or network_security_config `cleartextTrafficPermitted="true"` | manifest + `res/xml/*` | High | NETWORK-1 |
| A5 | network_security_config trusts `user` certs in release | `res/xml/*` | Medium | NETWORK-2 |
| A6 | Exported activity/service/receiver/provider without permission (`exported="true"` or intent-filter without `exported="false"`), excluding the launcher activity | manifest | High | PLATFORM-1 |
| A7 | `allowBackup="true"` without `dataExtractionRules`/`fullBackupContent` excludes | manifest | Medium | STORAGE-2 |
| A8 | Hard-coded secrets: AWS `AKIA…`, Google `AIza…` (outside google-services defaults), private keys, JWTs, `client_secret` | REA search over decompiled code + resources; also run `logcat_scan.py` rules on extracted strings | High (private key: Critical) | STORAGE-1 |
| A9 | TrustManager that accepts all certs / `HostnameVerifier` returning true / `onReceivedSslError` → `proceed()` | REA search: `checkServerTrusted`, `ALLOW_ALL_HOSTNAME_VERIFIER`, `proceed()` then decompile to confirm | Critical | NETWORK-1 |
| A10 | WebView `addJavascriptInterface` with `setJavaScriptEnabled(true)` | search + decompile | Medium | PLATFORM-2 |
| A11 | Hard-coded `http://` endpoints (non-localhost) | search strings | Medium | NETWORK-1 |
| A12 | Native `.so` missing PIE/NX/RELRO/stack protector | inspect-binary-hardening per ABI | Low | CODE-4 |
| A13 | `minSdkVersion` < 24 | manifest | Low | CODE-3 |
| A14 | No obfuscation (readable package/class names everywhere) | class list | Info | RESILIENCE-3 |
| A15 | Flutter: Dart snapshot present, report hash/version | Flutter inspection | Info | — |

Confirm every "search" hit by decompiling the method before reporting it — a string in a dead library path is lower confidence; say so in evidence.
