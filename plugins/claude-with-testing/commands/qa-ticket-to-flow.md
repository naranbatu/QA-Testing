---
description: Jira ticket-ийн acceptance criteria-аас Maestro flow-ууд үүсгэнэ
argument-hint: "<JIRA-KEY> [--platform android|ios|tv|all]"
---

Generate Maestro flows for `$ARGUMENTS`. Reply in Mongolian. Use the `jira-qa` skill to read the ticket and the `maestro-flows` skill to write flows.

1. Read `.qa/config.yaml` (if missing, tell the QA to run `/qa-setup`). Default platforms = all platforms in config.
2. Read the Jira ticket: summary, description, acceptance criteria, attachments/Figma links. Number AC as AC-1..n and show the list. If any AC is unclear, list your questions and wait.
3. For each AC × platform write `.maestro/<KEY>/<platform>/ac-<n>-<slug>.yaml` from the template; put shared steps in `.maestro/_shared/`.
4. If a device/simulator is connected (`adb devices`, `xcrun simctl list devices booted`), run `maestro hierarchy` on the relevant screen to confirm ids, and fix the flows.
5. Summarise: files created, selectors marked FRAGILE, missing test ids to request from developers. Nothing is written to Jira by this command.
