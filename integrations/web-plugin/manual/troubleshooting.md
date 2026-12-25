---
id: troubleshooting
title: Troubleshooting: symptom, meaning, what to do
audience: both
status: reference
keywords: [troubleshoot, problem, error, not working, broken, stuck, failed, help, why, refused, nothing happens, no reply, slow]
commands: [/stop, /stopall, /jobs, /job, /webshot, /webtakeover, /webresolve, /webcontinue, /activity, /webstats, /manual, /keyexpiry, /webguard]
tools: [procurator_manual]
since: 0.20.0
---
Find your symptom; each row names the topic with the details (`/manual TOPIC`). First rule: if something may already have happened (a press, a send, a call), check before trying again; PROCURATOR never repeats it by itself.

## Chat and approvals
| Symptom | Likely cause | What to do | Topic |
|---|---|---|---|
| No reply | A long turn is running, or the gateway restarted | Wait a minute; `/stop` ends the turn; `/jobs` shows what runs | start |
| "I couldn't confirm the reply reached Telegram" (or "couldn't send the reply") | Telegram did not confirm that the answer arrived. The line is the chat system's own | Nothing: within seconds the answer is sent again under "Telegram did not confirm my last answer" (it may then show twice). If it does not come, ask again. Administrator: the reason is in `delivery-log.jsonl` | start |
| It says it did something you cannot see | It may have only prepared it | `/activity`; `/job T-N`; a send needs your approval line | approvals |
| Approval line refused: "does not match" | The action changed or the line was cut | Ask for a fresh review; copy with the button | approvals |
| Approval refused: "expired" | Too late (10 or 30 minutes) | Ask for the review again | approvals |
| Every approval refused after an update | Owner-socket check misreads the gateway | Administrator: see `/manual admin` | admin |
| It names a command that does not exist | A wrong answer | `/manual commands` lists every real command; report it | assistant |
| A feature others have is missing here, or the assistant offers an older way | This server, or the assistant running on it, is on an older release | `/manual releases` shows the release that runs. Administrator: update, then restart the assistant | updating |

## Browser
| Symptom | Likely cause | What to do | Topic |
|---|---|---|---|
| "not reachable" / machine offline | Mac or PC asleep or its worker stopped | Wake it; run the worker `check`; or use the other machine | machines |
| "waiting for the browser" | Another task holds it | `/jobs`; wait or cancel the other | machines |
| "the page is busy" | The website's own scripts are using the whole processor; the page answers nothing | Wait about a minute: on your Mac or PC the page is stopped and loaded again by itself, and you are told. Nothing was pressed | machines |
| "PROCURATOR's own page reader failed on this page" (reader_fault) | A fault in PROCURATOR's reader on that page, not the website being slow. The same page fails the same way | Do not retry. `/webshot` still shows the page. Report it with the "reader line" number from the message; the Mac's worker log has the same line | machines |
| "I stopped the … page in the PROCURATOR browser" | The page watch stopped a page that ran away (processor, memory, or no answer for a minute) | It is open again on the same address. Ask the assistant to carry on; a step that was running did not finish | machines |
| A task stalls after `/webtask` | The continuation stalled | `/webcontinue ID` | tasks |
| "SECOND PRESS NOT OFFERED" / "unconfirmed" | A button may already have been pressed | Read "WHAT THE PAGE SHOWS" (sent within 45 s) or look (`/webshot`). `/webresolve` unblocks the browser; to have it pressed again, ask and approve the PRESS AGAIN card | approvals |
| "KEY REFUSED" / "KEY EXPIRES SOON" | A model provider refuses this server's key, or its expiry date is near | Replace the key on the server (the message gives the command), then `/keyexpiry PROVIDER YYYY-MM-DD` | settings |
| "chosen without seeing" / "NOT SEEN" on a card | The assistant could not look at a picture the step depends on | Look yourself (`/webshot`), or ask it to look again | approvals |
| Signed out / sign-in page | Session ended | "use the vault" (Face ID) or sign in at the machine | signin |
| CAPTCHA, "press and hold", bot check | Human check | You clear it (`/webtakeover` or at the machine), then say done | signin |
| "on the never-list" / "read only" | Site rule | Do it yourself, or see `/sitepolicy` | sites |
| "fields incomplete" | An entry did not stick; nothing was sent | It retypes; if it repeats, finish by takeover | tasks |
| Page "did not complete" | Slow page | Ask again; it retries a lighter read | browser |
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
