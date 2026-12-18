@AGENTS.md

<!-- AGENTS.md is the single source of truth for every coding agent. Claude Code reads CLAUDE.md, so this file only imports it. Never put rules here that are not also in AGENTS.md; change AGENTS.md instead. -->

## Claude Code only
- Use plan mode first for any task that touches the riskiest modules named in AGENTS.md §3 (rule 13), every AI/LLM feature (AGENTS.md §3c) and any change to eval gates or baselines (AGENTS.md §3d).
- If AGENTS.md and anything else disagree, AGENTS.md wins.
