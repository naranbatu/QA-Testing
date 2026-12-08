---
description: APK/IPA build-ийн аюулгүй байдлын static шалгалт (REA) + runtime үр дүнг нэгтгэнэ
argument-hint: "<path.apk|path.ipa|JIRA-KEY>"
---

Run the security check for `$ARGUMENTS` with the `mobile-security-auditor` agent. Reply in Mongolian.

1. Resolve the target: a file path, or for a Jira key the artifact globs in `.qa/config.yaml` (ask if several match). Determine `<KEY>` (ask if only a file was given; use `adhoc-<date>` if there is none).
2. Delegate to the `mobile-security-auditor` agent with: artifact path(s), platform, expected appId from config, build type if known, and `qa-reports/<KEY>/` as the output folder. It also merges findings from existing `device.log`, `network.json`, `storage.json` under that folder.
3. When it returns, show the counts by severity, the Critical/High table, and the "Шалгагдаагүй" list from `security.md`. Do not write to Jira here; suggest `/qa-report <KEY>`.
