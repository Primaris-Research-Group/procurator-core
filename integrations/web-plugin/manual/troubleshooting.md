---
id: troubleshooting
title: Troubleshooting: symptom, meaning, what to do
audience: both
status: reference
keywords: [troubleshoot, problem, error, not working, broken, stuck, failed, help, why, refused, nothing happens, no reply, slow]
commands: [/stop, /stopall, /jobs, /job, /webshot, /webtakeover, /webresolve, /webcontinue, /activity, /webstats, /manual, /keyexpiry, /webguard, /errors]
tools: [procurator_manual]
since: 0.20.0
---
Find your symptom; each row names the topic with the details (`/manual TOPIC`). First rule: if something may already have happened (a press, a send, a call), check before trying again; PROCURATOR never repeats it by itself.

## Chat and approvals
| Symptom | Likely cause | What to do | Topic |
|---|---|---|---|
| No reply | A long turn is running, or the gateway restarted | Wait a minute; `/stop` ends the turn; `/jobs` shows what runs | start |
| A reply ends with "PROCURATOR error" and a code | The reply failed. The message says what happened, what had already run and what to do. P-CTX-1: it read more than one model call holds (0.59.15: done again by itself, once). P-CTX-2: the conversation is too long. P-MOD-429, P-MOD-BILL, P-MOD-AUTH, P-MOD-5XX: the AI provider (rate limit, billing, key, outage). P-TIME: out of time. P-NET: a connection dropped. P-RUN-0: anything else | Follow the "Next" line, usually "continue". `/errors` lists the last failed replies | settings |
| A step failed and no reason was said | Kept since 0.59.23 | `/errors` lists them with the reason | settings |
| "The tool run finished, but no final summary was produced" | Nothing failed: a reply ended without words, mostly after a card (until 0.59.13) | Nothing. Since 0.59.14 the line is taken out, or changed into what was done | approvals |
| "Auto-compaction failed before the next model request" | The chat system's own line for P-CTX-1. A full conversation, often after `/ai` | Since 0.59.15 it is shortened first, and a long read goes on in parts. If it happens again: `/new` | work |
| "I made a file, but it is only on your PC" | The browser program there is older than 1.9.8 | Run the installer there once (Machines) | browser |
| A message sent while the assistant was working was folded into its reply | The chat system does that | A correction belongs there. For a separate request: `/routing takeover on` | settings |
| A running task is doing the wrong thing | It cannot see your later messages by itself | Tell the assistant what should change, or `/job T-12 tell WHAT CHANGES`; `/jobcancel T-12` stops it | work |
| The assistant will not start a background task | `/routing ask` (the default): a task starts only on your word | Say "as a background task" in the request, or `/routing auto` | work |
| "I couldn't confirm the reply reached Telegram" (or "couldn't send the reply") | Telegram did not confirm that the answer arrived | Nothing: within seconds the answer is sent again under "Telegram did not confirm my last answer" (it may then show twice). If it does not come, ask again. Administrator: the reason is in `delivery-log.jsonl` | start |
| It says it did something you cannot see | It may have only prepared it | `/activity`; `/job T-N`; a send needs your approval line | approvals |
| Approval line refused: "does not match" | The action changed or the line was cut | Ask for a fresh review; copy with the button | approvals |
| Approval refused: "expired" | Too late (10 or 30 minutes) | Ask for the review again | approvals |
| Every approval refused after an update | Owner-socket check misreads the gateway | Administrator: see `/manual admin` | admin |
| It names a command that does not exist | A wrong answer | `/manual commands` lists every real command; report it | assistant |
| A feature others have is missing here | This server, or the running assistant, is on an older release | `/manual releases` shows which. Administrator: update, then restart the assistant | updating |

## Browser
| Symptom | Likely cause | What to do | Topic |
|---|---|---|---|
| "not reachable" / machine offline | Mac or PC asleep or its worker stopped | Wake it; run the worker `check`; or use the other machine | machines |
| "waiting for the browser" | Another task holds it | `/jobs`; wait or cancel the other | machines |
| "the page is busy" | The website's own scripts are using the whole processor; the page answers nothing | Wait about a minute: on your Mac or PC the page is stopped and loaded again by itself, and you are told. Nothing was pressed | machines |
| "PROCURATOR's own page reader failed on this page" (reader_fault) | A fault in PROCURATOR's reader on that page, not the website being slow. The same page fails the same way | Do not retry. `/webshot` still shows the page. Report it with the "reader line" number from the message | machines |
| "I stopped the … page in the PROCURATOR browser" | The page watch stopped a page that ran away (processor, memory, or no answer for a minute) | It is open again on the same address. Ask the assistant to carry on; a step that was running did not finish | machines |
| A task stalls after `/webtask` | The continuation stalled | `/webcontinue ID` | tasks |
| "SECOND PRESS NOT OFFERED" / "unconfirmed" | A button may already have been pressed | Read "WHAT THE PAGE SHOWS" (sent within 45 s) or look (`/webshot`). The browser stays usable. To have it pressed again, ask and approve the PRESS AGAIN card | approvals |
| "KEY REFUSED" / "KEY EXPIRES SOON" | A model provider refuses this server's key, or its expiry date is near | Replace the key on the server (the message gives the command), then `/keyexpiry PROVIDER YYYY-MM-DD` | settings |
| "chosen without seeing" / "NOT SEEN" on a card | The assistant could not look at a picture the step depends on | Look yourself (`/webshot`), or ask it to look again | approvals |
| Signed out / sign-in page | Session ended | "use the vault" (Face ID) or sign in at the machine | signin |
| CAPTCHA, "press and hold", bot check | Human check | You clear it (`/webtakeover` or at the machine), then say done | signin |
| "on the never-list" / "read only" | A bank you have not opened, or your own rule | `/sitepolicy SITE browser` | sites |
| "fields incomplete" | An entry or a tick did not stick; nothing was sent | It retypes; if it repeats, finish by takeover | tasks |
| Page "did not complete" | The message says why | Ask again | browser |
| Screenshot missing | Picture step failed | `/webshot` again (each open browser answers) | browser |

## Email, calls, tasks
| Symptom | Likely cause | What to do | Topic |
|---|---|---|---|
| Email not sent | No `/mailsend` yet, or expired | `/mailreview ID`, then send the line | email |
| iCloud mail missing the name or attachment | Relay not connected | Administrator: relay check | email |
| Call did not happen | No `/callapprove`, or expired | Ask for the card again | calls |
| No call summary | Still being written | `/callreport ID` | calls |
| Background task silent | Working, waiting for a browser, or blocked | `/job T-N` shows which | work |
| A mission does nothing | Waiting for its cadence or your answer | `/mission NAME` | packets |
| Health action refused | No grant covers it | Approve the proposed grant | health |

## Getting help
- `/manual find WORDS` searches this manual; `/manual status` says what is proven.
- For the administrator: the time, the symptom, `/webshot` or `/job T-N`, and `/webstats`.
