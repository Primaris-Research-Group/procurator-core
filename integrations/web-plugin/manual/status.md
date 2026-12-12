---
id: status
title: What is proven, tested and not proven (release 0.57.5)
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
| Dashboard cost with estimates, sources, per-model split | Tested | 0.56.0 |
| Dashboard (guide: /manual dashboard) | Partly proven | Dec 3 battery; its findings fixed in 0.56.1, security rows not yet run |
| Approval fingerprints (full hash), owner-socket check | Tested | Fixed in 0.55.2; proven once `/webstats` answers with the escape hatch off |
| `/stop`, `/stopall` | Tested | 0.51.21; human check pending |
| PRESS AGAIN card; the page read again 5, 15 and 45 s after a press | Tested | 0.56.1: lab page in real Chrome; not live |
| Refused-key and key-expiry warnings (`/keyexpiry`), injection-screen fallback | Tested | 0.56.1; no live refusal yet |
| Research reuse, Handover (0.57.2); Legal costs, site dialogs, credit wait (0.57.3); Install Manager: `/setup`, join code, password import, email tests, Phone page (0.57.4); API keys and import from the dashboard, Windows installer (0.57.5) | Tested | Not live; workers 1.7.30-1.8.1 |
| Page vision: figure mode reads a picture at its full size | Tested | 0.57.0, real Chrome; no live medical image yet |
| Routines: an approved step runs with fewer cards (`/manual routines`) | Tested | 0.57.0: test pages and a software passkey; none learned or run live |
| A machine that goes offline: last check-in and what was using it, no guessed cause | Tested | 0.57.0 |
| After the vault's password, verification is finished with you in chat (code choice, code, trust this device) | Tested | 0.56.1: replays; not yet on a live site |
| The vault opens its own browser without a first page read | Tested | 0.56.1; not yet live |
| Page watch on the Mac and PC: a page that runs away is stopped and reloaded | Tested | 0.56.1: lab pages in real Chrome; not yet live |
| Salesforce-built sites and pages in native shadow DOM: read, operated, signed in to | Tested | driver 0.46.0: a lab in real Chrome; not yet live |
| The read names the platform that drew a page (Salesforce, Microsoft, ServiceNow, SAP, Oracle) | Tested | marker pages only; only Salesforce has a lab |
| Credit applications refused; search typing and removals in an approved errand without extra cards | Tested | 0.56.1: unit tests; not live |
| A completed task keeps your Mac or PC browser open | Tested | 0.56.0-h1: unit tests; live check pending |
| Gmail and iCloud: read, search, draft, send after `/mailsend` | Proven | Daily use |
| Long emails in numbered review parts (up to 12,000 characters) | Tested | Mail 0.9.8; live send pending |
| iCloud attachments and sender name (relay 2) | Partly proven | Relay installed and Apple sign-in checked Dec 1; a sent attachment not recorded |
| Trash after `/mailtrash` | Tested | |
| Outlook reader in chat (Mac or PC browser) | Proven | Nov 30, Mac and PC |
| Outlook in background tasks | Partly proven | 0.52.6 path live Nov 30 |
| Outlook attachments and forwarded originals | Limit | Not built yet |
| Yahoo and AOL mail | Limit | Not built |
| Calendar events and reminders | Tested | No live record in the release notes |
| Text messages after `/smssend` | Not proven | |
| Phone calls after `/callapprove` (summary, transcript) | Proven | Real calls in Nov |
| Listen-in calls | Proven | Live by Nov 11 |
| Phone menus (keypad presses) | Tested | |
| Background tasks (`/jobs`), restart resume | Proven | Work-engine live gate passed (three tasks) |
| Twelve agents, routing to background tasks | Tested | Runs inside every background task |
| Task packets end to end, the Composer | Not proven | Never run end to end live |
| Code builds on your Mac or PC | Not proven | No recent live build recorded |
| Memory search, nightly summaries, matters | Tested | |
| Reading ChatGPT and Claude project files | Proven | Live Nov 4 |
| Library autosave (files you send) | Proven | Live by Nov 11 |
| Google Drive documents (whole-document reading) | Proven | Live reads in Nov |
| Google Search (`/gsearch`) | Proven | Deploy test runs a live search |
| ChatGPT and Claude mirror (`/sync`), remote connector | Not proven | First live sync not recorded |
| Library extras (Drive mirror, captions, encryption) | Tested | First real Drive mirror run not recorded |

## Browsing
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Reading pages on the Mac, the PC or the cloud browser | Proven | Live pilot Nov 29: 16 of 31 reading tasks passed (independent grader) |
| Forms, carts, bookings (write tasks) | Partly proven | Pilot: 3 of 9 write tasks passed; fixes in 0.53 to 0.55 pass the lab (all five batches); live rerun pending |
| Whole pilot (40 live tasks) | Partly proven | 19 of 40 independent grade, 17 of 40 owner's final; about 12 cents a task |
| PDF bills in the page | Proven | Mac, Nov 28 |
| Screenshots in Telegram (`/webshot`) | Partly proven | Works; fixed again in 0.53.2 |
| Open browser (any address) and 4 tabs | Tested | 0.54.3 to 0.54.5; live checks pending |
| Hour grids (duty hours) | Not proven | Never run live |
| Type-then-send on one card | Tested | 0.55.0 |
| Never-list on every page and redirect, no social sign-in | Tested | 0.55.1 |
| Bot checks and CAPTCHAs | Limit | Never solved by PROCURATOR; you clear them |

## Sign-ins and the vault
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Vault password sign-in with Face ID | Proven | Live Nov 25 (an Okta texted code and an institution field, earlier) |
| One-time code you send in chat (open browser) | Tested | 0.54.2; a live site still reported "signed in" too early (open issue VAULT-01) |
| Choosing where a code goes (text or email) | Partly proven | Reached the choice live; a full pass not recorded |
| Site passkeys | Not proven | Live passes not recorded |
| Emailed codes and links, authenticator keys | Not proven | |
| Patient-portal hops between sites | Not proven | |

## Machines, health and the rest
| Feature | Status | Evidence / what is missing |
|---|---|---|
| Mac and PC as browsers, your machines first, cloud fallback | Proven | Pilot on the Mac; Outlook on the PC |
| Health portals read on your home machine | Partly proven | A lab-results portal read live Nov 16 |
| Health grants, bookings, pharmacy | Not proven | |
| iPhone health pairing | Not proven | The iPhone app is not released |
| Home devices, social posts | Not proven | No real device or account connected |
| Cost per browser task (target 10 to 25 cents) | Proven | Pilot: $4.72 for 40 tasks |
| New installs for other people (installer, first passkey in Setup) | Partly proven | One member install Dec 3, by hand; the 0.57.0 fixes not yet run on a fresh server |

Ask about one row: `/manual find WORDS`, for example `/manual find passkeys`.
