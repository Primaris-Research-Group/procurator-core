---
id: status
title: What is proven, tested and not proven (release 0.59.14)
audience: both
status: reference
keywords: [status, proven, tested, not proven, works, does it work, supported, limits, what works, reliability, pilot, benchmark]
commands: [/manual]
tools: [procurator_manual]
since: 0.56.0
---
Status words are explained in `/manual about`. "Live" means on real accounts and real machines. Dates are 2026.

## Everyday use
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Chat in Telegram, review cards, copy buttons | Proven | Daily use since Nov |
| Dashboard usage: tokens | Proven | Within 3% of the provider consoles, Nov 26 to Dec 2 |
| Dashboard cost: estimates, sources, per model | Tested | 0.56.0 |
| Dashboard (guide: /manual dashboard) | Partly proven | Dec 3 battery, findings fixed; security rows not run |
| Approval fingerprints, owner-socket check | Tested | 0.55.2 |
| `/stop`, `/stopall` | Tested | 0.51.21; human check pending |
| "Continue as YOU" (Google); cookie banners accepted | Tested | 0.59.14: real Chrome, stand-in pages; not live |
| A reply over budget handed to an agent (`/assign`) | Tested | 0.59.11; not live |
| PRESS AGAIN card; the page read again 5, 15 and 45 s after a press | Tested | 0.56.1: lab page in real Chrome; not live |
| Key-expiry warnings (`/keyexpiry`), injection-screen fallback | Tested | 0.56.1 |
| Handover with Codex; `/handover send`, `brief` (0.57.10) | Partly proven | Codex live Dec 12, 14; others not live |
| 0.57.2 to 0.58.5: research reuse, Legal costs, site dialogs, Windows installer, heavy research asked first, fewer cards, locked-Mac pause | Tested | Not live; the lock pause simulated |
| Page vision: a picture at full size; an offline machine's last check-in | Tested | 0.57.0; no live medical image |
| Routines: fewer cards for an approved step (`/manual routines`) | Tested | 0.57.0: test pages; none run live |
| After the vault's password, verification finishes in chat (code choice, code, trust this device) | Tested | 0.56.1: replays; not live |
| The vault opens its own browser without a first page read | Tested | 0.56.1; not yet live |
| Page watch on the Mac and PC | Tested | 0.56.1: lab pages |
| Salesforce sites and native shadow DOM: read, operated, signed in to | Tested | driver 0.46.0: a lab; not yet live |
| The read names a page's platform (Salesforce, Microsoft, ServiceNow, SAP, Oracle) | Tested | marker pages only; only Salesforce has a lab |
| Credit applications refused; errand search typing and removals need no extra cards | Tested | 0.56.1; not live |
| A completed task keeps your Mac or PC browser open | Tested | 0.56.0-h1: unit tests; live check pending |
| Gmail and iCloud: read, search, draft, send after `/mailsend` | Proven | Daily use |
| Long emails in numbered review parts (up to 12,000 characters) | Tested | Mail 0.9.8; live send pending |
| iCloud sending through the relay (relay 4) | Partly proven | Live Dec 23; stress-tested on stand-ins |
| Trash after `/mailtrash` | Tested | |
| Outlook reader in chat (Mac or PC browser) | Proven | Nov 30, Mac and PC |
| Spanish Outlook; two Outlooks; school Gmail (Google sign-in) | Tested | 0.59.2; not live |
| Outlook in background tasks | Partly proven | 0.52.6 path live Nov 30 |
| Outlook attachments and forwarded originals | Limit | Not built yet |
| Gmail, Yahoo, AOL by app password: read (0.57.4), send (0.58.6) | Partly proven | Gmail reading live Dec 22 on a new server; sends not live |
| Calendar events and reminders | Tested | No live record |
| Slack, read only | Tested | Not live |
| Text messages after `/smssend` | Not proven | |
| Phone calls after `/callapprove` (summary, transcript) | Proven | Real calls in Nov |
| Listen-in calls | Proven | Live by Nov 11 (keypad presses: tested) |
| Calls and voicemail on a new server, in Spanish | Proven | Dec 23; orders by phone: tested |
| Background tasks (`/jobs`), restart resume | Proven | Work-engine live gate passed (three tasks) |
| Twelve agents, routing to background tasks | Tested | Runs inside every background task |
| Spanish (`/language es`): chat, cards, installers, setup, dashboard | Partly proven | One new owner, Dec 22; no fluent review |
| Task packets end to end, the Composer | Not proven | Never run end to end live |
| Code builds on your Mac or PC | Not proven | No recent live build |
| Reading ChatGPT and Claude projects | Proven | Live Nov 4 |
| Library autosave (files you send) | Proven | Live by Nov 11 |
| Any file into the chat; memory search, nightly summaries, matters | Tested | |
| Google Drive documents, read whole | Proven | Live in Nov |
| Google by one sign-in (new server) | Tested | Calendar live Dec 23 |
| Google Search (`/gsearch`) | Proven | Deploy test runs one live |
| ChatGPT and Claude mirror (`/sync`), remote connector | Not proven | First live sync not recorded |
| Library extras (Drive mirror, captions, encryption) | Tested | No real mirror run |

## Browsing
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Reading pages on the Mac, the PC or the cloud browser | Proven | Live pilot Nov 29: 16 of 31 reading tasks passed |
| Forms, carts, bookings (write tasks) | Partly proven | Pilot: 3 of 9 passed; fixes in 0.53 to 0.55 pass the lab; live rerun pending |
| Whole pilot (40 live tasks) | Partly proven | 19 of 40 independent grade, 17 of 40 owner's final |
| PDF bills in the page | Proven | Mac, Nov 28 |
| Screenshots in Telegram (`/webshot`) | Partly proven | Works; fixed again in 0.53.2 |
| Open browser (any address) and 4 tabs | Tested | 0.54.3 to 0.54.5; live checks pending |
| Hour grids (duty hours) | Not proven | Never run live |
| Type-then-send on one card | Tested | 0.55.0 |
| Closed websites, on every page and redirect | Tested | 0.55.1 |
| Bot checks and CAPTCHAs | Limit | Never solved by PROCURATOR; you clear them |

## Sign-ins and the vault
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Vault password sign-in with Face ID | Proven | Live Nov 25 (an Okta texted code and an institution field, earlier) |
| One-time code you send in chat (open browser) | Tested | 0.54.2; a live site still reported "signed in" too early (VAULT-01) |
| Choosing where a code goes (text or email) | Partly proven | Choice reached live; full pass not recorded |
| Site passkeys | Not proven | Live passes not recorded |
| Emailed codes and links, authenticator keys | Not proven | |
| Patient-portal hops between sites | Not proven | |

## Machines, health and the rest
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Mac and PC as browsers, your machines first, cloud fallback | Proven | Pilot on the Mac; Outlook on the PC |
| Health portals read on your home machine | Partly proven | A lab portal read live Nov 16 |
| Health grants, bookings, pharmacy | Not proven | |
| iPhone health pairing | Not proven | The iPhone app is not released |
| Home devices, social posts | Not proven | None connected yet |
| Cost per browser task (target 10 to 25 cents) | Proven | Pilot: $4.72 for 40 tasks |
| New installs for other people (installer, first passkey in Setup) | Partly proven | One member install Dec 3, by hand; CI installs on every push; no second member yet |

Ask about one row: `/manual find passkeys`.
