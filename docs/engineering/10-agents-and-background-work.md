---
title: Agents and background work
product: core
release: 0.56.1
status: tested
audience: engineer
---
# Agents and background work

Work that needs several sources, long documents or careful checking runs as a **background task** while the chat stays free. Background tasks with results, and their resumption after a restart, are **Proven** (the work engine's live gate passed with three tasks at once). The agents that run them, their tuning and the verifier passes are **Tested**.

## Tasks

- A large request becomes a task with an id (`T-12`) by itself; start a message with `here:` to keep it in the chat.
- `/jobs` lists tasks and who holds each browser; `/job T-12` shows progress and the result; `/jobcancel T-12` stops it and keeps its notes.
- Several tasks run at once within the server's capacity. A task that needs a browser waits for it; a task that needs you ends with **needs you** and says what.
- Missing facts do not stop a task: it delivers with marked `[blanks]` and one short list of what it needs.
- A task survives a restart of the gateway or the broker and continues in the next process.
- Each task has a **budget**. A task that reaches it stops at the next boundary and asks.

## Agents

Each task runs under one agent. Twelve ship with this release: General, Coding, Deep research, Browser workflow, Medical, Health records, Legal, Financial analysis, Phone call workflow, Correspondence, Document analyst and Verifier. Each one's rules, connectors and models are on [Built-in agents](../../integrations/web/agents/builtin/).

An agent file (schema 1) says:

| Field | What it decides |
|---|---|
| `use_for`, `not_for`, `rules` | What the agent takes on, and what it never does |
| `select` | Which task kinds and words pick it; **selection runs in code**, not by asking the model |
| `lead`, `helpers`, `verifier` | The lead's model and effort; up to N helpers (read tools only); a verifier on another model family that checks each statement against its source |
| `tools.connectors` | Which connectors it may use and at what level (`read`, `draft`, …). The connector gate refuses everything else |
| `privacy` | Whether health data is allowed; memory on or off; which machines |
| `limits` | Budget per task and the number of legs |
| `tuning` | The range the tuner may move effort, helpers and budget within |
| `model_notes` | A short line per provider family (Anthropic, OpenAI, Google) |

**Rules enforced around every agent**

- Helpers get only the read-class subset of the lead's tools. The verifier gets read tools only and no outbound tool. Neither inherits an approval, and neither can start a task.
- A helper's or verifier's report passes the injection screen and is fenced before the lead reads it: reports are data.
- If an agent's privacy flag is set, or a task touches a health connector or health-labeled data, **every role must run on an Anthropic model**. This is checked at save, at selection, at override and when each leg starts; a model that cannot be set stops the leg.
- A work session whose setup cannot be loaded does not start (fail closed).
- An agent's instructions are your instructions to its sessions. They cannot change approvals, permissions, credentials or the limits in code.

Agents are enforced in PROCURATOR's own plugins and broker rather than as separate gateway agents, so that adding or editing one needs no gateway restart and every task shares one store of memory, tasks and approvals.

You can write your own agents: [Custom agents](15-custom-agents.md).

## Matters

A matter keeps a fact sheet for one ongoing affair: facts with their sources, deadlines, related tasks and calls. Deadline dates are computed by the server from a rule you give (`/matter NAME deadline LABEL = YYYY-MM-DD + 30 days`), never by the model. A deadline stays unverified until its rule is sourced.

## Answer quality

`/weak T-12 what was wrong` turns a weak answer into a test case; `/grade T-12` grades an answer; `/answerbench` runs the saved cases. Human grading outranks the automatic judge when the two disagree.

## Task packets

Long, multi-step work written as Markdown files (a goal, a "done when", steps or journals, a cadence and a budget) runs as a packet. Packets end to end, and the Composer that helps write them, are **Not proven**. See [Task packets](18-task-packets.md).
