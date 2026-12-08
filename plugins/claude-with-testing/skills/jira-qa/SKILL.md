---
name: jira-qa
description: Use when a mobile QA task touches Jira — reading a ticket's acceptance criteria, setting up `.qa/config.yaml`, drafting and posting QA result comments, creating Bug tickets from failed Maestro runs or security findings, linking them, attaching evidence, or transitioning a ticket after testing. Enforces draft → QA approval → write.
---

# Jira for mobile QA

Jira is reached through an Atlassian MCP server: the plugin's own `atlassian` server, or — if the QA already has the claude.ai **Atlassian** connector — that connector (Claude Code then skips the plugin's duplicate server). Use whichever Atlassian tools are present; each QA signs in with their own account via `/mcp`. If the account only has read access, keep everything as drafts (see below). Reply in Mongolian; Jira text uses the Mongolian templates in `templates/`.

## Golden rule: nothing is written without approval
For every write — comment, create issue, link, attachment, transition:
1. Build the full draft (exact summary, description, labels, priority, target status).
2. Show it to the QA.
3. Ask with these choices: **бүгдийг илгээх / сонгосныг илгээх / засах / цуцлах**.
4. Write only what was approved, then report the resulting keys/links.
Approval covers only the drafts just shown; a new draft needs a new approval.

If the Jira call fails with a permission error, save the drafts to `qa-reports/<KEY>/jira-draft.md` and tell the QA.

## Config
`.qa/config.yaml` — schema and setup steps in `references/config-schema.md`. Status names are never hard-coded: use `jira.pass_status` / `jira.fail_status` and match them against the ticket's live transitions. No match → show the available transitions and ask.

## Reading a ticket
- Get summary, description, acceptance criteria (may be a section, checklist, or sub-tasks), attachments, linked Figma URLs, labels, components, fix version.
- Number the AC as AC-1..AC-n in the order written. Show the list to the QA before generating flows.

## Bugs
- Template: `templates/bug.md`. Summary format: `[<Platform>] <AC or area> — <what went wrong>` (max ~100 chars).
- Labels: config platform label (`Android` / `iOS` / `STB`) + `qa-auto`; security bugs also `security`.
- Priority: security Critical → Highest; crash/ANR or security High → High; else Medium. QA may override.
- Duplicate check before creating:
  `project = <PROJECT> AND issuetype = Bug AND statusCategory != Done AND summary ~ "<2-4 key words>" ORDER BY created DESC`
  If a likely duplicate exists, propose a comment on it instead of a new bug.
- After creation: link to the source ticket ("Relates"), attach screenshots and the masked log excerpt.

## Result comment
Template: `templates/comment.md` — platform × AC table, security summary, network/storage notes if collected, report folder path.

## Transition
- All AC PASS on all tested platforms **and** no security finding at or above `security.block_pass_on` → propose `pass_status`.
- Otherwise → propose `fail_status`, listing the blocking items.
- Platforms not tested must be stated explicitly in the comment ("Тестлээгүй: iOS").
