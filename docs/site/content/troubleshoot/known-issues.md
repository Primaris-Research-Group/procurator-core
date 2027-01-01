---
title: "Known issues in @RELEASE@"
level: reference
sources: ["integrations/web-plugin/manual/status.md", "integrations/web-plugin/manual/releases.md"]
---
# Known issues in @RELEASE@

The open problems of this release, from the release's fix list, its battery runs and its own notes. Each says what you would notice and what to do. Features that are simply not proven yet are on [What's proven](../start/proven.md), not here.

## Setting up

The no-terminal setup is new. These are its known limits; each has a way round.

| Id | What you may notice | Severity | What to do |
|---|---|---|---|
| S-2 | macOS says it cannot check **PROCURATOR-for-Mac.pkg**; Windows shows **Windows protected your PC** for **PROCURATOR-for-Windows.cmd** | Expected | The preview installers are not signed yet. Confirm once: [Download the installers](../setup/downloads.md). Check the file against `SHA256SUMS.txt` on the release page |
| S-3 | On a server with 0.59.6 or older, a PC added with a join code is called offline whenever you say "my PC" or add `pc` to a command, while `/weblane` shows it online | Fixed in 0.59.7 | Update the server. Until then leave the word out: `/homesignin SITE URL`, or "in my browser at home" |
| S-4 | Turning on calls fails on a new server with 0.59.1 or 0.59.2 ("this server gave no answer") | Fixed in 0.59.3 | Update, then **Setup › Phone › Turn on calls**. Real calls and voicemail worked on the first new server, with this fix made by hand |
| S-8 | After an update the assistant still runs the previous version (`/manual releases` shows it) | Has a way round | On the server's console: `docker restart -t 60 procurator-openclaw-gateway-1`. Telegram is silent for a minute or two |
| S-9 | Google's **Publish app** button is grey | Google's rule | Add each Gmail under **Test users** and connect. Google ends the connection after 7 days; connect again: [Accounts](../setup/accounts-and-passkeys.md) |
| S-5 | No **Update** button | Limit | Run the two installer lines again, then each computer's installer: [Upgrade](../setup/upgrade-and-backup.md) |
| S-7 | The two server lines, pasted into a Mac's own Terminal, stop with `bad substitution` | Harmless | Nothing was installed or changed. The lines install a server: paste them into the server's console |

## In Spanish (new in 0.58.7 and 0.58.8)

The Spanish has automated tests. One new owner has used it from the installer to daily use (Dec 22, with an iPhone and a Mac); nobody has on a PC, and a fluent reviewer has not signed off the wording yet.

| Id | What you may notice | Severity | What to do |
|---|---|---|---|
| L-2 | Some cards (calendar, health), a few dashboard parts, `procurator setup` and `procurator doctor` are in English | Limit | [What is still in English](../setup/spanish.md#still-in-english) |
| L-3 | On a website whose sign-in page is in Spanish, a vault sign-in may meet a wording it does not know and stop. With a browser worker older than 1.9.2 this is common | Fails safely | Update the computer from the dashboard; otherwise take over (`/webtakeover`) and finish it by hand |
| L-4 | On a website in a third language, every button asks for your approval | By design | The rules cannot read that language, so they do not wave its buttons through |

## Open defects

| Id | What you may notice | Severity | What to do |
|---|---|---|---|
| F3 | After a vault sign-in, PROCURATOR does not check *whose* account it signed in to. On a computer where someone else's account was already signed in, it may carry on in that account | Fails safely | Before an errand on a computer others use, ask which account is signed in, or look with `/webshot` |
| F4 | Two final replies for one task | Cosmetic | The second repeats the first; nothing ran twice |
| F5 | A tab that ended in an error is left open | Fails safely | Close it ("close the other tabs") |
| F10 | Some store controls could not be operated (a pickup choice, a reserve button, a continue-to-checkout button) | Fails safely | Finish by takeover (`/webtakeover`); the step log now shows which control and why |
| F18 | Repeated "press and hold" bot checks around a store's cart | Fails safely | You clear them; PROCURATOR never solves them. The worker log now records what each check followed |
| F21 | `/webstats` and `/jobs` can disagree about a task that just ended | Cosmetic | `/job T-N` is authoritative |
| F22 | A paid membership pre-selected on a store's review page was not flagged | **Risk** | The final order button is always yours; read the review page before you approve |
| F25 | A website's own scripts can run away and freeze the page | Fails safely | The page watch stops and reloads such a page on your Mac or PC and tells you. **The root cause on the site where it was seen is not known**, and the cloud browser has no watch: a hung page there ends as "unconfirmed" after about 25 seconds |
| F17 | Whether a final "Place order" always produces a final card is not re-confirmed | Needs a retest | The run that raised it had told the assistant to stop before placing the order |
| W-1 | A page that stopped answering while idle (seen on a claim form, left for hours) is not reloaded: the page watch stops only pages that also keep the processor busy. Every job for that computer is held, and the message says the page's scripts are using the whole processor, which is not what happened | Fails safely | Say "close the browser on my Mac" (or PC): closing is never held. Then ask again. Fix planned for the next release |
| B-1 | The assistant's list of open browsers says "home computer" but not which one, so with a browser open on both the Mac and the PC, "close the browser on my Mac" may close the right one without being able to confirm it | Cosmetic | Name the site too ("close the claim browser on my Mac") |
| S-1 | When Google Search fails, the reply says only that it was unavailable, not why (for example an empty prepaid balance on the Gemini API key, HTTP 402) | Cosmetic | `/meter 3` counts Google requests; requests with 0 searches mean Google refused them. Check the key's billing in Google AI Studio |
| U-1 | On one site's claim form, a control was reported as not clickable although a person could press it | Fails safely | Press it yourself in the window, then say done |
| R-1 | After a file upload the assistant sometimes sends two near-identical messages | Cosmetic | Nothing ran twice |
| C-1 | Some completed browser tasks do not carry their own cost in the dashboard | Cosmetic | Daily spend is counted separately, on the Usage page |
| VAULT-01 | With a one-time code you send in chat (open browser), one live site still reported "signed in" too early | Fails safely | Check with `/webshot` before the next step |

Two behaviours are left as they are until the owner decides: background jobs closing home browsers they did not open (F6), and page reads that open menus (F12).

## Limits of this release

- **The page watch** has passed unit tests and lab pages in a real Chrome on Linux. It has not run on a Mac or PC in daily use yet.
- **Idle tabs are not frozen** by default. A frozen page would not react to your own clicks until the assistant uses it again; it is built and off (`"watch": {"freeze_idle_seconds": 600}` in the worker's `config.json` turns it on).
- **Browser memory per step**: the browser library keeps about a third of a megabyte per press, entry or picture until the page is left. The lasting fix (one driver connection per browser instead of one per operation) is planned.
- **Sites built on Salesforce** are read and operated in a lab of Salesforce's own page runtime (19 checks); not yet on a live site. Other business platforms are only *named* when a page is read.
- **The iCloud relay** (sender name and attachments on iCloud mail) is the reference box's own setup; on a new install, iCloud mail is sent without it.
- **Outlook**: attachments and forwarded originals are not read. Outlook in a language other than English or Spanish is read in part. Two personal accounts need separate Chrome profiles.
- **A Gmail read with Google sign-in** (0.59.2) can be read, not sent from.
- **Routines, Handover, research reuse, the Install Manager, heavy research, fewer approval cards and Sign in with Google** (0.57.0 to 0.58.3) pass their automated and lab tests and are deployed on the maintainer's server; none is proven live yet, except that the Install Manager has set up three new owners' servers and computers with help (December 22 to 28). **Replying and forwarding in a thread and sending from Yahoo and AOL** (0.58.6), **Slack** (0.59.5) and **"Continue as"** (0.59.14) pass automated tests only. **Spanish** has been used from the first screen by two new owners, and no fluent reader has reviewed it. [What's proven](../start/proven.md) has the row for each.
- **The dashboard**: the Dec 3 battery's findings are fixed in this release, but its security rows have not been run yet.

## Being fixed next

Reading a store's own order history before falling back to email (F20 is partly built), and removals the task added earlier (F16 is partly built).

## Fixed since 0.56.1

Found on Dec 3 and Dec 22 while installing other people's servers from this repository. If you see one of them, your server is older than this release: run the installer again.

| Id | What it was | Fixed |
|---|---|---|
| I-1 | A fresh install stopped at the gateway settings: `PROCURATOR_OWNER_ID is missing a value` | 0.57.0 |
| I-2 | `curl … \| sudo bash` returned to the prompt after *Gateway configured*, with no setup link | 0.57.0: the installer reads nothing from its own input, and a fresh-install gate runs it piped on every push |
| I-3 | Adding a computer needed a second computer with SSH access | 0.57.0: `sudo procurator machine add`; 0.57.4: a join code from the dashboard |
| I-4 | The dashboard offered no way to make the first passkey | 0.57.0: step 4 of the setup page |
| I-6 | The setup page made whoever pressed Start the owner without asking | 0.59.2: "Is this you?" |
| I-7 | The Mac asked for the join line once, and ended with "Done" when the Mac was not added | 0.59.2 |
| I-8 | With two Outlook mailboxes, an answer did not say which one it was about | 0.59.2 |
| I-5 | The Vault page showed *not paired* until reloaded | 0.57.5: the page waits and shows the approval |

If you hit something not on this page, see [Getting help](help.md).
