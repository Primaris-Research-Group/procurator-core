---
id: routines
title: Routines: a step you approved many times runs with fewer cards
audience: both
status: tested
keywords: [routine, routines, fewer cards, learn, learned, repeat, repetitive, without a card, quiz, practice questions, submit your answer, standing permission, level 1, level 2, receipt, pause routine, allow list, less approvals, too many cards]
commands: [/routines, /routine]
tools: [web_browser_review]
since: 0.57.0
---
A **routine** is your standing permission for ONE low-stakes step on ONE kind of page of ONE website, for example "press Submit your answer on a practice-quiz question page". It is learned from cards you approved, saved by you on the dashboard with your passkey, and it never covers anything else on that site.

## How one comes to exist
1. Turn Routines on and add the website: dashboard › **Routines** (both need your passkey). New installs start with it off.
2. Work as usual. When you approve the **same step 3 times in one clean run** (no change to a card, nothing declined, no error, no bot check), you get one message: "Save this as a routine?" with a dashboard link.
3. The offer page shows the step, the cards it came from and what was kept (never the questions, answers or anything typed). Save it with your passkey, or decline (`/routine offer ID no`).

## What a routine does
| Level | What you get |
|---|---|
| 1 (default) | One card starts each run. Approve it and the same step runs without a card for the rest of that run. |
| 2 (your choice per routine) | No card. One status line in Telegram, updated in place. |

Every press is checked first, and all eight checks must pass: same website and kind of page · same control, with today's class · only the kinds of fields it was learned with · no new button in the form · nothing on the never list · no page error and nothing addressed to an assistant · switched on, not expired, inside its limits, in a browser you are using · the assistant did not mark the step unsure. One failure and that step comes as an ordinary card that says which check failed.

A run ends after 10 minutes without a press, when the browser closes, or at the press limit. You then get a **receipt**: how many presses, on which pages, and a link to every press with its checks.

## It goes back to cards by itself
Two failed checks in one run, a page error, a bot check, an unconfirmed press, or a card you decline (declining also pauses the routine). Limits: presses per run (default 40), runs per day (5), expiry (30 days, renewed on the dashboard).

## Never, whatever you save
Paying, ordering, booking, sending or posting to people, signing in, deleting or cancelling, account and security settings, uploads, signatures and attestations, claiming credit, ending or grading an exam, filings, timesheets and other records people rely on. Banks, brokerages, payment apps, health portals, government sites, mail and messaging, payroll and school record sites cannot be put on the list at all.

## Commands
- `/routines` lists the switch, the websites, each routine and waiting offers. `/routines off` stops all of them at once.
- `/routine NAME` shows one routine and its last runs. `/routine NAME pause` puts its step back on cards; `/routine NAME delete` removes it.
- Telegram can only **tighten**. Turning Routines or a routine back on, a higher limit, level 2, a new website and saving an offer are done on the dashboard, each confirmed with your passkey for that exact change.
- The assistant cannot create, change or list routines. It only learns from the answer of `web_browser_review` that a step ran without a card.

## Status
Tested (0.57.0): learning, both levels, all eight checks, the brakes, the passkey rule and the settings page, on test pages and a software passkey. **Not proven live**: no routine has yet been learned or run on a real website.

## Limits
- Chat browser steps only: not inside a browser task (`/webtask` has its own scope) and not in a browser a background job holds. Inside a task, since 0.58.3 the task card itself covers saves of your own content and one repeated step on a routine errand (`/manual approvals`).
- Only while you are using the chat ("attended"); nothing runs on a schedule.
- A new page layout or a renamed button means the checks fail and cards come back; save a new routine from the next clean run.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| No offer after many approvals | Routines is off, the site is not on the list, or the run was not clean | Dashboard › Routines; `/routines` shows the switch and list |
| "Routine … did not run this: …" on a card | A check failed; the card names it | Approve or decline the card as usual |
| "back to cards for this run" | A brake stopped the run | Nothing; the next run starts fresh |
| "needs your passkey" | The change lets more run without a card | Open the dashboard link and confirm there |
