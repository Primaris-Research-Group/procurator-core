---
id: machines
title: Your Mac and PC as browsers: workers, routing, offline machines
audience: both
status: proven
keywords: [mac, pc, home machine, worker, installer, install worker, offline, routing, which machine, cloud browser, lane, wsl, chrome profile, weblane, homeorder, homesignin]
commands: [/homeorder, /homepause, /homeprofile, /homesignin, /homeready, /weblane, /routeonce, /jobs]
tools: [web_browser_open, web_route]
since: 0.19.0
---
## What it does
A small **browser worker** runs on your Mac and/or Windows PC (inside Ubuntu on WSL2). It drives Chrome there, with your sign-ins, and talks to your server over a restricted link. Your machines come first; the cloud browser is the fallback, for non-sensitive pages.

## Which machine opens a site
1. Hard rules (health portals only on your machines).
2. What you said for this request ("on my PC") or `/routeonce SITE mac|pc|cloud` (next browser only). Since 0.57.7 the computer you name wins over a `/weblane` pin to your other computer, for that browser; a pin still decides home versus cloud.
3. Your standing pin: `/weblane SITE home|mac|pc|cloud|either|default` (`/weblane` alone shows the status).
4. What worked before on that site (older runs count less).
5. Where the site's saved login is signed in.
6. `/homeorder mac pc` (or `pc mac`).
7. The cloud browser last.
The reply says which machine and why when it matters.

## Everyday controls
- `/homepause pc` sets a machine aside (`/homepause pc off` brings it back).
- `/homeprofile shared|separate`: one Chrome profile for every task (default), or one per site.
- **Two accounts on the same website** (two Hotmail, for example) need two profiles. One message at a time: `/homeprofile separate`, `/homesignin second https://outlook.live.com/mail/ mac`, sign in, `/homeready second mac`, `/homeprofile shared`.
- `/homesignin SITE [mac|pc]` opens a visible window for you to sign in once; `/homeready SITE [mac|pc]` marks it signed in.
- `/jobs` shows who holds each machine's browser.

## Installing or updating a worker
- **A new computer (0.57.4):** Dashboard › **Machines › Add a computer › Make a join code** (once, 15 minutes). On the computer, run its installer (`PROCURATOR-for-Mac.pkg`; `PROCURATOR-for-Windows.cmd`; both on the release page) and paste the whole join line: address, space, code. **NOT FINISHED** in its window means the computer is not added yet: open the installer again with a new join line. Both screens show one pairing code; one approval adds its browser and pairs its vault.
- **Updating:** run the installer again; it keeps your sign-ins and does not ask to join again. The shell installers (`install-procurator-browser-mac.sh`; `install-procurator-browser-wsl.sh` in Ubuntu) do the same.
- Check a machine with `python3 ~/Procurator/browser/browser_worker.py check` (ends with READY).

## Status
Proven: the Mac and the PC as browsers, routing your machines first, the cloud fallback. Worker 1.8.1 (driver 0.47.1) ships with 0.57.5; run the installer on each machine after an update. Partly proven: the join code and the Mac package (one new owner's Mac, Dec 22). The Windows installer and the join code on a PC: one new owner's PC, Dec 25. The page watch is tested (unit tests, and lab pages in a real Chrome on Linux), not yet proven on the Mac or the PC.

## The page watch (worker 1.7.26 and later)
A website's own scripts can run away: the page uses a whole processor or more, its memory grows, and it stops answering. On Dec 2 one such page reached 14 GB. The worker now looks at its own browsers every 10 seconds and stops a page process that
- uses 150% of a processor or more for a minute, or
- holds 2 GB of memory or more, or
- has answered nothing for a minute while working flat out.

It then loads the page again in the same tab (same address, same sign-in) and you get one message saying what was stopped and why. Only page processes of PROCURATOR's own browser are ever stopped: never your own Chrome, never anything else on the machine. A step that was running at that moment did not finish; the assistant is told to read the page again and not to repeat a press.
- While a page answers nothing, a read, a step or `/webshot` says **"the page is busy"** within seconds instead of waiting a minute, and nothing is pressed.
- Each browser job leaves one line in `~/Procurator/browser/logs/worker.log` (what, which browser, how it ended, how long); lines starting `watch:` say what the watch did.
- The lines can be changed, or the watch turned off, in `~/Procurator/browser/config.json`: `"watch": {"cpu_pct": 150, "cpu_seconds": 60, "mem_mb": 2048, "hung_seconds": 60}` or `"watch": {"off": true}`; restart the worker afterwards.
- Freezing idle tabs is available but off: `"watch": {"freeze_idle_seconds": 600}`. A frozen page does not react to your own clicks in that window until the assistant uses it again or you send `/webshot`, which is why it is not the default.

The dashboard's **Machines** tab shows each machine's order, pause and vault pairing, and says **update needed** when its worker is older than the server's (it also appears under Needs your attention).

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "The computer with this browser is not reachable" | The machine is asleep, off or offline, or its worker stopped | Wake it; check its worker (`check`); or use the other machine or the cloud |
| "offline … why is not known yet" (since 0.57.0) | An offline machine cannot report. You are told its last check-in and what was using it; the cause arrives with its first check-in, in Telegram | Wait for that message; a page is kept if it only slept, lost if it restarted |
| "in use" / "waiting for the browser" | Another task, a browser task waiting for you, or your chat holds that machine's browser (one idle 5 minutes is lent to the task in a new tab) | `/jobs` shows who; finish it, wait, or close it |
| "Driver … older" | The worker is behind the server | Reinstall the worker |
| A saved login will not open on the other machine | Its usual machine is offline and the other has no history with it | Say which machine for this task ("on my PC") or wake the usual one |
| A Chrome window you did not expect | `/homesignin` or a takeover opened it | Sign in, then `/homeready SITE` |
