---
name: maestro-flows
description: Use when writing, fixing or running Maestro UI test flows for the QA team's Android, iOS (simulator) or TV/STB apps — turning Jira acceptance criteria into `.maestro/<KEY>/<platform>/*.yaml`, choosing selectors, driving Android TV / set-top boxes with the D-pad, running flows with JUnit output, and deciding whether a failure is a product bug or a broken flow.
---

# Maestro flows for mobile QA

Reply to the QA engineer in Mongolian. Keep YAML keys and Maestro commands in English.

## Inputs
- `.qa/config.yaml` in the app repo (schema: `jira-qa` skill, `references/config-schema.md`). It gives `appId`, device and input mode per platform.
- A Jira ticket key (`ANI-123`) or an explicit list of acceptance criteria (AC).

## Layout
```
.maestro/
  _shared/            login.yaml, skip-onboarding.yaml, ... (called with runFlow)
  <KEY>/android/ac-<n>-<slug>.yaml
  <KEY>/ios/ac-<n>-<slug>.yaml
  <KEY>/tv/ac-<n>-<slug>.yaml
```
One acceptance criterion → one flow per platform. Start from `references/flow-template.yaml`.

## Rules
1. Every flow has `appId` from config and `tags: [<KEY>, AC-<n>, <platform>]`.
2. Never invent behaviour. If an AC is vague (no expected result, unknown screen), ask the QA before writing the flow and list the open questions.
3. Repeated steps (login, onboarding, permission dialogs) go in `_shared/` and are called with `runFlow`. Credentials come from env (`${QA_USER}`, `${QA_PASS}`), never hard-coded.
4. Selector priority — see `references/selectors.md`: `id` → visible text → `point` coordinates. A flow that uses `point` gets a `# FRAGILE: <why>` comment and is flagged in the run summary.
5. If a device/simulator is connected, confirm ids with `maestro hierarchy` before finalizing; fix flows to match real ids.
6. Assert outcomes, not just actions: each flow ends with at least one `assertVisible` / `assertNotVisible` that proves the AC.
7. Use `extendedWaitUntil` for network-loaded content instead of fixed `waitForAnimationToEnd` chains.
8. To assert that an error does **not** appear, first give it time to appear, then assert:
   ```yaml
   - extendedWaitUntil:
       visible: "Ачаалж чадсангүй"
       timeout: 10000
       optional: true
   - assertNotVisible: "Ачаалж чадсангүй"
   ```
   (`extendedWaitUntil: notVisible` passes immediately, before the content has even loaded.)
9. Flows that need a logged-in account: tag `needs-account`, credentials only via `${QA_USER}` / `${QA_PASS}`. Without an account, run `--exclude-tags needs-account`, and where it makes sense add a guest variant of the AC (e.g. "guest sees no badge") — reported separately, never as the original AC.
10. Onboarding/welcome carousels: loop with `repeat: while: visible: { id: … }` instead of a fixed number of taps.

## Platforms
- **Android:** emulator or USB device via adb.
- **iOS:** simulator only (`xcrun simctl list devices booted`). Real iOS devices are out of scope.
- **TV / STB:** read `references/tv-dpad.md`. No `tapOn` — navigate with `pressKey: Remote Dpad …` and assert focus/visibility. Connect first: `adb connect <device from config>`.

## Running
```bash
maestro --device <id> test .maestro/<KEY>/<platform> \
  --format junit --output qa-reports/<KEY>/<platform>/junit.xml \
  --test-output-dir qa-reports/<KEY>/<platform>/artifacts
```
Pass env with `-e QA_USER=… -e QA_PASS=…` (ask the QA; do not write them to files).

## Classifying failures
| Symptom | Class | Action |
|---|---|---|
| Element id/text not found, but screenshot shows the right screen | flow problem | fix flow, re-run; not a bug |
| Wrong screen, wrong data, error dialog, missing feature | product bug | bug draft (jira-qa) |
| App crash / ANR (`FATAL EXCEPTION`, `ANR in`) in logcat | product bug, severity High | bug draft with log excerpt (masked) |
| Device offline, install failed | environment | report to QA, no bug |

Always open the failure screenshot before classifying.
