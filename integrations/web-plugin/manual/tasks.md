---
id: tasks
title: Errands on websites: browser tasks, forms, carts, bookings
audience: both
status: partly proven
keywords: [browser task, errand, form, fill form, cart, purchase, buy, booking, appointment, reservation, submit, autonomous, research, exact, spend cap, card, task scope, hour grid, webtask, webcontinue, spendcap]
commands: [/webtask, /webcontinue, /webpause, /webstop, /webcancel, /webapprove, /spendcap, /spendcard, /siteauto, /webfacts, /webspeed]
tools: [web_task_prepare, web_task_review, web_task_step, web_task_complete, web_task_playbook, web_browser_prepare, web_browser_review, web_grid_fill]
since: 0.5.0
---
## What it does
A browser task is a job on one website with a scope you approve once. Three kinds:
- **research**: read-only lookups. Never adds to a cart, books, signs in, uploads or submits.
- **autonomous**: errands that buy, book or submit, inside facts, options, limits and a spend limit you approve.
- **exact**: only the fields and buttons listed.

## How to use it
1. Ask: "Book the 9:30 AM slot at the clinic next Tuesday" or "Fill the absence form with my dates".
2. You get the task scope as a card. Approve with `/webtask` (the reply says started, finished or could not start).
3. Routine steps run by themselves. A final or commit step (order, pay, send, submit) comes as its own card: `/webapprove`. A form's entries and the button that sends them can come as **one** card (0.55.0).
4. Control a task: `/webpause`, `/webcontinue ID`, `/webstop`, `/webcancel`. If `/webcontinue` says the task is already being worked on, wait: after 15 minutes it can be started again.
- Money: `/spendcap AMOUNT` is the most one purchase may cost; `/spendcard 1234 5678` limits which cards (last 4 digits) may be used. An order above the cap cannot be approved for the assistant to press; you press it yourself (`/webtakeover`) or raise the cap.
- `/siteauto SITE on` lets tasks on a saved login start without `/webtask` (the final submit still gets a card).
- **Ruling something out (since 0.56.1):** say it with the errand ("set pickup, don't add anything, don't order"). The task card then lists only what the task may do, adds "It will NOT: …", and the server refuses adding to the cart or going to checkout inside that task.
- **A long text in a form (since 0.56.6):** a letter, a statement or an answer of several paragraphs goes into the form's box in one entry, up to 50,000 characters, with its paragraphs. The card for it shows the length, how the text starts and ends and a fingerprint; the full text arrives as a file just before the card, and your approval covers exactly that text. The entry replaces what the box holds. If the box has its own limit and the text is longer, nothing is typed and you are told both numbers.
- `/webfacts` lists the names of your saved form facts (address, phone); values are filled on the server and never shown to the model.
- `/webspeed` runs routine steps on a cheaper model.

## Status
- Partly proven: in the live pilot 3 of 9 write tasks passed. The approval economy, overlays, "did it happen" checks and custom dropdowns were fixed in 0.53 to 0.55 and pass the lab; the live rerun is pending.
- Tested: a task's "never" limits on the card and enforced (0.56.1; not yet run on a live shop).
- Tested: one card for entries plus their send button (0.55.0); a button that sends typed entries is always reviewed unless every entry is a fact you gave (0.55.1).
- Tested: a long text in a form's box, whole and read back, with its file and card (0.56.6; not yet run on a live site).
- Not proven: hour grids (duty-hour forms) have never run live.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| Task approved, nothing happens | The continuation stalled | `/webcontinue ID` (after 15 minutes if it says it is already being worked on) |
| "SECOND PRESS NOT OFFERED" | That button was already pressed on this page | Read the result. If it never went through, ask for it to be pressed again: you get a PRESS AGAIN card (`/manual approvals`) |
| "Approval does not match this exact …" | The step changed after the review, or the line was cut | Ask for a fresh review |
| "A fresh Telegram review is required" | More than 10 minutes passed | Ask for the review again |
| "fields incomplete" | An entry did not take or could not be read back | Nothing was sent; it re-reads and types again |
| "text_too_long" | The text is longer than one entry takes (50,000 characters) or than the box itself takes | Nothing was typed. Shorten the text, or paste it yourself |
| "could not be delivered to the owner for review" | The file with a long entry's full text did not reach your chat | No card was sent and nothing was typed; ask for the review again |
| "too large for a complete browser review" on a form that holds a long text | That machine's browser driver is older than 0.46.2 | Press the button yourself, or update the worker on that machine (`/manual machines`) |
| "over your per-purchase cap" | The total is above `/spendcap` | Raise the cap or buy it yourself |

## Limits
Never pays with a card outside `/spendcard`; never types card or identity numbers; health portals are read-only.
