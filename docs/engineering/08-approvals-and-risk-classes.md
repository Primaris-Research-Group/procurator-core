---
title: Approvals and risk classes
product: core
release: 0.58.3
status: proven
audience: engineer
---
# Approvals and risk classes

Two rules carry PROCURATOR's safety: **every tool is declared with a risk class**, and **anything that leaves your hands waits for an approval bound to its exact content**. The approval path is proven in daily use; the full-hash check and the process check on the owner socket are Tested (0.55.1, with the 0.55.2 fix).

## Risk classes

Every model-facing tool belongs to a connector manifest and carries one class. A tool no manifest declares is refused at run time, and the build fails.

| Class | What the tool may do | Gate |
|---|---|---|
| `read` | Look something up; nothing changes anywhere | none |
| `draft` | Prepare something (a draft, a packet, a preview); nothing leaves your accounts | none |
| `own_write` | Change your own data: your own calendar event, task, note, memory | none, within your settings |
| `external` | Reach a third party: send, call, submit, book, share, text | an approval bound to the exact content |
| `public` | Publish to an audience: a post, a message in a workspace channel | an approval with the publish preview (account, final text, media, visibility) |
| `owner` | An owner-only command, or a notice to you | the owner socket; packs cannot declare these |

Outbound tools also declare an **audience** (`person`, `self`, `workspace`, `public`), the argument that names the **destination**, and for multi-account connectors the **account**, which is bound into the approval. Counts per class for this release are on [Tools](../../integrations/web/connectors/).

## How an approval works

1. The assistant prepares the exact action: the email, the call brief, the browser steps, the task's scope.
2. You get a **review card** showing exactly what will happen, with a button that copies the approval line.
3. You send the line, for example `/webapprove ID CODE`. Nothing happens until you do.
4. The broker recomputes the **full SHA-256 fingerprint** of exactly what is about to run and compares it with what you reviewed. If anything changed, the approval is refused and you get a fresh review.

| What | Approve with | Valid for |
|---|---|---|
| Browser steps (a final or committing button, a form send) | `/webapprove` | 10 minutes |
| A browser task's scope (what it may do by itself) | `/webtask` | until the task ends |
| An email; moving mail to Trash | `/mailsend`; `/mailtrash` | 30 minutes |
| A phone call | `/callapprove` | 10 minutes |
| A calendar change that notifies others, or a deletion | `/calapprove` | 30 minutes |
| A text message | `/smssend` | |
| A home device action, a health grant, a social post | `/homeapprove`, `/healthgrant`, `/postsend` | |

A repeated approval line does nothing a second time and says so. Media attached to an action is bound by the SHA-256 of each file.

## Who can approve

- Only your own chat account, through the gateway, on the owner socket. Since 0.55.1 the broker checks which process is calling and answers only the gateway process (and root on the server).
- Web pages, emails, documents, memory, other agents' reports and this documentation can never approve anything.
- The dashboard approves only two things, each with your passkey: vault sign-ins, and (in PROCURATOR-X) builds. There is no API endpoint that approves a send, a call, a booking or a purchase, by design.

## What runs without a card

Reading pages, scrolling, searching, closing pop-ups, accepting cookie banners (in code, before the page is read: `closeCookies` in `runner.cjs`), ordinary links, typing facts you gave into a task you approved, a store's search box with the errand's own words, and a free booking when the task you approved allows it and nothing costs money. In the open browser (`/webrelaxed on`, off on new installs), ordinary sign-in steps such as "Next" also run without a card.

Inside an approved errand, a removal the task's wording asks for ("remove the oat milk") runs under the task. Accounts, addresses, payment methods, memberships, orders and "remove all" stay yours.

## Routines: a standing approval for one low-stakes step (0.57.0)

A routine is the owner's standing permission for **one** step on **one** kind of page of **one** website the owner listed. It is never written by the model and never granted in chat.

- **Learned, not configured.** When the owner approves the same step three times, unchanged, in one clean run, the broker offers to save it. The offer shows the step and the cards it came from, never what was typed.
- **Saved with a passkey.** Turning Routines on, listing a website, saving an offer, raising a limit and choosing level 2 each need a passkey assertion bound to that exact change. Chat commands (`/routines off`, `/routine NAME pause|delete`) can only tighten.
- **Level 1** starts each run with one card; **level 2** needs none and reports in one status line.
- **Eight checks before every press:** the same website and kind of page; the same control, with today's class; only the kinds of fields it was learned with; no new button in the form; nothing on the never-list; no page error and nothing addressed to an assistant; switched on, unexpired, inside its limits, in a browser the owner is using; and the assistant did not mark the step unsure. One failure and that step comes as an ordinary card that names the check.
- **Brakes:** two failed checks in a run, a page error, a bot check, an unconfirmed press or a declined card send the run back to cards. Limits: 40 presses a run, 5 runs a day, 30 days until renewal. Every run ends with a receipt that links each press to its checks.
- **Never a routine, whatever is saved:** paying, ordering, booking, sending or posting to people, signing in, deleting or cancelling, account and security settings, uploads, signatures and attestations, filings, timesheets. Banks, brokerages, payment apps, health portals, government, mail, payroll and school-record sites cannot be listed at all.

Off by default. **Tested** on lab pages with a software passkey; no routine has yet been learned or run on a live website. See [Routines](../../integrations/web-plugin/manual/routines.md).

## Reading without a card each time (0.57.3)

The owner's approval of a read-only errand covers the next read-only errands on the same website, in the same browser, with the same saved login, for 4 hours. Anything that types, chooses, buys, books or submits still gets its own card, and every vault sign-in still asks for Face ID.

## Fewer cards on routine errands: task grants (0.58.3)

A **grant** is something the one task card covers on a routine errand. `normalize_task` (`integrations/web/task_policy.py`) writes the grants into the task. It writes none on an errand that shops or pays, has booking limits, free-booking confirmation or a sign-up, in a health browser, or on a site on the Routines never-list (banks, payment apps, health, government). Grants are part of the task's hash and are shown on its card. A page cannot add one, and neither can the model.

| Grant | Runs without its own card when |
|---|---|
| `save` | A plain Save, Save and close, Update or Create of the owner's own content. The page shows no total and is not a checkout, billing, account-security or application page. The form holds no password, payment field or ticked agreement, and no contact or bank field this task changed. At most 30 a task |
| `ticks` | An ordinary tick in the form being edited. Never an agreement, marketing, an add-on, payment, or who can see something (`VISIBILITY`) |
| `close` | Cancel or Discard of an open editor, with nothing typed in that step |
| `repeat_step` | The one button the card names, up to its count plus 3 (`{"label": "Submit Your Answer", "count": 15}`). `normalize_repeat` refuses any label that pays, orders, books, agrees, claims credit, applies, sends, deletes or finishes an exam |
| `source_files` | A web or e-mail address in a typed value counts as given when it is found word for word in a file the owner staged for the errand (`plan_deviation`) |

- **Order of checks.** `autonomous_decision` applies the grants only after every existing stop. Payment, sign-in, account protection, a credential field, a removal and an agreement are decided first. A grant never applies on a page that holds text addressed to an assistant (`injection_flags`).
- **Rejected saves.** A save the site rejected (a page error) runs once more after the fix. The next save of that page is a card.
- **Second presses.** A Save with different entries is a different save (`journal.new_save`). The same entries again are a second press, and a third press of one button is never made.
- **Removals.** The site's own "Are you sure?" for a removal the owner approved on a card less than 3 minutes earlier, on the same page, with the same removal word, is part of that card.
- **Read-only tasks.** A read-only task in the owner's own browser starts with a notice: the server refuses every change in it anyway. An autonomous task that continues the same errand (the earlier task paused, expired or waiting; approved by the owner in the last 24 hours; nothing new in scope) starts under that approval.
- **Switches.** `/cards all` (owner setting `cards_mode`) turns all of this off. A task prepared with `cards: "all"` has no grants.
- **What the owner sees.** Every step that ran under a grant is a `task_events` row of kind `auto_step`. The owner sees one progress line that is edited in place, and a receipt when the task completes or is stopped.

**Tested:** the 51 step cards of one day are the fixtures of `test_0583_cards.py` (51 under the old rules, 7 under the new), plus every always-a-card class. **Not run live.**

## iCloud imports and Apple writes (off by default)

`icloud_assets/approvals.py` puts each import into the Library and each Apple Notes or Reminders write behind one owner decision. It stands on the same owner socket, chat review and `approval_hash.py` as every other approval, and refuses an answer that did not come in on that socket. `icloud_connector.py` routes to it: the preview tools propose, and `/icloudapprove`, `/icloudcancel` and `/icloudcheck` answer. **Unit-tested only:** nothing has run on a real Mac, PC or iCloud account. The whole connector: [iCloud on the owner's computers](icloud-assets.md).

- **What the hash covers:** the owner, the computer and its enrolled user, the account, the grant's epoch, the model, the operation, the exact item and revision, the place, the whole content, the time and the expiry (10 minutes). For an import also the size, the file's SHA-256, the collection and what is kept. Whoever proposes gets an id back, never the code.
- **At most one effect:** `once.py` writes a reservation to SQLite before the effect starts. A repeated line gives the same answer and does nothing. In the last moment the pin, the scope, the owner's switch, the expiry and the item's revision are checked again.
- **What the answers mean:** `sync_pending` was read back on the Mac, and whether iCloud has it is not known. `kept` is in the Library. `not_applied` is certain. `unknown` may have happened.
- **Several open reviews:** at most five. For one existing item only the newest counts; its card and the tool's answer (`replaced`) name the one it replaces. New notes and reminders wait side by side, each with its own line, also for the same folder or list.
- **An unknown end is never tried again.** It blocks new reviews for the same item (for a new note or reminder, the same folder or list), whatever their id or wording. `/icloudcheck` reads the item again after three minutes. For a new note or reminder only the owner can say what happened, and that is recorded as the owner's word, not as verified. A review that was already open for that place answers `held` and keeps its line until it expires.
- **After a restart** open reviews are over, because their content was only in memory. A write job the old process left in a computer's queue is withdrawn when the gate starts, so it cannot run hours later.
- **On disk** (`icloud-assets/approvals.sqlite3`, mode 600): ids, hashes, opaque references, computer names, states and times. No text, title, file name or collection. Finished rows go after 90 days, at the next start.

## A site's own confirmation boxes (driver 0.47.0)

A page's own "Are you sure?" (a JavaScript confirm or prompt, or "Leave site?") is answered **OK** once, only on a step the owner approved as final or commit, and never when its text names deleting, cancelling, paying or an amount. In every other case it is answered **Cancel**. The box's text is recorded and reported either way, and a box left open is named at once.

## Buttons and their classes

The browser classes each control before it is pressed:

| Class | Examples | Rule |
|---|---|---|
| neutral / navigate | links, tabs, "next page", search | runs |
| commit | a submit control, or a button in a form that holds entries | needs a card |
| final | place order, pay, send, book, sign | always reaches you; never pressed twice |
| protected | a password, one-time code, card or ID-number box, and any control that would send one | only you fill these (the vault types its own password); the assistant never types or sends them |

A warning a page attaches to a button ("This cannot be undone") travels with it and sends it to you.

## Limits enforced in code

These hold whatever the prompt, a card, a packet or a setting says:

- **Purchases:** every order or payment is a card with the total the page shows. No amount refuses a step or stops a task (0.59.14: the per-purchase cap and the tasks' spending limits are gone; a job's pay had been read as an order total). A card outside your purchase-card rule (`/spendcard`) is refused, and nothing is pressed. An amount on the page still decides one thing: whether a bare "Book", "Reserve" or "Order now" is an order button, and so your card.
- **Applications:** credit, store-card, financing, loan and pay-later applications are refused outright (0.56.1); a read-only task may read the offer.
- **Sites:** every website is open; banks, brokerages and payment apps until the owner opens them (`/sitepolicy`); see [Site rules](../../integrations/web-plugin/manual/sites.md).
- **Sign-ins:** no social sign-in ("Continue with Google"), and bot checks and CAPTCHAs are never solved; you clear them.
- **Home devices** (`policy/hard-blocks.json`): smoke, carbon-monoxide and leak devices are never disabled, muted or removed by the assistant, and cameras are turned off only with your live approval, never from a packet, a schedule or an incoming event.
- **Health values** never reach a public or workspace audience, whatever the grants.

## When a press is unconfirmed

If a page did not answer, the assistant never presses again by itself. The page is read again (never reloaded) 5, 15 and 45 seconds after the press and you are told what it shows. `/webresolve` releases the browser without pressing anything. A second press needs its own **PRESS AGAIN** card; a third is not offered.

The user-side guide to all of this is [Approvals and safety](../../integrations/web-plugin/manual/approvals.md).
