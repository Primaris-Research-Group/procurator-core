---
title: "Known issues in @RELEASE@"
level: reference
sources: ["integrations/web-plugin/manual/status.md", "integrations/web-plugin/manual/releases.md"]
---
# Known issues in @RELEASE@

The open problems of this release, from the release's fix list, its battery runs and its own notes. Each says what you would notice and what to do. Features that are simply not proven yet are on [What's proven](../start/proven.md), not here.

## Installing (fixed in 0.56.2)

Found on Dec 3, installing a household member's server from this repository. Each has a short way round; the box went into daily use.

| Id | What you may notice | Severity | What to do |
|---|---|---|---|
| I-1 | A fresh install stops at the gateway settings: `PROCURATOR_OWNER_ID is missing a value` | Blocks the install | One `sed` line, then the installer again: [Install, step 2](../setup/install.md#2-run-the-installer-10-minutes) |
| I-2 | `curl … \| sudo bash` returns to the prompt right after *Gateway configured*, with no setup link | Blocks the install | Download the script first, then `sudo bash install.sh --repo …` (as the install page shows) |
| I-3 | `setup-builder.sh --enroll-browser` stops with *Run from the procurator-deploy folder.* | Blocks adding a computer | Register the computer from the server's console: [Add a Mac, step 2](../setup/add-a-mac.md#2-register-it-whoever-manages-your-server) |
| I-4 | The dashboard says no passkey is enrolled and offers no way to make the first one | Blocks the vault | Make the link on the server: [Enroll a passkey](../setup/accounts-and-passkeys.md#enroll-a-passkey) |
| I-5 | The Vault page shows *not paired* while a computer's pairing waits | Cosmetic | Reload the page |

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
- **Outlook**: read only; attachments and forwarded originals are not read.
- **The dashboard**: the Dec 3 battery's findings are fixed in this release, but its security rows have not been run yet.

## Being fixed next

Reading a store's own order history before falling back to email (F20 is partly built), and removals the task added earlier (F16 is partly built).

If you hit something not on this page, see [Getting help](help.md).
