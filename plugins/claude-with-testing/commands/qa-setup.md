---
description: QA орчныг шалгаж, апп-ын .qa/config.yaml тохиргоог Jira-тай хамт үүсгэнэ
argument-hint: "[jira-project-key]"
---

Set up claude-with-testing for this app repo. Reply in Mongolian.

1. Run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.sh"` and show a Mongolian table (Хэрэгсэл / Төлөв / Зөвлөмж). For MISSING/OLD give the install command; do not install anything yourself. A WARN for `rea-duplicate` must be explained (two REA servers will start).
2. Check the Jira connection with whichever Atlassian MCP tools this session has (the plugin's `atlassian` server, or the claude.ai Atlassian connector, which replaces it when both exist): accessible resources / current user, and report the access level (read-only vs write). If none is connected, tell the QA to run `/mcp`, choose `atlassian`, and sign in with their own account, then stop here. Read-only access → `/qa-report` will only save drafts.
3. If `.qa/config.yaml` exists, show it and ask whether to change anything. Otherwise create it following the `jira-qa` skill (`references/config-schema.md`): project key = `$ARGUMENTS` or ask; read a recent ticket's statuses; ask for qa/pass/fail statuses, appIds, artifact globs, TV device address; network/storage on by default.
4. Show the final YAML and write it only after the QA approves. Suggest adding `qa-reports/` to the app repo's `.gitignore`.
5. If network capture is enabled and the mitmproxy CA is not set up yet, walk through `skills/app-internals/references/proxy-setup.md`.
