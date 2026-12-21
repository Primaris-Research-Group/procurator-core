---
id: work
title: Background tasks, agents, quality checks and matters
audience: both
status: proven
keywords: [background task, job, jobs, task id, long task, research, report, agent, agents, verifier, routing, here:, matter, deadline, fact sheet, weak answer, grade, jobs, job]
commands: [/jobs, /job, /jobcancel, /routing, /agents, /agent, /agentonce, /agentdefault, /matters, /matter, /weak, /grade, /answerbench, /mcprun, /activity]
tools: [work_start, work_status, work_get, work_note, work_notes_read, work_finish, work_wait, work_suggest_agent, agents_info, matter_get, matter_save, date_calc]
since: 0.30.0
---
## What it does
Work that needs several sources, long documents or careful checking runs as a **background task** (ids like `T-12`) while the chat stays free. Each task runs under one of twelve agents: General, Coding, Deep research, Browser workflow, Medical, Health records, Legal, Financial analysis, Phone call workflow, Correspondence, Document analyst, Verifier.

## How to use it
- Ask normally; big requests start a task by themselves and the chat tells you the id in one line. Start a message with `here:` to keep it in the chat (the chat reminds you once a day). `/routing off` turns this off; `/routing auto` back on. A short request to reword, reframe, shorten or add to what the assistant just wrote always stays in the chat.
- **What you get (0.56.3):** a task still at work after 20 seconds sends two lines: its title, then agent · model · verifier · budget · `/job T-12 to change or stop`. A third line, `Note:`, appears only when you might act on it (a health task, or no verifier model available). The result opens with one line: what ran, who checked it (`verified by … ✓`, or `UNVERIFIED` with the reason), the cost and the time. A quick task sends only its result. `/job T-12` shows the rest: why this agent and setup, the matter, memory used and the change commands.
- **The check:** a task with a verifier is read by a model from another family. When the task runs on a GPT model, Claude Opus checks high-stakes work and Claude Sonnet the rest; if the server refuses one, the other checks it. Correspondence drafts are checked at medium and high stakes.
- **Browsers:** a task closes the browsers it opened when it ends, and when it stops to ask you something. It keeps them open only when you have something to do there (a sign-in or an approval). It never closes your own browser.
- **Google Docs:** a doc the assistant makes is named with its title, without the title repeated above your text (ask for a heading if you want one). It corrects a doc it made in place by exact find-and-replace, however long: same link, with a copy of the doc as it was in "Earlier versions". It can copy a doc, and put a finished file into a private folder of your own Drive that you name (never a shared one; nothing else there is changed). A full rewrite still gets a new link. Long records are built in parts (emails and their attachments copied by the server, in date order) and made as Part 1, Part 2… docs.
- `/jobs` lists what runs, then **Waiting for you** (since when and why), then the recent tasks, and who holds each browser; a task parked on a browser task says where that task stands (approved and being carried out, approved but not running, a step waiting for your card), `/job T-12` shows progress, `/job T-12 full` the whole result; `/jobcancel T-12` stops it (notes are kept).
- **A task waiting for you (0.57.6)** closes by itself when a follow-up that continued it has delivered ("continued in T-13"), or when the browser task it prepared, approved after it stopped, finishes or is stopped by you. Once you have handled one yourself, close it: `/jobcancel T-12` (or `/job T-12 close`), all of them: `/jobcancel waiting`, or **Close** on the dashboard. A closed task keeps its notes and result and shows as "closed" with the reason.
- Change a task: `/job T-12 agent|model|effort|helpers|verifier|budget|tools VALUE`; `/job T-12 auto` resets.
- Agents: `/agents`, `/agent legal`, `/agentonce NAME` (next request only), `/agentdefault MATTER NAME`. Every agent can read all research sources (web, Outlook and your browsers, Drive, mail, calendar, contacts); they differ in what they may change.
- Missing facts do not stop a task: it delivers with marked `[blanks]`. A task that must stop says why.
- **Long tasks (hotfix 5):** a task keeps up to 400,000 characters of notes (about 1,500 findings). Each work session sees the newest notes in full and reads the older ones with `work_notes_read`, so a catalogue of a hundred emails is written from all of them. For a big catalogue, give it room: `/job T-12 budget 3`.
- **Matters** keep a fact sheet with sources and deadlines: `/matters`, `/matter NAME`, `/matter NAME deadline LABEL = YYYY-MM-DD + 30 days`. Deadline dates are computed by the server, never by the model.
- **A matter's documents (0.56.3):** `/matter NAME folder LINK-OR-NAME` says which Google Drive folder holds them. Tasks and the chat look there, and at the fact sheet, before asking you for a document. A request to draft a letter, memo, demand, notice or appeal for a matter runs as a task under the matter's agent (checked), not in the chat; rewording what it wrote stays in the chat.
- **A provider out of credit (0.56.3):** when Anthropic or OpenAI refuses requests for the account (no credit, quota used up, key refused), you get one message saying so. Until it answers again, tasks run on the other provider's models where one is set up, a check done by a model of the same family is labelled as such, and health tasks wait (Anthropic only). A task that cannot go on stops at once with the reason and keeps its notes.
- Quality: `/weak T-12 what was wrong` turns a weak answer into a test case; `/grade T-12` grades an answer; `/answerbench` runs the cases.
- `/mcprun ID` starts a task that Claude Desktop or ChatGPT queued through the remote connector.
- `/activity` shows what was done and what is planned.

## Status
- Proven: background tasks with results, restart resume (live gate passed, three tasks).
- Tested: agents and their tuning, verifier passes, matters and deadlines, `/weak` and `/grade`.
- Not proven (0.56.3, unit tests only): the two-line notices, the verifier by stakes with its fallback, browsers closed at a stop, Google Doc revisions, corrections in place and filing into your folder, the provider-out-of-credit handling, a matter's folder and its letters as tasks. A live re-run is planned.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "Started T-12" and nothing more | It is working | `/job T-12`; results arrive by themselves |
| No start message, only the result | The task was done within 20 seconds | Nothing |
| `UNVERIFIED (… model not allowed …)` | The server's model list lacks the verifier models | The administrator runs `sudo python3 bin/agent-models-config-update.py` and restarts the gateway (`/manual admin`) |
| A task waits for a browser | Another task holds that machine | `/jobs`; wait or `/jobcancel` the other |
| "work_finish blocked" | The task needs you for something | Read the reason in `/job T-12` and answer |
| A task stays under **Waiting for you** after you dealt with it | Nothing told it (you did it yourself, or in another task) | `/jobcancel T-12`, or **Close** on the dashboard |
| Too slow or too costly | Effort or model is high | `/job T-12 effort medium` or `/effort jobs medium` |

## Limits
At most 3 tasks at once on the standard 8 GB server; each can split into up to 4 helpers.
