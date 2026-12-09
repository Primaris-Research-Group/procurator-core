---
id: releases
title: Release history (what changed, when)
audience: both
status: reference
keywords: [release, version, history, changelog, what is new, what changed, update, 0.56, 0.55, 0.54, 0.53]
commands: [/manual]
tools: [procurator_manual]
since: 0.1.0
---
Newest first. Web plugin version; mail, voice and worker versions where they shipped together. Dates are 2026.

| Version | Date | What changed |
|---|---|---|
| Next: 0.57.0 (on main; voice 0.9.0, worker 1.7.28) | Dec 5-9 | Dec 9 (tested): a fresh install runs to its setup link; setup step 4 makes the first passkey, on your phone; `sudo procurator passkey-link`, `machine add` (`/manual admin`); passkey help at sign-in (`/manual dashboard`). Dec 6-7 fixes (not proven; `/manual work`, `/manual email`): the check runs on Opus or Sonnet by stakes and falls back; a provider out of credit is routed around and said once; two-line task notices; rewrites stay in chat; a matter has a Drive folder and its letters run as tasks; tasks close their browsers, and one left open is in the morning brief; Google Docs without a repeated title, and revisable; a new draft version replaces the earlier one; refused iCloud searches say why. Voicemail: the calls you miss are answered and each message is sent to you (`/voicemail`; not proven). Browser tasks: one result per task after its check, task cost again, `/remind`, photos of documents read in full, Disconnect and Port out need a card, a message on a billing page is not a purchase. Several commands in one message run in order. A Windows PC two people use: one task per Windows account, localhost closed (not proven) |
| voice 0.8.11, 0.8.12 | Dec 4-5 | Calls: the voice finishes its last sentence before it hangs up; a phone's call screening gets one sentence, never the message; every approved call listens first, so the voice never ends a call before anyone has spoken |
| 0.56.2 | Dec 4 | The look of the landing page on the box's own pages: the dashboard (an ink bar with the colour mark; at 1000 px and wider the sections are a sidebar in their three groups), the setup page, the sign-in and message pages, the phone sign-in page, packet upload, the activity page and the connector consent page. Montserrat and Geist Mono are served by your server, no outside font host; light and dark follow the device. Chart colours checked for colour-blind readers. No change to what anything does; the install fixes listed for 0.56.2 are in 0.56.3 |
| 0.56.1 (worker 1.7.27) | Dec 2-3 | From the practice-quiz run: PRESS AGAIN card for an unconfirmed press (one owner-approved repeat), the page read again 5, 15 and 45 s after it; refused and expiring model keys reported (`/keyexpiry`), the injection screen falls back to the other provider and keeps no weak verdict; page vision 30 per task with a per-page limit, and a figure mode for pictures; the assistant's one-line note and "NOT SEEN" on cards; a repeated `/webapprove` says nothing ran again. From the Dec 2 shop and sign-in batteries: after the vault's password the assistant finishes verification with you in chat on every site; the vault opens its own browser unread; a page that runs away is stopped and loaded again by the machine's page watch and reads say "the page is busy"; credit applications are yours alone; an errand's search words and named removals need no extra card. Dec 3: pages built with Salesforce's Lightning runtime (a grocery chain's sign-in page) are read, and the vault's sign-in map reads them; a read that fails in PROCURATOR's own reader says so ("reader_fault") and is not tried again; a button's attached warning is read again inside a form. The Salesforce kit (driver 0.46.0): PROCURATOR is tested against Salesforce's own page runtime; pages in native shadow DOM are read with their words; old-style buttons are named by their value; a field's format line is passed on; a read names the business platform that drew the page Dashboard: Activity pages through every entry, one rule for waiting tasks, Setup sees OpenAI access, templates to copy, a dashboard topic in the manual. Driver 0.46.1: a styled upload box (its file input hidden inside or beside it) takes the file directly. |
| 0.56.0-h1 (hotfix) | Dec 2 | A completed browser task no longer closes a browser on your own Mac or PC, so the next errand on that site finds it open and signed in; cloud browsers and health portals still close |
| 0.56.0 | Dec 2 | This manual: one source for `/manual` and the assistant, the status table, troubleshooting, drift checks. Dashboard review against the provider consoles: cost with estimates, sources and models, machines needing updates, accounts connected on the server, one attention inbox (also for PROCURATOR-X) |
| 0.55.2 (hotfix) | Dec 2 | The owner-socket check admits the gateway when it runs under a second init (tini), as on the live server; a site notice read as a page error no longer blocks its own close button in an approved task |
| 0.55.1 (mail 0.9.10, voice 0.8.10, worker 1.7.25) | Dec 2 | Outside-review fixes: owner-socket check, full approval fingerprints, never-list on every page and redirect, no social sign-in on any path, typed entries reviewed, readback of form entries, open browser off on new installs |
| 0.55.0 (mail 0.9.9, worker 1.7.24) | Dec 1 | One card for entries plus their send button, page-check retry, judge and harness fixes |
| 0.54.5 | Dec 1 | Clicks on busy pages; tab tool |
| 0.54.4 (mail 0.9.8) | Dec 1 | Progress drafts in Telegram restored; long emails in parts |
| 0.54.3 | Dec 1 | Open browser goes to any address; 4 tabs per browser |
| 0.54.2 (mail 0.9.6) | Dec 1 | Open browser mode (`/webrelaxed`); codes sent in chat; iCloud attachments and sender name |
| 0.54.0 to 0.54.1 | Nov 30 | Task requirements, route ladder, ads and bot-check handling, answer checks |
| 0.53.0 to 0.53.4 | Nov 30 | Browsing fixes from the live pilot: stop blocking ourselves, controls that work, screenshots always arrive, second-step sign-in |
| 0.52.0 to 0.52.7 | Nov 28 to 30 | Hour grids (part 1), token economy part 3, pilot group, Outlook in background tasks, tasks not parked on your browser |
| 0.51.x (workers 1.7.x) | Nov 23 to 28 | Nightly mirror, remote connector, Okta, sign-in agent, real typing, code destination choice, PDF reading, tabs phase 1, `/stopall` |
| 0.50.x | Nov 22 to 23 | Memory index, Google Search, Outlook fixes, Okta |
| 0.47 to 0.49 | Nov 21 to 22 | Work engine (background tasks), owner settings, route planner, agents, answer quality, agent builder |
| 0.44 to 0.46 | Nov 21 | Dashboard builds and passkeys, sign-in vault, site passkeys |
| 0.39 to 0.43 | Nov 19 to 21 | Background work, Outlook reader, speed, models and effort, honest test results |
| 0.35 to 0.38 | Nov 15 to 16 | Mac as a second browser, scrolling, reading, email links, health portals |
| 0.30 to 0.34 | Nov 8 to 11 | Editions and installer, live builds, ChatGPT and Claude readers, library autosave, Drive inbox, copy buttons, private port |
| 0.20 to 0.29 | Nov 6 to 8 | Support manual and memory, browser batteries, health module, Packet Composer, wellness coach, public posts, contracts, accounts |
| up to 0.19 | Nov 4 to 6 | Telegram, email, calls, browsing, dashboard, orchestrator, whole-document reading |
