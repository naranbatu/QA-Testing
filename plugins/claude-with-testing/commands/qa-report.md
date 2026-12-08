---
description: QA үр дүнг Jira-д comment, Bug, status болгон ноорог → батлалт → илгээх
argument-hint: "<JIRA-KEY>"
---

Report QA results for `$ARGUMENTS` to Jira using the `jira-qa` skill. Reply in Mongolian.

1. Read `qa-reports/<KEY>/summary.md`, `security.json`, and any `*/network.json`, `*/storage.json`. If nothing exists, tell the QA to run `/qa-run` first.
2. Prepare drafts (do not write yet):
   a. Result comment from `templates/comment.md`.
   b. One bug per distinct failure (product bugs only — not FLOW/environment) and per Critical/High security finding, from `templates/bug.md`, each with the duplicate-check result.
   c. Proposed transition (pass/fail rule from the skill) with the reason.
3. Show all drafts numbered and ask: бүгдийг илгээх / сонгосныг илгээх / засах / цуцлах.
4. Execute only the approved items, in order: create bugs → link to `<KEY>` → attach screenshots/masked log excerpts → post comment (with created bug keys filled in) → transition.
5. Show the result with links. On any Jira error, save the remaining drafts to `qa-reports/<KEY>/jira-draft.md` and say what was and wasn't written.
