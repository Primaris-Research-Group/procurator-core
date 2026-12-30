---
id: tasks
title: Errands on websites: browser tasks, forms, carts, bookings
audience: both
status: partly proven
keywords: [browser task, errand, form, fill form, fewer cards, repeated step, quiz answers, save my profile, cart, purchase, buy, booking, appointment, reservation, submit, autonomous, research, exact, spending cap, card, task scope, hour grid, webtask, webcontinue, spendcap]
commands: [/webtask, /cards, /webcontinue, /webpause, /webstop, /webcancel, /webapprove, /spendcap, /spendcard, /siteauto, /webfacts, /webspeed]
tools: [web_task_prepare, web_task_review, web_task_step, web_task_complete, web_task_playbook, web_browser_prepare, web_browser_review, web_grid_fill]
since: 0.5.0
---
## What it does
A browser task is a job on one website with a scope you approve once. Three kinds:
- **research**: read-only lookups. Never adds to a cart, books, signs in, uploads or submits. No review cards (0.58.5): dates, guests and price ranges go into a search form; never into a birth-date, card, code, phone or ID box.
- **autonomous**: errands that buy, book or submit, inside the facts, options and limits you approve.
- **exact**: only the fields and buttons listed.

## How to use it
1. Ask: "Book the 9:30 AM slot at the clinic next Tuesday" or "Fill the absence form with my dates".
2. You get the task scope as a card. Approve with `/webtask` (the reply says started, finished or could not start).
3. Routine steps run by themselves. A final or commit step (order, pay, send, submit) comes as its own card: `/webapprove`. A form's entries and the button that sends them can come as **one** card (0.55.0).
   - **Fewer cards (since 0.58.3):** on an errand with no price, booking or sign-up the task card also covers your own saves, ordinary ticks and one repeated step it names (quiz answers); read-only tasks start by themselves on any browser (0.58.4). `/cards all` undoes it: `/manual approvals`.
4. Control a task: `/webpause`, `/webcontinue ID`, `/webstop`, `/webcancel`. If `/webcontinue` says the task is already being worked on, wait: after 15 minutes it can be started again.
- Money: every order or payment comes to you as a card with the total the page shows; there is no spending cap or limit (0.59.14). An amount you name ("under $60") goes with the errand as your words. `/spendcard 1234 5678` limits which cards (last 4 digits) may be used.
- `/siteauto SITE on` lets tasks on a saved login start without `/webtask` (the final submit still gets a card).
- **Ruling something out (since 0.56.1):** say it with the errand ("set pickup, don't add anything, don't order"). The task card then lists only what the task may do, adds "It will NOT: …", and the server refuses adding to the cart or going to checkout inside that task.
- **A long text in a form (since 0.56.6):** a letter goes into the box in one entry, up to 50,000 characters. The card shows its length, start, end and fingerprint, the full text arrives as a file first, and your approval covers exactly that text. If the box takes less, nothing is typed and you get both numbers.
- `/webfacts` lists the names of your saved form facts (address, phone); values are filled on the server and never shown to the model.
- `/webspeed`: routine steps on a cheaper model.
- **Hand-off (since 0.58.1):** a task that starts without `/webtask` (`/siteauto`, a read-only approval), and an errand the chat has stepped three times in a row (0.58.2, twice a task at most), go to that worker; your chat reports when it stops and refuses steps meanwhile. Health reads stay in the chat; `/webspeed off` turns it off.
- **Long errands (since 0.57.8):** the worker goes on in rounds until the list is done, a step needs you, or the steps run out, with one line between rounds ("still working, 50 of 180 steps used"). A chat turn that fails mid-task is taken up again, three times at most. A run with no step for 15 minutes is told to you once. `/jobs` and `/job` say where a task stands.
- **A locked Mac (since 0.58.5):** behind the lock screen the Mac reads pages but cannot click. After two such failures in a row the task pauses and you get **one** message, "BROWSER TASK PAUSED … the Mac's screen looks locked". Unlock it and say continue (or `/webcontinue ID`). If the message offers it, send `/webstop ID` and say "do it on the PC" or "in the cloud browser": the assistant starts the task again there. A read-only task on a public page may move to the cloud browser by itself (never a signed-in, health or home-only site); the answer names both browsers.

## Status
- Partly proven: 3 of 9 write tasks passed in the live pilot; the fixes in 0.53 to 0.55 (cards, overlays, "did it happen" checks, dropdowns) pass the lab; live rerun pending.
- Tested: a task's "never" limits on the card and enforced (0.56.1; not yet run on a live shop).
- Tested: one card for entries plus their send button (0.55.0); a button that sends typed entries is always reviewed unless every entry is a fact you gave (0.55.1).
- Tested: a long text in a form's box, whole and read back, with its file and card (0.56.6; not yet run on a live site).
- **Shopping lists (since 0.57.9):** each product is opened by its link and added on its own page; the cart is opened once, at the end. `bash bin/web-task-report.sh ID` shows each step's seconds.
- Tested, not live: worker rounds (0.57.8), hand-off (0.58.1), fewer cards (0.58.3), the locked-Mac pause (0.58.5; simulated, never on a real locked Mac).
- Not proven: hour grids (duty-hour forms) have never run live.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| Task approved, nothing happens | The continuation stalled | `/webcontinue ID` (after 15 minutes if it is already being worked on) |
| "BROWSER TASK STOPPED … no step for 15 minutes" | The run working on it went quiet (a restart, a hung session) | Answer if you were asked something; otherwise `/webcontinue ID`. Your approval still stands |
| "SECOND PRESS NOT OFFERED" | That button was already pressed here with the same entries | Read the result; if it never went through, ask for a PRESS AGAIN card (`/manual approvals`) |
| A save or quiz answer came as a card | The errand has a price, booking or sign-up, its count is used up, the site rejected it twice, or `/cards all` is on | Approve it; `/cards` shows the setting |
| "Approval does not match this exact …" | The step changed after the review, or the line was cut | Ask for a fresh review |
| "A fresh Telegram review is required" | More than 10 minutes passed | Ask for the review again |
| "fields incomplete" | An entry did not take or could not be read back | Nothing was sent; it re-reads and types again |
| "text_too_long" | The text is longer than one entry takes (50,000 characters) or than the box itself takes | Nothing was typed. Shorten the text, or paste it yourself |
| "could not be delivered to the owner for review" | The file with a long entry's full text did not reach your chat | No card was sent and nothing was typed; ask for the review again |
| "A long page: 120 of its N buttons, boxes and links were read" on a card | The page holds more than one read lists | Look at the page or the picture, then approve. Nothing is refused for its size |
| "unnamed_button" | An icon without words on a long page: its row is not known yet | It looks at the page first; name the row if it asks |
| "Unsupported text or length: FIELD …" | One field the assistant sent is longer than the server takes; the message names it, its limit and the length sent | Nothing ran; it shortens that field and sends again |

## Limits
Never pays with a card outside `/spendcard`; never types card or identity numbers; health portals are read-only.
