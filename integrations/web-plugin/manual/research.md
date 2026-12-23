---
id: research
title: Research reuse: settled questions are not searched again
audience: both
status: tested
keywords: [research, repeated research, repeat, again, ledger, research ledger, settled, dead end, trail, search history, searches, tokens, cost, follow-up, continue task, citation, case law, statute, cite, courtlistener, ecfr, u.s. code]
commands: [/research]
tools: [google_search, cite_fetch, web_read, work_note, work_finish]
since: 0.57.2
---
PROCURATOR keeps what its research found, so the next task on the same matter builds on it instead of searching it again.

## The three parts
- **Research trail.** Every search and page read (Google search, the gateway's web search, `web_read`, `cite_fetch`) is kept 400 days with its task and matter. For a Google search only the query and the card number are kept: Google's answer stays on its card, which is deleted after 30 days. Dashboard › Searches › **Trail**.
- **Research ledger.** Each matter has a list of its research questions: **settled** (the answer in PROCURATOR's words, its sources, a recheck date), **open**, or **dead end** (the routes already tried). Tasks fill it as they work (`work_note` and `work_finish` take `findings`). Every work session on the matter starts with it, with the searches already run on the matter and by the task itself.
- **Search guard.** Before a Google search or a `search_web` search runs, its citations (statute and rule sections, bills, acts, case names and reporter citations, dockets, firm names) are matched to the ledger. A settled question that is not due for a recheck is not searched: the tool answers with the ledger entry. A dead-end route is not tried again. Inside one task, a fourth search on the same question waits until a note or finding on it is saved. A task can still search with `recheck` and a reason; that shows in the trail.

Recheck dates: statute and case text 180 days, a bill, an act, a docket or a firm 14 days, anything else 30. "Recheck HB 123" in your request, or **Recheck** on the ledger page, makes it due.

## Follow-ups continue the last task
A request about a matter whose last task finished in the last 14 days **continues** that task: its findings, result and note headings come along, and it keeps that task's agent. A follow-up question runs lighter: on Sonnet (Sol for a GPT lead) at no more than high effort, no helpers, a third of the agent's own budget, at least $3 (Legal: $3), the verifier only at high stakes. A follow-up that drafts (a complaint, a demand, a letter) keeps the full setup. The start notice says "continues T-N". A short question the earlier report already answers stays in chat and is answered from that report. A chat message about a matter carries the matter's ledger, so settled questions are answered from it.
- Full setup instead: start the request with "new task", or `/job T-N model opus`, `/job T-N helpers 2` and `/job T-N verifier on`.
- Continue a particular task: "continue from T-104 ...".

## Citations without a search
`cite_fetch` reads an authority by its citation and keeps the text: a reported case ("123 Ga. App. 456" or "Smith v. Jones") from CourtListener, a federal regulation ("29 CFR 825.220") from eCFR, a U.S. Code section. A later task reads the kept copy. Case text needs the free CourtListener token (dashboard › Settings › API keys). A state statute, court rule or bill has no free source with fixed addresses; the tool names the official site to read with `web_read`. Since 0.57.3 a statute, rule or bill page PROCURATOR read itself (not one reached from a Google card) is kept by its citation for 180 days, and `cite_fetch` serves it from then on; the ledger in each session lists the kept texts.

## What legal research costs (0.57.3)
- **Legal** leads on **Sonnet** at high effort (never the top effort by itself), budget $6 (up to $12). It drafts a filing, a complaint or a demand on **Opus**, and goes to Opus when you ask for depth ("go deep", "in-depth") or name it ("use Opus").
- **The check** runs on the other family's mid tier (Sol for a Claude lead, Sonnet for a GPT lead). Opus or Astra check only text that leaves the box. It does not re-check what the ledger settled, and a re-check after a fix round reads what changed. When the fix rounds are used up, the corrections it gave word for word are applied to the answer, and the result says how many.
- **A Legal draft on Opus** offers `/handover T-N claude` in its start notice: the draft is written in your Claude plan at no API cost, and `/handover back T-N` has it checked here.
- **Spend**: `/research` shows the last 30 days by matter; `/research MATTER` shows each task's cost.
- Your own saved settings for Legal (dashboard › Agents) override these defaults; resetting Legal restores them.

## Records, notes and cost limits (0.58.5 hotfix 12)
- A task keeps every email and file it opens in full, **by code**, as R1, R2, …; its notes are pointers, never copies.
- Asking only to move records ("transcribe this thread", "export my mail with X into a packet") runs a **records task**: one session on the cheapest model, then code builds `T-7-packet.md`. No helpers, no verifier, at most $0.75.
- `/job T-7 notes` (or the message "show me the notes"), `/job T-7 packet`, `/job T-7 draft`: what a task saved, as files, with no model and no cost. `/job T-7 records 80` raises its record limit (30; 60; 120 for "research this").
- Each session is charged as it runs (helpers 60%, verifier 15%, stopped at 110%). A task that reaches its budget sends the answer or packet it had.

## Commands
| Command | Does |
|---|---|
| `/research` | Searches run and avoided, repeated questions, ledgers and spend per matter |
| `/research MATTER [open\|resolved\|dead]` | A matter's ledger and what its tasks cost |
| `/research MATTER seed` | Drafts the ledger from the matter's finished task reports (one Sonnet call; check it after) |
| `/research reopen\|recheck\|forget L12` | Change one entry |
| `/research resolve L12 ANSWER` | Your own answer; tasks do not undo it |

## Limits
- Since 0.57.3 the gateway's own web search is off: PROCURATOR's `search_web` (DuckDuckGo results) takes its place and goes through the same guard as Google search, so a settled question is not searched again by either.
- Matching is by citation and name, not meaning: a question asked with no citation and other words is only caught inside one task.
- Pages reached from a Google card are not kept (Google's terms), so a later task gets PROCURATOR's finding and quote, not the page.

## Status
Tested with unit tests and a replay of invented searches in the shape of Dec 8-10 (four of six repeats stopped). Not run live yet.
