# claude-with-testing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Claude Code plugin (distributed through a Git marketplace) that lets mobile QA turn Jira tickets into Maestro flows, run them on Android / iOS simulator / TV-STB, run static + runtime security checks (REA for APK), and report back to Jira only after QA approval.

**Architecture:** Marketplace repo `naranbatu/QA-Testing` holding one plugin. Behaviour lives in Markdown (commands, skills, one subagent). Deterministic checks live in small stdlib-only Python scripts with unit tests. Jira = Atlassian remote MCP (OAuth per QA); REA = `npx rea-agents@7.0.0 mcp`.

**Tech Stack:** Claude Code plugin format, Python 3 stdlib (`re`, `json`, `plistlib`, `zipfile`, `unittest`), bash, Maestro CLI, adb, xcrun/otool/codesign.

**Spec:** `docs/superpowers/specs/2026-12-08-claude-with-testing-design.md`

## Global Constraints

- Plugin name `claude-with-testing`; marketplace name `qa-testing`; version `0.1.0`.
- REA pinned: `rea-agents@7.0.0`. Never run `rea setup` from the plugin.
- Node floor for REA: 22.x ≥ 22.23.4, 24.x ≥ 24.22.1, or ≥ 26.12.1. Java ≥ 17.
- Scripts: Python 3 stdlib only, run with `python3 -I`. No network calls.
- Every Jira write (comment, create, transition, link, attach) requires explicit QA approval of the shown draft.
- Secrets/PII are masked: first 4 chars + `****`. Raw logs never go to Jira.
- All QA-facing output (reports, Jira templates, README, command replies) in Mongolian; skill/agent instructions in English.
- Status names never hard-coded: read from `.qa/config.yaml` and the ticket's live transitions.
- Spec deviation (intentional): spec names `logcat-scan.sh` / `ios-static.sh`; implemented as `logcat_scan.py` / `ios_static.py` (Luhn, plist parsing, JSON are cleaner in Python).

---

### Task 1: Marketplace + plugin manifest + MCP config

**Files:**
- Create: `.claude-plugin/marketplace.json`
- Create: `plugins/claude-with-testing/.claude-plugin/plugin.json`
- Create: `plugins/claude-with-testing/.mcp.json`
- Create: `.gitignore`

**Interfaces:** Produces plugin root `plugins/claude-with-testing` (referred to below as `$P`), install id `claude-with-testing@qa-testing`, MCP servers `atlassian` and `rea`.

- [ ] Step 1: Run `claude plugin validate .` → expect failure (no manifest).
- [ ] Step 2: Write files:

`.claude-plugin/marketplace.json`
```json
{
  "name": "qa-testing",
  "owner": { "name": "naranbatu" },
  "metadata": { "description": "Mobile QA tools for Claude Code", "version": "0.1.0" },
  "plugins": [
    {
      "name": "claude-with-testing",
      "source": "./plugins/claude-with-testing",
      "description": "Mobile QA: Jira → Maestro flows, Android/iOS/TV runs, REA security checks, Jira reporting",
      "version": "0.1.0"
    }
  ]
}
```

`$P/.claude-plugin/plugin.json`
```json
{
  "name": "claude-with-testing",
  "version": "0.1.0",
  "description": "Mobile QA: Jira ticket → Maestro flow, Android/iOS/TV runs, REA-based security checks, approved Jira reporting",
  "author": { "name": "naranbatu" },
  "repository": "https://github.com/naranbatu/QA-Testing",
  "license": "MIT",
  "keywords": ["qa", "maestro", "jira", "mobile", "security", "android", "ios", "android-tv"]
}
```

`$P/.mcp.json`
```json
{
  "mcpServers": {
    "atlassian": { "type": "http", "url": "https://mcp.atlassian.com/v1/mcp" },
    "rea": { "command": "npx", "args": ["-y", "rea-agents@7.0.0", "mcp"] }
  }
}
```

`.gitignore`: `__pycache__/`, `.DS_Store`, `qa-reports/`.

- [ ] Step 3: `claude plugin validate .` and `claude plugin validate plugins/claude-with-testing` → PASS.
- [ ] Step 4: Commit `feat: scaffold qa-testing marketplace and plugin manifest`.

### Task 2: Secret/PII scanner (`secret_rules.py`, `logcat_scan.py`)

**Files:**
- Create: `$P/scripts/secret_rules.py`, `$P/scripts/logcat_scan.py`
- Test: `$P/scripts/tests/test_logcat_scan.py`

**Interfaces (Produces):**
- `secret_rules.RULES: list[Rule]`, `Rule = (id: str, severity: str, kind: "secret"|"pii", pattern: re.Pattern, validator: Callable[[str], bool] | None)`
- `secret_rules.mask(value: str) -> str` → `value[:4] + "****"`
- `secret_rules.luhn_ok(digits: str) -> bool`
- `secret_rules.scan_text(text: str, kinds: set[str] = {"secret","pii"}) -> list[dict]`; dict keys `rule, severity, line_no, masked_sample`; overlapping spans keep the earlier rule in RULES order.
- CLI: `python3 -I $P/scripts/logcat_scan.py [FILE]` (stdin if omitted) → JSON array on stdout, exit 0; unreadable file → stderr message, exit 2.

Rule order/severity: private-key (critical, secret), jwt (high, secret), bearer-token (high, secret), aws-access-key (high, secret), google-api-key (high, secret), password (high, pii), otp (high, pii), card-number (high, pii, Luhn + 13–19 digits + not all same digit), email (medium, pii), mn-phone (medium, pii, `(?<!\d)(?:\+?976[ -]?)?[6-9]\d{7}(?!\d)`).

- [ ] Step 1: Write tests: JWT line → `jwt` high masked `eyJh****`; `Authorization: Bearer abcdefghijklmnop123` → `bearer-token`; `4111 1111 1111 1111` → card; `4111 1111 1111 1112` → no card; `utas: 99112233` → mn-phone; email; `-----BEGIN RSA PRIVATE KEY-----` → critical; line numbers 1-based; CLI on fixture file returns JSON with ≥1 finding; missing file → exit 2; `kinds={"secret"}` excludes email.
- [ ] Step 2: `python3 -m unittest discover -s $P/scripts/tests -v` → FAIL (import error).
- [ ] Step 3: Implement.
- [ ] Step 4: Re-run → PASS.
- [ ] Step 5: Commit `feat: add log secret/PII scanner`.

### Task 3: iOS static checker (`ios_static.py`)

**Files:**
- Create: `$P/scripts/ios_static.py`
- Test: `$P/scripts/tests/test_ios_static.py`

**Interfaces:**
- Consumes: `secret_rules.scan_text(..., kinds={"secret"})`.
- Produces CLI: `python3 -I $P/scripts/ios_static.py <path.ipa|path.app> [--entitlements FILE]` → JSON `{target, bundle_id, version, findings:[{id, severity, title, evidence, masvs}], skipped:[{check, reason}]}`; exit 0; bad input → exit 2.
- Checks: `get-task-allow` (critical, MASVS-RESILIENCE), `ats-arbitrary-loads` (high, MASVS-NETWORK), `ats-insecure-exception` (medium, per domain), `dev-provisioning-profile` (medium), `hardcoded-secret` (rule severity, evidence = relative file path + masked sample, MASVS-STORAGE), `no-pie` / `no-stack-canary` / `no-arc` (low, MASVS-CODE, via `otool`; skipped if otool or binary missing).
- Entitlements source order: `--entitlements` file → `codesign -d --entitlements :- <app>` → `embedded.mobileprovision` `Entitlements`.
- IPA extraction rejects members with absolute paths or `..`.

- [ ] Step 1: Tests build a fake `.app` in a temp dir with `plistlib`: ATS arbitrary loads + insecure exception domain, entitlements file with `get-task-allow`, a `config.json` holding an `AKIA…` key; assert ids/severities; zip it into `Payload/X.app` as `.ipa` and assert same result; zip with `../evil` member → exit 2; missing binary → `skipped` contains hardening.
- [ ] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → PASS.
- [ ] Step 5: Commit `feat: add iOS static security checker`.

### Task 4: Environment doctor (`doctor.sh`)

**Files:**
- Create: `$P/scripts/doctor.sh`
- Test: `$P/scripts/tests/test_doctor.py`

**Interfaces:** `bash $P/scripts/doctor.sh` prints one line per check `STATUS|tool|found|hint` where STATUS ∈ `OK|MISSING|OLD|WARN|SKIP`, then `SUMMARY|ok=N|problems=M`; always exit 0.

Checks: maestro, java (≥17; "Unable to locate" = MISSING), adb, xcrun (SKIP on non-Darwin), node (REA floor), npx, python3, jadx (optional: WARN when missing), duplicate rea (WARN if `$HOME/.claude.json` `mcpServers` has `rea`).

- [ ] Step 1: Tests run doctor with `PATH=<tmp stubs>:/usr/bin:/bin`, `HOME=<tmp>`: stub `node` printing `v24.20.0` → `OLD|node`; stub `v24.22.1` → `OK|node`; `v26.12.1` → OK; `v20.1.0` → OLD; no maestro → `MISSING|maestro`; `$HOME/.claude.json` with `{"mcpServers":{"rea":{}}}` → `WARN|rea-duplicate`; last line starts with `SUMMARY|`.
- [ ] Step 2: FAIL. Step 3: Implement. Step 4: PASS.
- [ ] Step 5: Commit `feat: add QA environment doctor`.

### Task 5: Skills

**Files:**
- `$P/skills/maestro-flows/SKILL.md`, `references/selectors.md`, `references/tv-dpad.md`, `references/flow-template.yaml`
- `$P/skills/jira-qa/SKILL.md`, `templates/bug.md`, `templates/comment.md`, `references/config-schema.md`
- `$P/skills/mobile-security/SKILL.md`, `references/android-checks.md`, `references/ios-checks.md`, `references/severity.md`

Required content (acceptance checklist, from spec §4–§6):
- maestro-flows: file layout `.maestro/<KEY>/<platform>/ac-<n>-<slug>.yaml`, `_shared/` + `runFlow`, tags `[<KEY>, AC-<n>, <platform>]`, selector priority id → text → coordinates (`# FRAGILE`), never invent AC, `maestro hierarchy` to confirm ids, TV: no `tapOn`, `pressKey: Remote Dpad Up|Down|Left|Right|Center`, `Back`, `adb connect`, iOS simulator only; run command `maestro test --format junit --output … --test-output-dir …`; classify failures as product bug vs flow problem.
- jira-qa: `.qa/config.yaml` schema; draft → show → approve (all / selected / edit / cancel) → write; duplicate-check JQL; link "Relates"; transitions picked from live list, ask if no match; pass blocked when security ≥ `block_pass_on`; fallback `qa-reports/<KEY>/jira-draft.md` on permission errors; Mongolian templates.
- mobile-security: authorization rule; REA tool map for each Android check; iOS via `ios_static.py`; runtime via `logcat_scan.py`; masking; output `security.md` + `security.json` schema; severity policy.

- [ ] Step 1: Write files. Step 2: `claude plugin validate plugins/claude-with-testing` → PASS. Step 3: Commit `feat: add maestro, jira and security skills`.

### Task 6: Commands + agent

**Files:** `$P/commands/qa-setup.md`, `qa-ticket-to-flow.md`, `qa-run.md`, `qa-security.md`, `qa-report.md`; `$P/agents/mobile-security-auditor.md`.

Each command: frontmatter `description`, `argument-hint`; body follows spec §5 and points to the matching skill; scripts referenced as `${CLAUDE_PLUGIN_ROOT}/scripts/…`. Agent: frontmatter `name`, `description`; runs §6 end-to-end and writes reports, never writes to Jira.

- [ ] Step 1: Write files. Step 2: validate → PASS. Step 3: Commit `feat: add QA slash commands and security auditor agent`.

### Task 7: README, final verification, push

- [ ] Step 1: `README.md` (Mongolian): what it does, prerequisites + install commands, `/plugin marketplace add naranbatu/QA-Testing`, `/plugin install claude-with-testing@qa-testing`, `/mcp` Atlassian login, `.qa/config.yaml` example, command walkthrough, safety rules, troubleshooting (Node floor, duplicate rea, JADX).
- [ ] Step 2: `claude plugin validate --strict .` and plugin path; `python3 -m unittest discover -s plugins/claude-with-testing/scripts/tests -v` → all PASS.
- [ ] Step 3: Commit `docs: add QA README`; `git push -u origin main`.

### Task 8 (addendum, spec §10): `har_analyze.py`
CLI `python3 -I har_analyze.py <file.har> [--slow-ms 2000] [--big-bytes 1048576]` → JSON `{summary:{requests, hosts:{host:n}, errors, duplicates}, slow[], errors[], duplicates[], cache_missing[], findings[{id,severity,title,evidence,masvs}]}`; exit 2 on unreadable/invalid HAR. Tests with a synthetic HAR: http request → `cleartext-request` high; `?access_token=` → `token-in-url` high masked; body JWT → `secret-in-body`; 500 → errors; same GET ×3 → duplicates; `.png` 200 without cache headers → cache_missing; cookie without Secure → `insecure-cookie` medium.

### Task 9 (addendum): `storage_snapshot.sh` + `storage_analyze.py`
- `storage_snapshot.sh android|ios <appId> <out_dir> [device]` → writes `<out_dir>/` tree; prints `SKIP|reason` and exit 0 when not debuggable / no container.
- `storage_analyze.py <dir> [--before <dir>] [--logout]` → JSON `{sizes:{area:bytes}, largest[], diff:{added[],grown[]}, sqlite[{file,tables:{name:rows}}], http_cache[], findings[]}`; with `--logout` any secret finding becomes `token-after-logout` high.
- Tests: synthetic tree with shared_prefs XML holding a JWT, sqlite db with email column, before/after dirs, logout flag.

### Task 10 (addendum): `app-internals` skill, `/qa-inspect` command, `/qa-run` network/storage wiring, doctor mitmdump check (done in Task 4).
