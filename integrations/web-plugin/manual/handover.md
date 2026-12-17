---
id: handover
title: Handover: continue PROCURATOR research in Claude, ChatGPT or Codex
audience: both
status: tested
keywords: [handover, hand off, handoff, continue in claude, continue in chatgpt, codex, claude code, share research, pack, dossier, export, zip, bring back, outside work, connector, apps, tasks list, send, file, brief, phone, iphone, share sheet, markdown]
commands: [/handover, /connector]
tools: [work_get]
since: 0.57.2
---
Handover lets you take research PROCURATOR started into your own Claude, ChatGPT or Codex, and bring their work back. It is **off** until you switch it on: dashboard › Settings › **Handover** (passkey), or `/handover on`.

## Hand off
| Command | Pack |
|---|---|
| `/handover T-12 [claude\|chatgpt\|codex] [keep]` | One task. A running task pauses at its next session boundary (with `keep` it keeps running and the pack is a snapshot) |
| `/handover matter NAME` | The matter's dossier: every task, searches listed once per question, the ledger, conflicting answers side by side, the brief and fact sheet |
| `/handover chat DATE` (or `today`) | One day of chat research |

You get a prompt to paste and links that open Claude or ChatGPT with it filled in. A finished Deep research or Legal task ends with "Continue elsewhere: /handover T-N".

## What a pack holds
Request, handoff note (what is settled, open and tried), findings, the research trail, sources with the page text PROCURATOR kept, notes, report and the documents it wrote, the verifier's report, outside work, and a re-run list of the queries. **Never**: health work, Google's answers and source lists (they stay on their cards; the pack has the query and card link), approval and one-time codes.

## As a file in Telegram (0.57.10)
- `/handover send T-12`: the bot posts the whole pack into this chat as one Markdown file (handoff note, findings, report, verifier, outside work, notes, sources, trail, re-run list). On your phone: tap it, **Share**, ChatGPT or Claude, and ask with it. No connector needed.
- `/handover send T-12 zip`: the zip instead (adds the page text PROCURATOR kept). A chat app may not open a zip.
- `/handover brief T-12`: the handoff note, open questions and outside work summaries as one message.
- Like **Download**, these need no handoff and work with Handover off; health work is refused. Google result links are replaced by their card. The file stays in your Telegram chat (Telegram is not end-to-end encrypted for bots); the dashboard keeps the pack behind your passkey.

## Heavy research (0.58.0)
A research task likely to cost $2 or more stops before it starts. `/handover prep T-12` gathers your records into a pack with a work order for your own ChatGPT or Claude plan; send its return file back and PROCURATOR checks and summarizes it. See `/manual heavy`.

## In the apps
Connect the remote connector first (`/manual memory`). The apps then get tools to list, open and read packs, search the research trail and send work back, plus a task list, one task in full and a memory overview. Codex: add the same address as a Streamable HTTP server and run `codex mcp login NAME`. For a repo, the dashboard's **Download** gives a zip (`HANDOFF.md`, `findings.json`, `trail.csv`, `rerun.txt`, `sources/`, …).

## Bring it back
An app sends its work back through the connector (or you paste it: `/handover return T-12 TEXT`). It is kept as **outside work**, labeled with the app, never acted on. Since 0.57.3 its findings also join the matter's research ledger as **outside work, not yet checked** (open, never settled by themselves and never stopping a search): the next task checks them against their sources instead of researching them again, and `/research resolve L12 ANSWER` settles one yourself. Work flagged as possibly addressed to an AI does not join the ledger. `/handover back T-12` continues the task here with it (checked against its sources); a finished task or a matter starts a follow-up that continues it.

## Who sees what
- Default: apps see only what you hand off, until `/handover end ID` or the handoff's expiry (30 days; 7 or 90 on the dashboard). A handed-off matter is visible even if it is closed to the connector.
- "All my research" (dashboard, passkey): every task that is not a health task and whose matter is open (`/connector matter NAME on`).
- Per app: `/connector grant ID all|tasks|memory|research|return`, `/connector deny ID ...`. Apps connected before 0.57.2 start with nothing until you grant.
- `/handover off` closes every handoff; the base connector (`search`, `fetch`) keeps working. `/connector off` closes everything.

## Limits
- The dashboard's Hand off pauses a running task at its next work session, as `/handover T-12` does in Telegram (0.57.3).
- The handoff note is built in code from the task's findings, open items and last notes, not written by the task.
- The open-in-app links depend on Claude and ChatGPT accepting a prefilled prompt; the prompt is always there to copy.

## Status
Codex: live Dec 12 (a matter dossier) and Dec 14 (T-122): handoff, reading through the connector, work brought back. Claude and ChatGPT: tested with the connector over real HTTP, not run live. `send` and `brief`: unit tests only (0.57.10).
