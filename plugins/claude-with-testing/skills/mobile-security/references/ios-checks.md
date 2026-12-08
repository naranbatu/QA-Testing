# iOS IPA checks (`ios_static.py`)

| id | Meaning | Severity | MASVS |
|---|---|---|---|
| get-task-allow | Debugger can attach — development build | Critical (release) / Info (debug build) | RESILIENCE-2 |
| ats-arbitrary-loads | ATS disabled globally, HTTP allowed everywhere | High | NETWORK-1 |
| ats-insecure-exception | HTTP allowed for a specific domain | Medium | NETWORK-1 |
| dev-provisioning-profile | Signed with a development profile | Medium (release) / Info (debug) | RESILIENCE-1 |
| hardcoded-secret | Key/token found in binary or bundled files (masked) | rule severity | STORAGE-1 |
| no-pie / no-stack-canary / no-arc | Binary hardening missing | Low | CODE-4 |

`skipped` entries (no entitlements, no otool, no binary) go to "Шалгагдаагүй".
