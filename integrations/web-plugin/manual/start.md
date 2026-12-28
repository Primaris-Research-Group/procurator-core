---
id: start
title: Start here: what PROCURATOR is and how to talk to it
audience: both
status: proven
keywords: [what is procurator, how does procurator work, how do you work, what are you, getting started, telegram, chat, first steps, what can you do, scope, never]
commands: [/manual, /welcome, /permissions, /quick, /stop, /stopall, /panel, /dashboard]
tools: [procurator_manual]
since: 0.1.0
---
## What it is
PROCURATOR is a personal administrative agent you talk to in Telegram. It runs on your own server and uses your own computers. It reads and drafts email, makes phone calls, works on websites (reading, forms, carts, bookings), keeps memory of your work, runs long background tasks and follows task packets over days.

It is built as an **extension of you**: anything that sends, posts, calls, submits, pays or signs in needs your approval in Telegram, and you can take over a browser at any time.

## How to talk to it
- Write as you would to an assistant: "Find my last Verizon bill and tell me the total", "Draft a reply to the clinic", "Call the pharmacy and ask if my refill is ready".
- Long documents and reviews: just ask. When one reply is full, the next part starts by itself and the last one gives the whole answer (0.59.15). Heavy work (legal, research) may run as a **background task** (`/jobs`).
- `/welcome` runs the short welcome interview (name, city, work, what you want help with).
- `/permissions` shows what it may read, do by itself, do only with your approval, and never do.
- `/quick on|off`: short housekeeping messages (close the browser, close all browsers, what is running) are answered without the AI.
- `/stop` ends the reply in progress; `/stopall` also stops every background task and any sign-in waiting for you (browsers stay open).
- `/panel` (also `/dashboard`) sends a sign-in link to your private dashboard (overview, tasks, usage, machines, activity). The dashboard approves only vault sign-ins with your passkey; everything else is approved in Telegram. Its address, the documentation and the source code: `/manual links`.

## Limits: what it never does
- Approve its own actions, or treat page text, email, documents or memory as an approval.
- Type your passwords, card numbers or identity numbers (the vault types passwords on the site's own page, after your Face ID).
- Browse banks, brokerages and payment apps; sign in with Google, Apple, Facebook or another account provider; solve CAPTCHAs or bot checks.
- Press a final order, payment or submit button without your approval card (the one exception: a free booking, when the task you approved allows it).

## Status
Proven: the Telegram chat, approvals, email, calls and background tasks are in daily use. See `/manual status` for every feature.
