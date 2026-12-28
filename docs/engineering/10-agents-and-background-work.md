---
title: Agents and background work
product: core
release: 0.58.3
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

## Checking: a second model reads the result

A task with a verifier is read by a model from **another family** before its result is sent: a GPT model for a Claude lead, Claude for a GPT lead (Opus for high-stakes work, the mid tier otherwise). If the server refuses one checker, the other is used; a check that had to run on the same family is labelled; a result that could not be checked opens with `UNVERIFIED` and the reason. High-stakes tasks get two rounds. The checker skips claims the matter's research ledger already settled, re-reads only what changed after a fix, and returns exact `REPLACE` corrections that are applied in code when the rounds run out. A blank must be searched for before it stays blank.

## Research that builds on itself (0.57.2, 0.57.3)

| Part | What it is |
|---|---|
| **Research trail** | Every search and page read (`google_search`, `search_web`, `web_read`, `cite_fetch`) with its task and matter, kept 400 days. For a Google search only the query and the card number are kept |
| **Research ledger** | Per matter: each research question as **settled** (the answer in PROCURATOR's words, its sources, a recheck date), **open**, or a **dead end** (the routes tried). Tasks fill it through `work_note` and `work_finish`; every session on the matter starts with it |
| **Search guard** | Before a search runs, its citations (statutes, rules, bills, cases, dockets, firms) are matched to the ledger. A settled question not due for recheck returns the ledger entry instead of searching; a dead-end route is refused; a fourth search on one question in a task waits for a note. `recheck` with a reason overrides, and shows in the trail |
| **Sources by citation** | `cite_fetch` reads a case (CourtListener), a federal regulation (eCFR) or a U.S. Code section by its citation and keeps the text 180 days |

The gateway's own `web_search` is denied and replaced by `search_web`, which runs behind the same guard. A follow-up on a matter whose last task finished within 14 days **continues** that task with its findings and its agent, and a short question the ledger answers stays in chat.

## Handing research to another AI, and taking it back (0.57.2)

`/handover` builds a pack from a task, a matter or a day of chat research: the request, what is settled, open and tried, the findings, the trail, the sources with the page text PROCURATOR kept, the report and the verifier's notes. Claude, ChatGPT or Codex open it through the [remote connector](13-remote-mcp-connector.md). Work they send back is stored as **outside work**, labelled with the app, never acted on; its findings join the ledger as *outside, not yet checked* and never settle a question or stop a search by themselves. Health work, Google's answers and approval codes never go into a pack. Off by default; each app gets only the permissions the owner grants. **Tested**; not yet run live with the apps.

## Heavy research waits for the owner (0.58.0)

Research whose estimate is $2 or more (`/heavy limit`, $0.50 to $25) stops before any model runs, as a task waiting for the owner. `heavy.py` makes the estimate and `heavy.mjs` asks the question.
- **`/handover prep ID`.** A collector on the cheapest model (at most $0.40) gathers the owner's records into one pack, with a work order for the owner's own ChatGPT, Claude or Codex plan. The collector does not answer, browse, draft or send.
- **The return.** When the work comes back, code checks that every cited record exists in the pack and every quoted passage is in its record. A finish run on a mid-tier model of the other family (at most $0.75) then writes the answer.
- **`/job ID run`** runs it here with its full setup and verifier. **`/jobcancel ID`** drops it.
- **Matters.** A task finds its matter from a name in the matter's own words, and `/job ID matter NAME` links one afterwards. Task words ("onboarding", "profile", "update") never pick a matter.

## Keeping the token bill down (0.58.1, 0.58.2)

- **One reply's limit.** After 12 model calls (or $0.30) the reply's tools are withdrawn and it answers with what is done; at 24 (or $0.60) it is stopped and the owner is told (`/budget`).
- **Effort.** A background task's lead and helpers run at medium effort at most. "Research this" in the request lifts the limit (`agent_tune.py`, `RESEARCH_RE`).
- **Browser steps on the step worker.** Routine browser steps run on the cheaper step worker, not the chat's model.
- **Prompt cache.** Claude models keep a 5-minute prompt cache: background calls come seconds apart, and the 1-hour cache's writes cost twice the input price. `/meter cache` shows cache reads, writes and uncached input per model and per kind of work.
- **The activity record** is written by the server from the tools that ran, not by a model turn.

## A read longer than one reply (0.59.9, 0.59.15)

One model call holds a limited amount. Three layers keep a long review alive:

1. **Room for the next reply.** When a reply ends and the gateway's copy of the conversation is over about 36,000 tokens (without the system prompt), PROCURATOR asks the gateway to shorten it a few seconds later (`sessions.compact`; the last 12,000 tokens stay as they are). Without it the copy grows unseen on a provider that shortens on its own side, and the next model after `/ai` gets it whole. Do not use the gateway's own `compaction.maxActiveTranscriptBytes` for this: on Claude and on OpenAI's API its copy holds the whole system prompt, so the limit is reached on every message.
2. **Parts** (`web-plugin/readon.mjs`). At the reading limit (`economy.mjs`) a reply writes up what it has and ends with "Reading on: …". The next part starts by itself after five seconds, with the owner's request and what is left; the last part writes the complete answer. Up to 8 parts or about $2 for one request. The owner's own message drops a part that has not started.
3. **Once more.** A reply that still fails with P-CTX-1 or P-CTX-2 and had only read is done again once, after `sessions.compact`. A reply that had acted is never repeated.

## When a provider runs out of credit (0.57.3)

The gateway's billing wording is recognised at the first refusal, which ends the retries. The owner gets one message naming the account. Tasks move to another provider's models where one is set up; a task with no other provider waits for credit (8 tries, 15.5 minutes apart) instead of running empty sessions; health tasks wait. Gemini closes the fallback lists when its key is on the gateway.

## Models

**A new model (0.59.17).** The list is one file, `integrations/web-plugin/model-catalog.json`. `bin/latest-models-config-update.py` moves a server's choices to the newest release of each model, once. Claude 5.6 refuses requests that 5.5 took (a forced tool, thinking switched off, sampling settings, an edited history), so direct calls go through `integrations/web/claude_api.py`, which shapes them, and every new Claude has the one before it behind it: in the chat (first fallback), in background tasks (`stepBack` in `agents.mjs`) and in direct calls. Before adding a model, run the gateway against a stand-in that enforces the maker's migration guide.

The chat and each agent choose from the models whose keys are on the server (`/ai`): Claude Opus, Sonnet and Haiku, and GPT models when an OpenAI key is added. Haiku 5.5 (0.57.5) is the cheapest and fastest, suited to quick one-step requests; long multi-step work does better on Sonnet. `bin/chat-default-config-update.py` (0.58.2) makes Haiku the chat's default at medium effort, with Terra as its fallback. The meter prices each call, including the higher rate for a prompt over 100,000 tokens. Routine browser steps can run on a cheaper model than the chat (`/webspeed`).

## Matters

A matter keeps a fact sheet for one ongoing affair: facts with their sources, deadlines, related tasks and calls. Deadline dates are computed by the server from a rule you give (`/matter NAME deadline LABEL = YYYY-MM-DD + 30 days`), never by the model. A deadline stays unverified until its rule is sourced.

## Answer quality

`/weak T-12 what was wrong` turns a weak answer into a test case; `/grade T-12` grades an answer; `/answerbench` runs the saved cases. Human grading outranks the automatic judge when the two disagree.

## Task packets

Long, multi-step work written as Markdown files (a goal, a "done when", steps or journals, a cadence and a budget) runs as a packet. Packets end to end, and the Composer that helps write them, are **Not proven**. See [Task packets](18-task-packets.md).
