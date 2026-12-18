---
description: Explain the current task from the project plan, and each of its sub-tasks, in simple English with small examples
argument-hint: "[task or sub-task id, e.g. 1.2, PR 3 or 1.2.4] (empty = the current task)"
allowed-tools: Read, Glob, Grep, Bash(git branch:*), Bash(git status:*), Bash(git log:*)
---

# /explain-task

Explain one task from the project's plan so that someone new understands what it is, why it matters, and what each sub-task does.
This command only reads. Do not edit files, start the work, or run anything that changes state.

Asked for: **$ARGUMENTS** (empty means the current task)

## 1. Find the plan
- If the project's agent or contributor rules (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`) name a plan file, use that.
- Otherwise look in this order: `docs/PLAN.md`, `PLAN.md`, `ROADMAP.md`, `TODO.md`, `TASKS.md`, then any `*plan*.md`, `*roadmap*.md` or `*tasks*.md`. Skip `node_modules`, `vendor`, `.git` and build folders.
- If there is no plan, say so in one line, list where you looked, and stop.

## 2. Find the task
Use the first rule that gives an answer, and say in one line which rule you used:
1. The id or name in the arguments. Match loosely: "1.2", "PR 1.2", "task 1.2" and the task's title all count.
2. A status file (`STATUS.md`, `docs/STATUS.md`, `PROGRESS.md`): its "in progress" item, otherwise its "next" item.
3. The git branch name, if it holds a task id (for example, `p2/2.3-parser` means 2.3).
4. The first task in the plan with unfinished sub-tasks (unchecked `[ ]` boxes, or rows not marked done).

A **task** is the plan's unit of work (a PR, a story, a milestone item). Its **sub-tasks** are the items under it (table rows, checklist items, numbered steps). If the task has no sub-tasks, explain its steps instead.
If the arguments name a single sub-task, give one line about its parent task, then explain only that sub-task, in more depth.

## 3. Read just enough
- The task's whole entry in the plan, plus only the design or spec sections it points to.
- What is already done: checked boxes, and a quick look at whether the files the task names exist.
- The project's real names (modules, files, endpoints, commands), so that the examples are real.

## 4. Write the explanation
Use this shape. Aim for about one screen, plus 4 lines per sub-task.

```
## Task <id>: <name>  (<done> of <total> sub-tasks done)
**In one line:** <what this task builds, in everyday words>
**Why:** <the problem it solves or what it unlocks, 1 to 2 lines>
**Fits:** <previous task> -> **this task** -> <next task>
**Example:** <one small, concrete picture of the finished result: an input and what comes out, a command and its output, or a before and after>
**Words to know:** <only if needed: 2 to 4 terms, one plain line each>

### Sub-tasks
**<id> <name>** (<done | to do>)
- What: <one sentence>
- Why: <one sentence>
- Example: <a tiny, concrete example>
- Done when: <the plan's check, in plain words>

(repeat for every sub-task, in plan order)

**Watch out:** <1 to 3 traps the plan or design mentions, if any>
**Start here:** <the first sub-task not done yet, and the project's command for starting work if it has one>
```

## Writing rules
- **Simple English:** short sentences, everyday words, active voice. Explain a technical term in a few words the first time it appears, or leave it out.
- **Real examples:** take them from this project (its files, data, endpoints, commands), and keep each one small enough to read in one breath. Show code only when it is the clearest example, at most 5 lines.
- **Concise:** do not copy the plan word for word, skip background history, and do not list every possible risk.
- **True to the plan:** never add sub-tasks or change the scope. If the plan is unclear or looks wrong, say so in one line starting with "Unclear:".
- **Honest:** add "(my reading)" to anything you inferred that the plan does not say.
