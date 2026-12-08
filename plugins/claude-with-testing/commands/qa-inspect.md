---
description: Гаднаас авсан HAR (Charles/Proxyman/Chrome) эсвэл storage хавтсыг шинжилнэ
argument-hint: "--har <file.har> | --storage <dir> [--before <dir>] [--logout] [JIRA-KEY]"
---

Inspect app internals from `$ARGUMENTS` using the `app-internals` skill. Reply in Mongolian.

- `--har <file>`: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/har_analyze.py" <file>`; present totals, errors (grouped), slow and big calls, duplicate GETs, uncached static files, security findings.
- `--storage <dir>`: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/storage_analyze.py" <dir> [--before …] [--logout]`; present sizes, growth, HTTP cache, SQLite tables, findings.
- If a Jira key is given, save `network.json/md` or `storage.json/md` under `qa-reports/<KEY>/imported/` so `/qa-report` includes them.
All values are masked by the scripts; never print raw bodies, cookies, prefs or rows.
