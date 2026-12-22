---
id: releases
title: Release history (what changed, when)
audience: both
status: reference
keywords: [release, version, which version, history, changelog, what is new, what changed, update, 0.57, 0.56, 0.55, 0.54]
commands: [/manual]
tools: [procurator_manual]
since: 0.1.0
---
Newest first. Web plugin version; mail, voice and worker versions where they shipped together. Dates are 2026.

| Version | Date | What changed |
|---|---|---|
| 0.59.0 (driver 0.48.0, worker 1.9.2, mail 0.9.14) | Dec 22 | Faster browsing (long pages, shorter waits, same-site tabs); Outlook drafts, replies and forwards in one step; attachments on iCloud, Yahoo and AOL read; long email records in Google Docs; Spanish web pages held to the same approval rules on more buttons; PROCURATOR-X can talk in its own conversation once X 0.4 is installed |
| 0.58.9 | Dec 21 | The dashboard, sign-in, setup and installers in the look of the website; Settings › Appearance (dark, light) |
| 0.58.8 (mail 0.9.13, voice 0.9.2) | Dec 21 | Spanish from the first step: installers, setup errors, passkey page, dashboard. Not proven live |
| 0.58.7 (mail 0.9.12, voice 0.9.1) | Dec 21 | Spanish: `/language es`, approval cards, web pages |
| 0.58.6 (mail 0.9.11) | Dec 21 | Long Google Docs corrected in place; every agent reads every research source; emails read in full; longer task notes. Email: reply, reply-all, forward, attachments, app-password mailboxes. `machine add … --builder` |
| 0.58.5 | Dec 19 | Read-only tasks: rules such as "read only" or "stay on this site" are checked against what the task did; no review cards; dates and counts in search forms. A locked Mac pauses its task with one message. A "Search" label never makes a button a search. Long-text refusals name the field and its limit |
| 0.58.4 | Dec 17 | Pilot fixes: read-only tasks start by themselves on any browser; an answer counts 10 min after its browser closed; your saved email on sign-up forms |
| 0.58.3 | Dec 16 | Fewer approval cards on routine errands: the task card also covers saving your own edits, ordinary ticks and a repeated step it names (quiz answers); `/cards all` brings every card back |
| 0.58.2 (with 0.58.1) | Dec 16 | Chat on Haiku 5.5, medium (`/ai terra` back); `/budget` per reply; browser steps on the cheaper worker; tasks at medium effort unless "research this"; `/meter cache`. A waiting task borrows your idle browser in a new tab; one errand no longer cancels another; cards show names, not codes |
| 0.58.0 | Dec 15 | Heavy research (likely $2+ on the API) waits for you: prepare it for your ChatGPT or Claude plan (`/handover prep ID`), run it here (`/job ID run`) or drop it; `/heavy` sets the limit (`/manual heavy`). `/job ID matter NAME` |
| 0.57.10 | Dec 14 | `/handover send ID` posts a Handover pack into this chat as one Markdown file (or `zip`) to share into ChatGPT or Claude on your phone; `/handover brief ID` gives its note as text (`/manual handover`) |
| 0.57.9 | Dec 13 | No site is put on the narrow layout automatically. The step worker goes on in new rounds and is told its browser. Shopping errands: products opened by their link, the cart checked once at the end. Step timings in the task report |
| 0.57.8 | Dec 13 | A long errand keeps going on one approval: the gateway allows the step worker's model, the worker works in rounds until the list is done or a card is due; a run that goes quiet is told to you; `/jobs` says where an approved browser task stands |
| 0.57.7 (worker 1.8.2) | Dec 12 | Saved logins work on every paired computer; the computer you name beats a `/weblane` pin; list errands up to 300 steps; faster page watch |
| 0.57.6 | Dec 12 | Tasks waiting for you close: by a follow-up that delivered, by their approved browser task finishing, or by you (`/jobcancel ID`, `/jobcancel waiting`, dashboard **Close**); `/jobs` shows what waits and why |
| 0.57.5 (worker 1.8.1) | Dec 12 | No terminal for setup: Settings › API keys and Your details for forms; password import and pairing started from the Vault page; texts on/off on the Phone page; `/ai haiku`; Windows installer |
| 0.57.4 (worker 1.8.0) | Dec 11 | Install Manager: a Setup guide (`/setup`, procurator doctor), computers join with a code, passwords imported into the vault, mail by app password, email tests, a Phone page for Twilio and voicemail (`/manual setup`) |
| 0.57.3 (driver 0.47.1, worker 1.7.30) | Dec 11 | Cheaper legal research (Legal on Sonnet, drafts on Opus); Handover returns join the ledger; out-of-credit tasks wait. A site's "Are you sure?" box: OK on an approved final step, else Cancel. `search_web` replaces the gateway search. Read-only tasks reuse your approval for 4 h; vault found by login name |
| 0.57.2 | Dec 11 | Research reuse: settled questions are not searched again, follow-ups continue the last task, `cite_fetch` reads an authority by its citation (`/manual research`). Handover: Claude, ChatGPT and Codex continue PROCURATOR research (`/manual handover`) |
| 0.57.0 (driver 0.46.3) | Dec 9 | Routines: a step approved 3 times in a clean run can be saved (dashboard, passkey) and then runs with one card a run or none; `/routines` (`/manual routines`). Install: the first passkey is made in Setup step 4 (QR code), `sudo procurator passkey-link`. Quiz run: a picture is read at full size, enlarging one needs no card, one message per approved step, an offline machine's cause is not guessed |
| 0.56.3 to 0.56.6 | Dec 6-9 | Long text in web forms: one entry up to 50,000 characters with its paragraphs, its card showing length, first and last words and a fingerprint, the full text sent as a file (driver 0.46.2). Fixes from the checkout, legal-matter and email runs (a matter's fact sheet and folder read first, document-to-email, voicemail reports); background tasks on the Claude models; research: a refused model stops a high-stakes task, two verifier rounds, `document_look`, inventories; the assistant knows its version and links (`/manual links`); deploys survive a dropped connection |
| 0.56.1 (worker 1.7.27) | Dec 2-3 | From the practice-quiz run: PRESS AGAIN card for an unconfirmed press; refused and expiring model keys reported (`/keyexpiry`); page vision 30 per task; "NOT SEEN" on cards; a repeated `/webapprove` says nothing ran again. From the Dec 2 shop and sign-in batteries: verification finished with you in chat after the vault's password; a page that runs away is stopped and loaded again; credit applications are yours alone. Dec 3: Salesforce Lightning pages and native shadow DOM are read (driver 0.46.0); styled upload boxes take the file (0.46.1). |
| 0.56.0 (and -h1) | Dec 2 | Hotfix: a completed browser task leaves your own Mac or PC browser open. This manual: one source for `/manual` and the assistant, the status table, troubleshooting, drift checks. Dashboard review against the provider consoles: cost with estimates, sources and models, machines needing updates, accounts connected on the server, one attention inbox (also for PROCURATOR-X) |
| 0.53 to 0.55 (mail 0.9.6 to 0.9.10, voice 0.8.10, workers 1.7.24 to 1.7.25) | Nov 30 to Dec 2 | Live-pilot browsing fixes, task requirements and route ladder, open browser mode, progress drafts restored, one card for entries and their send button, outside-review fixes (owner-socket check, full approval fingerprints) |
| up to 0.52.7 | Nov 4 to 30 | Telegram, email, calls, browsing, dashboard, orchestrator, memory, health module, packets, installer, readers, library, background work, models, passkeys, sign-in vault, work engine, agents, Google Search, Okta, sign-in agent, PDF reading, tabs, hour grids |
