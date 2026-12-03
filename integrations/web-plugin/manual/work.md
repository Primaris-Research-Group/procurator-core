---
id: work
title: Background tasks, agents, quality checks and matters
audience: both
status: proven
keywords: [background task, job, jobs, task id, long task, research, report, agent, agents, verifier, routing, here:, matter, deadline, fact sheet, weak answer, grade, jobs, job]
commands: [/jobs, /job, /jobcancel, /routing, /agents, /agent, /agentonce, /agentdefault, /matters, /matter, /weak, /grade, /answerbench, /mcprun, /activity]
tools: [work_start, work_status, work_get, work_note, work_finish, work_wait, work_suggest_agent, agents_info, matter_get, matter_save, date_calc]
since: 0.30.0
---
## What it does
Work that needs several sources, long documents or careful checking runs as a **background task** (ids like `T-12`) while the chat stays free. Each task runs under one of twelve agents: General, Coding, Deep research, Browser workflow, Medical, Health records, Legal, Financial analysis, Phone call workflow, Correspondence, Document analyst, Verifier.

## How to use it
- Ask normally; big requests start a task by themselves and the chat tells you the id. Start a message with `here:` to keep it in the chat. `/routing off` turns this off; `/routing auto` back on.
- `/jobs` lists tasks (and who holds each browser); `/job T-12` shows progress and the result; `/job T-12 full` the whole result; `/jobcancel T-12` stops it (notes are kept).
- Change a task: `/job T-12 agent|model|effort|helpers|verifier|budget|tools VALUE`; `/job T-12 auto` resets.
- Agents: `/agents`, `/agent legal`, `/agentonce NAME` (next request only), `/agentdefault MATTER NAME`.
- Missing facts do not stop a task: it delivers with marked `[blanks]`. A task that must stop says why.
- **Matters** keep a fact sheet with sources and deadlines: `/matters`, `/matter NAME`, `/matter NAME deadline LABEL = YYYY-MM-DD + 30 days`. Deadline dates are computed by the server, never by the model.
- Quality: `/weak T-12 what was wrong` turns a weak answer into a test case; `/grade T-12` grades an answer; `/answerbench` runs the cases.
- `/mcprun ID` starts a task that Claude Desktop or ChatGPT queued through the remote connector.
- `/activity` shows what was done and what is planned.

## Status
- Proven: background tasks with results, restart resume (live gate passed, three tasks).
- Tested: agents and their tuning, verifier passes, matters and deadlines, `/weak` and `/grade`.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "Started T-12" and nothing more | It is working | `/job T-12`; results arrive by themselves |
| A task waits for a browser | Another task holds that machine | `/jobs`; wait or `/jobcancel` the other |
| "work_finish blocked" | The task needs you for something | Read the reason in `/job T-12` and answer |
| Too slow or too costly | Effort or model is high | `/job T-12 effort medium` or `/effort jobs medium` |

## Limits
At most 3 tasks at once on the standard 8 GB server; each can split into up to 4 helpers.
