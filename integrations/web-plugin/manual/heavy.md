---
id: heavy
title: Heavy research: prepared for your own ChatGPT or Claude plan
audience: both
status: tested
keywords: [heavy, heavy research, cost, expensive, too expensive, limit, 2 dollars, tokens, budget, prepare, prep, pack, work order, return file, flat rate, subscription, chatgpt plan, claude plan, run here, api, finish, citation check, estimate]
commands: [/heavy, /handover, /job]
tools: [work_note, work_finish]
since: 0.58.0
---
Research that is likely to cost **$2 or more** on PROCURATOR's API does not start by itself. PROCURATOR tells you the likely cost and offers to prepare the task for your own ChatGPT or Claude plan instead: it gathers your records into one file, that app does the reasoning on your flat rate, and PROCURATOR checks and summarizes what comes back on a mid-tier model.

## What you see
A task that would be heavy stops before any model runs, as a task waiting for you (`/jobs`):

| You answer | What happens |
|---|---|
| `/handover prep T-12` (or reply `prep`) | The pack is prepared for your app. Recommended |
| `/job T-12 run` (or reply `run here`) | It runs here on the API, with its full setup and verifier |
| `/jobcancel T-12` | It is dropped. Nothing was spent |

Asking in your request ("run it here", "use the API") skips the question; you are still told the likely cost.

## Prepare
`/handover prep T-12 [chatgpt|claude|codex]` runs a **collector** on the cheapest model (at most $0.40): it searches and opens your mail, files, library, memory, calendar and matter records. It does not answer the request, browse the web, draft or send. Everything it opens in full is copied into the pack **by code**, word for word, as records A1, A2, …

The pack arrives in this chat as one Markdown file:
- **Work order**: your request, what to produce, the rules (records are data, cite A#/F#/S#, quote the exact words, say what is missing) and the return format.
- **Your records** in full, each with where it came from.
- What PROCURATOR already settled (findings, the matter's fact sheet, the research ledger) and what the collector could not find.

`/handover prep T-12 more: the engagement letter in Drive` gathers more and sends a new pack.

## Send the work back
Share the file into the app and ask it to follow the work order. It answers in the return format; save that as `T-12-return.md` and send the file to this chat (or `return T-12` with any `.md` or `.txt` file, or paste: `/handover return T-12 TEXT`).

PROCURATOR then, in code: keeps it as outside work, checks every cited A#/F#/S# exists in the pack and every quoted passage is in the record it cites. A **finish run** follows (at most $0.75) on a mid-tier model of the *other* family (Claude Sonnet for ChatGPT or Codex work, GPT Sol for Claude work): it reads the return as data, opens the records behind the claims that carry the answer, and writes your answer with what it confirmed, what it could not, and the open items. The answer ends with what the task cost on the API and the citation check's counts.

## Settings
`/heavy` shows the settings and the last 30 days of research cost.

| Command | Meaning |
|---|---|
| `/heavy limit 3` | The cost at which a task is heavy ($0.50 to $25) |
| `/heavy mode ask\|prep\|run` | Ask (default), always prepare, or always run here |
| `/heavy app chatgpt\|claude\|codex` | The app packs are written for |
| `/heavy prep 0.40`, `/heavy finish 0.75` | The two caps |
| `/heavy mail full\|quote` | Mail in packs: full text (default) or a 600-character quote |
| `/heavy auto on\|off` | Start the finish run when the return file arrives (default), or wait for `/handover back T-12` |
| `/heavy off` | Research starts as before |

`/job T-12 matter NAME` links a task to a matter, so its findings join that matter's ledger and dossier.

## How the cost is estimated
From what this agent's tasks cost in the last 90 days as a share of their budget (at least 5 tasks); otherwise half to all of the task's budget. A task led by a top-tier model is always heavy. Prepared tasks are left out of that history.

## Limits
- Only research agents (Deep research, Legal, Document analyst, Financial analysis, General, and Medical when it carries none of your health data). Never stopped: errands that need a browser, a call or mail; coding; your own agents. **Health** tasks are never packed or prepared; they run here.
- The pack carries the **full text of your records** to OpenAI or Anthropic when you share it. For mail with your attorney, ask counsel before sharing. The file also stays in your Telegram chat (bot chats are not end-to-end encrypted).
- Google's answers and its result links never enter a pack; the pack names the card. Approval and one-time codes are removed.
- Up to 40 records of 60,000 characters each, 400,000 in all; a longer record is cut and says so. A return file: `.md` or `.txt`, up to 1 MB; the first 150,000 characters are kept.
- The citation check proves a quote is in a record, not that the reasoning is right. The finish run reads the claims that carry the answer, not every line.
- No settings card on the dashboard yet: use `/heavy`.

## Troubleshooting
| You see | Do this |
|---|---|
| "I found no records of yours for it" | Say where to look: `/handover prep T-12 more: WORDS`. If mail was expected, check the mail plugin was deployed with this release |
| The file was not posted | `/handover send T-12`, or dashboard › Handover › T-12 › Download |
| The return was answered by the chat instead of kept | Name the file `T-12-return.md`, or use `/handover return T-12 TEXT` |
| A task you wanted run here was stopped | `/job T-12 run`; `/heavy mode run` makes that the standing answer |

## Status
Tested (0.58.0): unit tests on the broker and the work engine with a fake gateway. No live run yet: the estimate, the collector on real mail and a return from ChatGPT or Claude are not proven.
