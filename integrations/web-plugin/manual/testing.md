---
id: testing
title: Testing and checks: how features are proven
audience: both
status: reference
keywords: [test, testing, check, benchmark, webbench, lab, battery, pilot, deploy test, health check, prove, verify]
commands: [/webbench, /webstats, /answerbench, /composerbench, /weak, /grade]
tools: [web_task_stats]
since: 0.20.6
---
## The ladder
1. **Unit tests**: every change ships with them (web, mail, voice, plugins, worker, driver).
2. **Lab**: brand-neutral test pages marked "Test fixture" that copy hard page patterns (overlays, custom dropdowns, hour grids, sign-ins). Five batches pass for 0.55.x.
3. **Deploy tests** (`test-deployment.sh` on the server): services up, versions match, owner-socket check, settings, a live Google search.
4. **Battery**: scripted checks of browser behaviour on a live install, then human checks, then an outside review.
5. **Live pilot**: real tasks on real sites graded by an independent grader. The Nov 29 pilot: 19 of 40.

A feature is **Proven** only after step 5 or real daily use. See `/manual status`.

## Commands
- `/webbench [quick|full] [cloud|home|both]` runs the web battery (`list`, `last`, `stop`).
- `/webstats` (and `/webstats week`) shows steps, approvals, takeovers, completion and cost per site.
- `/answerbench`, `/weak`, `/grade` for answer quality; `/composerbench` for the Composer.

## Reporting a problem
Send the symptom, the time, and `/webshot` (for a browser) or `/job T-N` (for a task). The administrator turns it into a test before fixing it.
