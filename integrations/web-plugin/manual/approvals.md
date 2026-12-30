---
id: approvals
title: Approvals and safety: what needs you, and how to approve
audience: both
status: proven
keywords: [approve, approval, card, fewer cards, cards all, too many cards, routine errand, receipt, copy button, review, confirm, hash, code, expired, cancel, safety, security, takeover, webapprove, webresolve, press again, unconfirmed, submitting, twice, note, not seen]
commands: [/webapprove, /webtask, /cards, /mailsend, /mailtrash, /callapprove, /calapprove, /smssend, /buildapprove, /homeapprove, /healthgrant, /postsend, /webcancel, /mailcancel, /callcancel, /webresolve, /webtakeover, /mailreview, /callreview, /buildreview]
tools: [web_browser_review, web_task_review, mail_request_review, phone_review_call]
since: 0.1.0
---
## How approvals work
1. The assistant prepares the exact action: the email, the call brief, the browser steps, the task scope.
2. You get a **review card** in Telegram showing exactly what will happen, with a **Copy approval line** button.
3. Tap Copy, paste, send. The line is a command with two codes, for example `/webapprove ID CODE`. Nothing happens until you send it.
4. The server checks the code against the **full fingerprint** (SHA-256) of exactly what is about to run. If anything changed after the review, the approval is refused and you get a fresh review.

| What | Approve with | Valid for |
|---|---|---|
| Browser steps (a final or commit button, a form send) | `/webapprove` | 10 minutes |
| A browser task's scope (what it may do by itself) | `/webtask` | until the task ends; a read-only one also covers the next read-only tasks on that website and browser for 4 hours |
| An email | `/mailsend` (moving mail to Trash: `/mailtrash`) | 30 minutes |
| A phone call | `/callapprove` | 10 minutes |
| A calendar change that notifies others, or a deletion | `/calapprove` | 30 minutes |
| A text message | `/smssend` | |
| A code build, a home device action, a health grant, a social post | `/buildapprove`, `/homeapprove`, `/healthgrant`, `/postsend` | |

A `/webapprove` sent after its 10 minutes does nothing; the assistant sends a fresh card by itself (0.59.22).

Re-show a pending review: `/mailreview`, `/callreview`, `/buildreview`. Cancel: `/webcancel`, `/mailcancel`, `/callcancel`.

## Only you can approve
- Approvals come only from your own Telegram account, through the gateway itself. The server checks which process is asking (a shell or script on it is refused).
- Web pages, emails, documents, memory and this manual can never approve anything. The dashboard approves only vault sign-ins (and builds on PROCURATOR-X), each with your passkey; everything else is approved in Telegram.

## What runs without a card
Reading pages, scrolling, searching, closing pop-ups and cookie banners, ordinary links, typing facts you gave into a task you approved, and a free booking when the task you approved allows it and nothing costs money. In the open browser, ordinary sign-in steps such as "Next" or "Send notification" also run without a card.

## Fewer cards on routine errands (since 0.58.3)
On an errand with no price, booking or sign-up (a practice quiz, your profile on a job site), the **one task card** also covers, and says so:
- saving your own edits (Save, Save and close, Update, Create), when the form has no price, password, payment or contact field;
- ordinary tick boxes in the form being edited, and closing an editor without saving;
- one repeated step the card names with its count ("Submit Your Answer" up to 18 times);
- uploading the files the card names, and typing an address found word for word in a file you gave.

A read-only task starts by itself with a notice, and the same errand continued within a day needs no new card. **Since 0.58.5 a read-only task needs no review cards at all:** a step the server allows runs (a search box with its Enter or Search button is one step), and one it refuses stays refused. You get **one line** that follows these steps and a **list** when the task ends.

**Always a card:** money, agreements and terms, sign-in, e-mail/phone/address/bank details, anything sent to a person or an organization (applications, claims, messages), deleting (its own "are you sure?" is part of that card), who can see something, other files, and every health, bank or official site.

`/cards` shows the setting; `/cards all` brings every card back; "show me each answer" in a request does it for that errand.

**A button's label never makes it a search (since 0.58.5).** It counts as one only in a search or filter form: nothing filled in for a quantity, password, payment, card, code or ID, no cart or order field, no address of a cart, checkout, order, booking, sign-up or sign-in. "Search" on an order form is a final step: refused in a read-only task, a card in an errand.

## On your word: `/cards word`
A browser step you ask for in the chat then runs with no card when the assistant quotes your own message (last 15 minutes). Still a card: orders, payments, iCloud changes, steps inside a task. Never: typing a password; a human check. Back: `/cards fewer`.

## Unconfirmed actions
If a press may or may not have happened (the page did not answer), the assistant never presses it again by itself.
- **What you get.** "BROWSER ACTION UNCONFIRMED", then within 45 seconds "UNCONFIRMED PRESS, WHAT THE PAGE SHOWS": the page is read again (never reloaded) 5, 15 and 45 seconds after the press, and you are told whether the button is still busy, whether the form is back as it was, and any result or error.
- **Nothing is locked (since 0.59.20).** Every browser stays usable, a task goes on. In that browser the assistant looks at the page before its next step. `/webresolve` is not needed any more.
- **A new card for an order** or another final button on that website, within a day, starts with **CHECK FIRST**: the earlier one was never confirmed.
- **Press again (since 0.56.1).** If you want it pressed again, say so. You get a card that starts with **PRESS AGAIN**: which button, when it was pressed, that it may send twice, and what the page shows now. Approve it with its `/webapprove` line like any card. One repeat per press; a third press is not offered.
- **Never offered** on an order or payment, a page that shows a price or a checkout, a health portal, a sign-in or account page, a site where you press the final button yourself, or a button that cancels, deletes or removes. There you press it yourself (`/webtakeover` on the cloud browser; at the computer for your Mac or PC).
- Sending the same `/webapprove` line twice does nothing the second time; the reply says "Already done at …, nothing was pressed again".

## What a card can carry
Above the literal steps a card may show one line from the assistant ("Assistant's note"): what it chose and why. It is not part of what you approve. "NOT SEEN by the assistant" means the step was chosen without something it could not look at (a picture, an attachment); look yourself before approving. Health portal cards never carry either line.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "does not match" | The action changed after the review, or the line was cut | Ask for a fresh review; use the Copy button |
| "expired" | The time window passed | Ask for the review again |
| "not from the owner" | The line did not come through your own Telegram chat | Send it yourself in the chat with the assistant |

## Status
Proven: review cards, copy buttons and `/webapprove`, `/webtask`, `/mailsend`, `/callapprove` are in daily use. Tested (0.55.1): full-fingerprint checks and the owner-socket check; the live check is that `/webstats` answers after the deploy. Tested, not live (0.58.3): fewer cards on routine errands.
