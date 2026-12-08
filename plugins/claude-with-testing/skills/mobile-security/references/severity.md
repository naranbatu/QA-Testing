# Severity policy

| Severity | Examples | Jira |
|---|---|---|
| Critical | TLS validation disabled, private key in build, release build debuggable / debug-signed | Bug draft (Highest), blocks pass |
| High | Cleartext traffic, exported components, hard-coded API secrets, token/password/card in logs or storage, token in URL | Bug draft (High), blocks pass when `block_pass_on` ≤ high |
| Medium | allowBackup, v1-only signature, WebView JS bridge, HTTP endpoint, email/phone in logs, cookies without Secure/HttpOnly | In result comment |
| Low | Binary hardening, old minSdk | Report only |
| Info | Obfuscation, debug flags on a declared debug build | Report only |

One bug per distinct issue (not per occurrence). Each bug: evidence (masked), MASVS id, a concrete fix for developers.
