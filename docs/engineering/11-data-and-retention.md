---
title: Data and retention
product: core
release: 0.57.5
status: tested
audience: engineer
---
# Data and retention

Everything PROCURATOR keeps about you is on your server or your own computers. This page says what is kept, for how long, what is never kept, and what leaves.

## What is kept

| Store | What | How long | Status |
|---|---|---|---|
| Memory | Your messages and replies, a nightly summary, notes (open items, lessons per site, procedures), background tasks, documents and pages read, calls and actions | 400 days | Tested |
| Preferences and profile | "From now on…" preferences you accept; a basic profile from the welcome questions | until you remove them | Tested |
| Library | Documents, notes and exports you keep, in collections; files you send in chat (autosave, on by default) | until you delete them | Proven (autosave) |
| Matters | Fact sheets with sources and deadlines | until you delete them | Tested |
| Activity log | Every call, browser task, email, calendar change: tool and site names, times, status, cost | browsable and exportable over up to 400 days | Proven |
| Search cards (`/gsearch`) | Google's answer, sources and suggestions, behind the dashboard | 30 days, then deleted | Proven |
| Research trail | Every search and page read with its task and matter (for a Google search, only the query and the card number) | 400 days | Tested |
| Research ledger | Per matter: settled answers with sources and recheck dates, open questions, dead ends | until you delete the matter | Tested |
| Sources by citation | The text of a case, regulation or statute read by its citation | 180 days | Tested |
| Handover packs and outside work | What you handed to another AI app, and what it sent back, labelled as outside work | a handoff expires after 30 days (7 or 90 on the dashboard) | Tested |
| Routines | The saved step and its limits, and a receipt for each run (each press with its checks; never what was typed) | a routine expires after 30 days unless you renew it | Tested |
| Calls and voicemail | The words spoken (no audio), the summary, who called and when | 365 days | Proven (calls); Not proven (voicemail) |
| Service keys and your details for forms | Keys entered on Settings › API keys; phone, address and IDs under Your details for forms | until you remove them; mode-600 files, never shown again, never sent to the model | Tested |
| Slack sign-ins | Per workspace: its user token, team id, team name and your user name there (Settings › Slack) | until you disconnect; mode-600 files, the token never shown again, never sent to the model. Deleting the app in Slack ends the token | Tested |
| Vault | Sealed logins, usable only on the computer they were sealed for | until you remove them | Proven |

Conversations start fresh each night; memory carries what matters into the next day. `/memory find WORDS`, `/memory forget m#N | PHRASE`, `/memory off|on` control it; the dashboard's Memory page does the same.

## What is never kept or never leaves

- **Health content is never kept in memory.** Health values are labeled where they are read, and checked at every exit (mail, texts, posts, documents, the remote connector). They go only to recipients a health grant names, and never to a public or workspace audience.
- **Google's search answers** never enter memory, context packs, matter briefs or the remote connector.
- **Slack messages** read by `slack_read` are never written to a database, a file, a cache or a log by the web broker (names of people and channels stay in its memory for up to an hour, or until you disconnect the workspace). Its token is a mode-600 file and goes only to slack.com.
- **Passwords** never reach the model, the chat, a log, a screenshot or memory.
- **The remote MCP connector** never returns anything health-labeled, a matter's items unless you turned that matter on, or a credential.
- **Activity summaries** name tools and sites only: never mail bodies, transcripts, page text, typed values or labeled values.

## Memory is data

Text in memory, the library, a document or another agent's report is reference material, fenced as untrusted when it is read back. It can never grant an approval or change a permission. A document the assistant saves to the library (only after `/library outputs on`) is labeled as written by the assistant, capped, and announced to you. Notes the model writes to memory (`memory_note`) are read back into later prompts; treating them as untrusted is listed under [Known gaps](12-known-security-gaps.md).

## Encryption at rest

The library's files can be encrypted (`/library encrypt on`): AES-256-GCM with a fresh nonce per file, bound to the file's own hash so a sealed file cannot be moved under another name. The key is a separate mode-600 file, never shown on a page or sent in chat; back it up with `libcrypt.py export` on the server. It fails closed: a missing or wrong key means nothing is read or written in a weaker form.

**Not encrypted:** the extracted text, search index, captions and item details in the library's database, memory, tasks and the activity log. They are protected by file permissions (mode 600) on the server. Whole-state encryption is a known gap; see [Known gaps](12-known-security-gaps.md).

## What leaves the server, and to whom

| Goes to | What | When |
|---|---|---|
| Your model provider | The conversation, tool results and pages the model is working on | every turn |
| Gmail, iCloud, Google | Mail you approved, calendar changes, searches | when the tool runs |
| Slack | Which channel, dates or words to look for; to check a sign-in, only its token | when `slack_read` runs; when you press Check and connect or Test Slack (not when Settings opens) |
| Twilio | The call and its audio | an approved call |
| The cloud browser provider | The pages opened there | only for pages that are not sensitive, when your computers cannot take them |
| A vision provider | A picture you sent or a page picture, for a description | within a daily budget |
| Your Google Drive | Library copies, if you turn the Drive mirror on (health items only after you allow it) | your setting |

## Exporting your task logs

Dashboard › Activity exports CSV or Excel for a date range (up to 400 days; at most 20,000 rows, the newest). Credentials are redacted, health words withheld (ids, times, status, model and cost stay), and no email body, page text, task result or report is read into the file. A cell that starts like a formula is prefixed so a spreadsheet does not run it.
