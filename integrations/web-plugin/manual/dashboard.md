---
id: dashboard
title: The dashboard: what each page is for, and how to use it well
audience: user
status: partly proven
keywords: [dashboard, panel, web page, overview, live, needs your attention, waiting for you, agents, tasks now, usage, cost, budget, activity, export, task logs, csv, excel, spreadsheet, library, vault, setup, machines, worker update, tabs, help]
commands: [/panel, /job, /jobcancel, /ai]
tools: []
since: 0.56.1
---
## What it is
A private web page on your server: open it from `/panel` in Telegram, or sign in with a passkey at `…/assistant/dashboard/signin`.

- **The dashboard shows; Telegram approves.** Calls, emails, purchases and anything submitted for you are approved in Telegram, never here. Only **vault sign-ins** (and builds, on PROCURATOR-X) are approved on the dashboard, with a passkey.
- **Two levels.** A Telegram link reads and changes ordinary settings. A passkey also changes the vault, builds agents, forgets memory and manages passkeys. A missing or greyed button usually means: sign in with a passkey.
- **Three devices** at most; a fourth sign-in signs out the one used longest ago. `/panel logout` signs out from Telegram.

## The two-minute check
Open **Overview** and read top to bottom:
1. **Needs your attention:** vault sign-ins, Telegram approvals, tasks that asked you something (with their age), a machine whose worker needs its installer. Empty is good.
2. **Today** and the budget bar: today's cost; a starred figure is an estimate.
3. **Last 14 days:** cost by source (your chat, background tasks, browser tasks, packet work, calls).
4. **Browser machines:** the Mac and the PC, online, and whether each worker is up to date.
5. **Recent activity:** the last ten things done; **Full log** opens Activity.

## Pages by what you want
| You want to | Page |
|---|---|
| See what it is doing now | **Live** (tools and sites by name, never message or page text); **Machines** (server load, Mac and PC state) |
| Answer a waiting task | Telegram: `/job ID`, or stop it with `/jobcancel ID`. **Agents › Tasks now** lists them with age and spend |
| Approve a vault sign-in | **Vault › Waiting for you › Review and approve** (passkey) |
| Watch and limit spending | **Usage** (by day, source, packet, model; CSV export); **Settings › Daily budget** ($1–$500) and **Quiet mode** |
| Change the chat model | Telegram: `/ai`. Settings sets the Composer and packet-work models |
| Give it longer work | **Compose** (describe it, it drafts a packet); **Packets** (activate, pause, resume, close; templates to copy) |
| Tune an agent | **Agents**: save a new version, restore it, or reset to shipped |
| Find what was done | **Activity** (1–90 days, by kind; 100 per page with Older and Newer) |
| Keep or audit every task | **Activity › Export task logs** (CSV or Excel, by date range) |
| Find what it knows | **Memory** (search, pin, forget); **Library** (your files and notes, and what chat and packets may use) |
| Manage sign-ins and accounts | **Vault**, **Accounts**, **Settings › Connections** (Google Calendar, Contacts, Tasks, Drive), **Settings › Sign-in and passkeys** |
| Check the install | **Setup** (model key, Telegram, accounts; optional parts with their server command) |

## Export task logs
On **Activity**, pick **From** and **To** (Eastern days, both included) and the sources, then **Download CSV** or **Download Excel (.xlsx)**. One row per task or session: your chat (a row per day, and one per reply for the last 40 replies), background tasks and each work session, helpers (with their task as parent), verifiers, browser tasks (parent: the task or chat that ran them), packet sessions and log, the activity record, and other model usage by day.
- Columns: time, source, row type, task id, parent id, agent, model, status, title, tokens, cost (and whether it is an estimate), minutes, outcome, note.
- Limits: 400 days and 20,000 rows a file. The card says before you download when a limit cuts it; the Excel file says so on its **About** sheet.
- Never in the file: passwords, codes, keys, card numbers, email bodies, page text, task results. Health tasks keep their id, times, status, model and cost; their words stay on the Health tab.
- Day rows are totals: do not add them to the task rows.

## Habits that help
- Start at **Needs your attention**, and answer a waiting task within 7 days. After that it is archived: `/job ID` still shows what it left, but it can no longer be answered. Asking again starts it afresh. Overview and Agents name such tasks in one line.
- When something looks stuck, look at **Live** and **Machines** first: a machine that is offline or needs its installer explains most stuck browser tasks.
- Set a **daily budget**; without one, packet work has no daily stop.
- After an update, **Machines** says "update needed" for a machine whose installer has not been run.

## Status
Partly proven. Every page is in daily use. The Dec 3 browser battery covered most pages but did not run the security checks, the write rows or the core-only install; 0.56.1 fixes what it found that the code confirms. The task-log export is new: tested on sample records, not yet on the live server.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "You are not signed in" | The link was used, expired, or the device was signed out | Send `/panel` again, or sign in with a passkey |
| The passkey prompt shows a QR code, or says no passkey is available | This device does not hold the passkey the sign-in page names. A passkey lives on the device, or in the password manager, where it was made | iPhone, passkey in Chrome: Settings › General › AutoFill & Passwords, turn on Chrome. Made on a computer: sign in there, **Settings › Sign-in and passkeys › Add a passkey**, choose "a different phone or tablet", scan with the phone. Inside Telegram: open the page in Chrome or Safari |
| "That passkey is not enrolled here" | The device kept a passkey the server never accepted | Delete it in your password manager; make a new link (next row) |
| No passkey, or it is lost | The first is made in step 4 of the setup page | A recovery code (**Lost your passkey?**), or on the server `sudo procurator passkey-link`: open it **on the phone you sign in with** |
| Vault sign-ins are refused after a new passkey | Each home computer accepts the passkeys it knew when it was paired | On each computer: `python3 ~/Procurator/browser/browser_worker.py vault-pair` |
| A button is missing or greyed | It needs a passkey sign-in | Sign in with a passkey on the dashboard's sign-in page |
| Cost per completed browser task is "—" | No reply was charged to those tasks | Run the deploy test A26: it says how many tasks carry cost; report that line |
| A Live card stays at "Waiting for a frame" | Pictures may not arrive for a browser on your own Mac or PC | Use `/webshot` in Telegram |
| A template will not download | A managed browser may refuse `.md` files | Open the template on the page and press **Copy** |
| The export has fewer rows than you expected | A limit cut it, or that store keeps less (chat replies: the last 40; packet sessions: the last 30 per packet) | Read the line under the buttons; narrow the range |
| Machines says worker state "unknown" | The server does not carry the worker's file (servers before 0.56.1) | Deploy 0.56.1 |
