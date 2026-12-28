---
description: Write the next numbered Architecture Decision Record and update the index
argument-hint: <short decision title, e.g. "Use Qdrant collection for the semantic cache">
---
Write an ADR for **$ARGUMENTS**.

1. Read `docs/adr/README.md` and list `docs/adr/`. The new number is the highest existing number plus one, four digits (`0004`).
2. Ask me (in one message) for anything you cannot find in the conversation, `docs/STATUS.md` or `docs/DESIGN.md`: the problem, the options we considered, the evidence (eval report, load test, cost, docs link), and what we chose.
3. Create `docs/adr/<NNNN>-<kebab-title>.md` from `docs/adr/0000-template.md`:
   - **Status:** `Proposed`, unless I said the decision is final (then `Accepted`)
   - **Context:** the forces in plain words, with numbers where we have them
   - **Decision:** one paragraph, active voice ("We use ...")
   - **Alternatives considered:** each with why not
   - **Consequences:** good, bad, and what we must now do (PRs, docs, config)
   - **Links:** DESIGN section, PLAN PR, deck page, evidence file
4. Add a row to the index table in `docs/adr/README.md`.
5. If it replaces an older ADR, set the old one's status to `Superseded by <NNNN>` (the only edit allowed to an accepted ADR).
6. Add a matching `D-NNN` decision in `docs/DECISIONS.md` that points to the ADR, and list the DESIGN.md sections that must change (a `contract-change` PR if they are frozen).
Show me the files. Do not commit.
