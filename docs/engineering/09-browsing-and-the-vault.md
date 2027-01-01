---
title: Browsing and the vault
product: core
release: 0.60.1
status: partly proven
audience: engineer
---
# Browsing and the vault

PROCURATOR uses real browsers, preferably on your own computers, and reads pages as text with their controls. Reading is **Proven**; forms, carts and bookings are **Partly proven** (3 of 9 write tasks passed in the live pilot; the fixes since pass the lab, and the live rerun is pending). See [What's proven](../../integrations/web-plugin/manual/status.md#browsing).

## Lanes: which browser opens a site

| Order | Rule |
|---|---|
| 1 | Hard rules: health portals only on your own computers; sites on the never-list nowhere |
| 2 | What you said for this request ("on my PC"), or `/routeonce SITE mac|pc|cloud` |
| 3 | Your standing pin: `/weblane SITE home|mac|pc|cloud|either|default` |
| 4 | What worked before on that site (older runs count less) |
| 5 | Where the site's saved login is signed in |
| 6 | Your computer order (`/homeorder mac pc`) |
| 7 | The cloud browser, last |

One browser per computer at a time; `/jobs` shows who holds each. A computer that is asleep or offline is skipped and the reply says so.

## Site policy

Every site has a mode, checked before a browser opens and before any step is prepared:

| Mode | Meaning |
|---|---|
| `never` | No browser at all. Banks, brokerages and payment apps until the owner opens them |
| `read_only` | Public reading only: open pages and follow links; no typing, choosing, buttons or saved logins |
| `owner_final` | The assistant may fill the cart or checkout, but you press the final buy button yourself (takeover) |
| `browser` | The normal rules: task approvals and final reviews. **Every other website** (0.59.14: the built-in list of social sites, stores, airlines and search pages is gone) |

The owner sets his own rules, and opens banks, with `/sitepolicy`. The never-list is checked on every navigation and redirect, and on the address a page actually lands on (0.55.1).

## Reading a page

The driver reads the page as text plus its fields, buttons and links, each with its form, its label and any warning the page attaches. It scrolls lists that load as you scroll, reads PDFs a page opens, expands closed sections, and names the business platform that drew the page (Salesforce, Microsoft, ServiceNow, SAP, Oracle, low-code builders) where it can tell. Page text is untrusted: it is fenced, screened for instructions aimed at an AI, and can never grant a permission.

- **Tabs:** up to 4 per browser. A tab a page opens by itself (an advertisement) is closed at once and named, never followed.
- **Pictures:** page-vision checks read a photo, chart or diagram when a choice depends on it, within a per-task budget (`/weblook`). A card says "NOT SEEN" when the assistant could not look.
- **Screenshots** (`/webshot`) grey out every password, code and card box in every frame.
- **The page watch** (worker 1.7.26 and later): a page process that uses 150% of a processor for a minute, holds 2 GB of memory, or answers nothing for a minute is stopped and the page loaded again in the same tab, and you are told. Tested; not yet proven on a Mac or PC.

## Acting on a page

Every control is classed before it is pressed (neutral, navigate, commit, final, protected; see [Approvals](08-approvals-and-risk-classes.md#buttons-and-their-classes)). Typing uses real key presses and leaves the box so the page records the value; an entry that cannot be read back never counts as typed, and a send then waits. Type-then-send can be one card: the entries and the button are approved together, and the button is pressed only if every entry took.

**What it never does:** solve CAPTCHAs or press-and-hold checks, imitate human input to avoid bot detection, route through proxies, use social sign-in (the one exception is the vault's own Google login, below), or open `file:`, `javascript:` or `chrome:` addresses. When a site asks for a human, you clear it (`/webtakeover`, or at the computer) and say done.

**Elements a page handles with a script (0.59.6, driver 0.49.0).** The page read lists, marked `scripted`, what answers a click without being a control: an element with the role link, tab, menu item, switch or tree item, one with an `onclick` attribute, and the outermost element with the hand cursor. At most 40; never inside a real control, never a region, never without a name. A read with `find=` also gives the innermost element that holds exactly those words a ref (`text_target`, at most 8), with its row in `near`: the way to a list whose listener sits on the list or the page. The driver presses a scripted element once on its own words (`SAFE_POINT`), never on a real control inside it. The server classes it by its own words like any button; on a read-only site it may be opened in the open browser mode when `task_policy.scripted_reading` allows it. Owner setting `browser_scripted` false turns the listing off. Tested in real Chrome on lab pages; not on a live site. Not built: double-click, right-click, hover, hold, drag, letter keys.

**Files a page gives (0.59.15, worker 1.9.8, driver 0.51.0).** With each step the server names up to five places in the browser machine's inbox (`download_to`). The driver writes what the step downloads there, the machine sends it back over the relay (`web-<32 hex>.bin`, 25 MB), and `web/web_files.py` files it in the library with the source "Web". `web_save_file` does the same for a PDF that is open and for a file in the computer's own Downloads folder, by name; a file that looks like passwords or keys is never listed or read. A file from a site of the health list is not filed. The driver never chooses where a file goes: a place the server did not name is refused by the machine.

**icloud.com (0.59.20, `web/icloud_web.py`).** Opens in a home browser only (`open`, and a `navigate` step from a cloud browser is refused). `judge()` looks at every prepared step on icloud.com and account.apple.com and returns why it changes something, or nothing. The reason goes into the plan as `icloud`, so it is part of the hash; `runs_without_card`, `autonomous_decision`, `research_decision` and `exact_routine_allowed` check it before anything else. It can only raise a step to a card, never lower one. Unknown is a change: a control without a name, a point on the screen, a tick, any typing outside a search box. Find My actions and changes on Apple Account pages raise an error instead of a card. Clicks inside Apple's own sign-in frame (idmsa.apple.com) keep the sign-in rules. A page with a "Sign In" button is signed out (`signed_out`, used by `looks_signed_out`).

**Chrome's own permission boxes (0.59.15, worker 1.9.8, driver 0.51.0).** "example.com wants to know your location" is drawn by Chrome, not by the page, so no page read shows it and no click in the page reaches it. The machine's watch process counts such boxes (`Browser.getHistograms`, the prompt counter), tells the server the kind and the origin (`asks` in the hello), and the server sends the owner three buttons: never, this time, always (`/webask`). Only the owner's Telegram can answer (`web_ask` is on the owner socket). The answer is set with `Browser.setPermission` for that origin, and the box is closed by hiding the tab once and a navigation the browser answers itself with 204, so the page and its entries stay. Requests for notifications are refused without asking. A lasting answer is kept on that computer (`chrome_permissions`).

**A tick (0.60.1, driver 0.53.1, `CHOICE_SPOT` and `pressChoice` in `runner.cjs`).** A tick box or round choice is pressed on the box, on the square its page draws for it, or on its plain words. A point whose element is a link or a button inside those words is never used; if no other point is left and nothing covers the choice, the Space key does it. The box is read for up to 1.5 seconds after the press (`ticks` in the result). One that stayed as it was ends the action as `fields_incomplete` with the reason `choice_not_registered`, and the steps after it are not run. In the journal a tick is a `click`, never a `submit` (`journal.tick_box`): its state can be read, so there is nothing to confirm.

**Pictures, marks and gestures (0.60.0, driver 0.53.0, protocol 43, `web/eyes.py`, `browser-worker/hands.cjs`).** `web_see` gives the assistant a JPEG of the window, at most 1,200 pixels a side, as an image in the tool result. Filled password, code and card boxes are grey in it. A step may then name a *mark* (`shot`, `at: [x, y]`, `what`) in place of a ref.
- **What is at the mark is asked of Chrome** (`DOM.getNodeForLocation`, through closed components and frames of other sites). Its answer becomes the step's control, so every rule and class that reads a control applies unchanged.
- **The picture must still match.** The server keeps a signature of the picture (the mean colour of 8 x 8 pixel cells), never the picture. The driver compares the cells around each mark with the page as it is, before anything is done and before the card is sent; more than 8% changed stops the step.
- **`told: false`**: the page draws the place itself, so only the assistant's words say what it is. A press or a drag there is class `commit` and a card that carries the marked picture, unless the owner's own message asked for it (`/cards word`). A routine never covers it.
- **Never at a mark:** a password, code, card or identity box, a human check, another company's sign-in. `web_see` is refused on a health portal.
- **Gestures:** `hover`, `drag`, `slide`, and `press: double | right | hold` on a click. The press variants are options of a click, so each inherits every click rule. Hold and drag are a card in chat. An older driver is refused by name: it would take a right-click for a plain click.

## Machines

A computer joins by running its installer (see [After install](../setup/add-a-mac.md)). Its worker fetches jobs from the server, runs them in Chrome profiles kept apart from your everyday Chrome, and reports. Each job writes one line to the worker's log (what, which browser, how it ended, how long; never page text). The server knows the driver version each release expects and the dashboard says when a computer needs its installer.

A new computer joins with a one-time code from the dashboard and one passkey approval, which registers its browser key and pairs its vault together ([Computers](03-machines.md#registration)).

A household where several people share computers and one server is **Not in this release**.

**One browser, several tasks (0.58.2).** A task that waits for a computer's browser borrows it, in a new tab, when nothing has used it for 5 minutes: no lock, no open browser task, no reviewed plan. It gives the browser back when it ends, and never closes a browser it borrowed. A computer that refuses the borrow is not asked again for an hour. Approving a new errand pauses another errand's task on the same browser, by name, instead of cancelling it; `/webcontinue` resumes it.

**Long errands (0.57.8 to 0.58.1).** After `/webtask`, a cheaper step worker takes the routine steps in rounds until the list is done, a card is due or the card's step count is used. A task that starts without `/webtask` (standing permission, a read-only approval) goes to the worker too, and the chat's third browser step in a row on an errand is handed to it.

## Sign-ins and the vault

The vault is the default way in to a site that asks you to sign in. **Password sign-in with Face ID is Proven** (live Nov 25, 2026, including an institution field and a texted code through Okta).

1. You save a login on the dashboard's Vault page. The browser **seals it for one computer** (ECDH P-256 with a one-time key, HKDF-SHA-256, AES-256-GCM, the purpose as associated data). The server stores and relays sealed data only.
2. When a task needs it, the assistant asks the vault by site name. You approve **that exact request** with your passkey; the challenge is the hash of the request.
3. The paired computer opens the login, checks that the page is on an address saved with the login, and types the user ID and password key by key into the site's own form. The model never sees the password, and the vault never types into a box a person could not see.
   **On a picture (0.60.0, worker 1.9.9; `web/signin_point.py`, `browser-worker/point_vault.cjs`; the default for password logins).** Nothing searches for a form. The computer opens the saved address and sends its picture. A model (Anthropic only) marks the user ID, the password and the button. Chrome is asked what is at each mark and the model gets one second look. The owner sees the picture with the marks on the approval page, moves any, and approves. His passkey signs the request, the login, the computer, the address, a one-time number, the time limit, the SHA-256 of the picture and of the marks (`point_request`, the same bytes on the server and the computer).
   - The computer keeps the picture's signature itself, checks the assertion, compares each place, checks what is there, then clicks and types. A password goes into a box that shows its text only when the signed mark says so; into a frame only when its address belongs to the login. At a place the page draws, the text must show there before anything more is typed.
   - Later screens of the same sign-in take one tap, not signed: at most six, within 15 minutes, on an address he signed or saved, the password at most twice. An address new to the sign-in needs the passkey again; one of another website is refused.
   - Before the approval at most ten steps toward the form (a press, a choice in a list, a scroll, once the website's front page), nothing typed. The model follows one way in for every website: notice, Log in, which product or account, Continue (`signin_point.BEFORE`). A choice only the owner knows is asked in the chat and kept with the login (`account_choice`). Each press is refused by its words when it buys, signs up, accepts terms or is another company's sign-in.
   - Every place typed into is covered on later pictures. Pictures and marks are in the server's memory until the sign-in ends, never on disk, in Telegram or with the assistant. One exception, as before: a screen handed to the chat after the password is sent to the owner as a picture.
   - `/vaultroute classic` uses the reading of forms from before 0.60; so do older browser programs, and servers with no Anthropic key.
4. Whatever the site asks after the password (where to send a code, the code, "trust this device") the assistant finishes with you in chat, only on a screen that is still part of that sign-in, for up to two hours. It never types into a password box there, never touches a human check, and never presses anything that orders, pays, enrolls or changes the account.

**Bringing logins in (0.57.4).** A password export from Chrome, Apple Passwords, Firefox, 1Password, Bitwarden, LastPass, Dashlane, Proton Pass, NordPass, Keeper or KeePassXC is read **on a paired computer only**. A page there lists the logins (never the passwords) to tick; the owner approves the whole import once with a passkey after comparing a code; the computer seals every login for every paired computer, and the server receives sealed copies only. Banks and payment sites, entries without an https address and entries without a password are skipped; authenticator keys are counted and not imported. The dashboard's Vault page starts it (**Import on …**, worker 1.8.1). Tested.

**Every paired computer (0.57.7, worker 1.8.2).** A saved login works on every paired computer. One saved before a computer was paired is sealed for it by a computer that has it, when both are on. A site passkey stays on the computer that made it.

**Sign in with Google (worker 1.9.0; 1.9.4 with server 0.59.4; live Dec 24 on three job sites, once each, on one PC).** For a site the owner enters with his Google account, `browser_worker.py vault-google add NAME SIGN-IN-ADDRESS --account EMAIL --also OTHER-ADDRESS`, typed at the computer, saves a login with no secret in it. It is approved on the phone with the same code-compare card as a site passkey.
- On a sign-in, after Face ID, the driver presses the site's own Google button. Then, on `accounts.google.com` only, it presses the saved account's tile, once, and waits for the site to show the account.
- Every other Google screen stops with a named result and nothing pressed: verify it's you, a passkey, a password box, consent, a missing account, or a button that led elsewhere. With `--wait` (up to 20 seconds) the owner at the computer can answer Google himself.
- These results never count toward the three-try lock.
- **Chrome's own account box (1.9.4).** Chrome may answer Google's button with a box of its own (FedCM: "Sign in to example.com with google.com"), which is no part of any page. The driver reads it through Chrome's `FedCm` DevTools domain and picks the saved account under the same rules: the box is Google's, it names this website, the account is in it exactly once, and it has been used on this site before (otherwise Google would share the owner's details, and that is his to accept). Otherwise the box is closed and the reason named.
- **Other addresses.** The addresses given with `--also` stand in the record the owner approves; the server and the computer accept exactly those, whole https addresses, and only for a Google login. A site that opens or comes back on one that is not there is named in the answer.
- **Signed in already (1.9.4).** Said before the owner is asked, when it is plain: a sign-out control and no sign-in box, or the sign-in address moved by itself to another page of a saved address that shows no Google button, no sign-in box, nothing to sign in or register with and no human check for three seconds.
- **In the chat, without a login (0.59.14, worker 1.9.7, driver 0.50.0).** `web_continue_as` presses the same box, or the site's Google button and the account in Google's window, on the page that is open, for the owner's request. An account used on that website before runs with no card in the open browser mode; the first time is a card (`first_time_ok` is in the approved step, and the driver refuses such an account without it). The step is an `account_box` step of the ordinary prepare, review and perform. Only the dialog watch listens to `FedCm`, from the moment a tab opens: attaching a new listener while Google checks a picked account ends Chrome 159, so no operation does it; they ask the watch over a socket on that computer.
- The dashboard, the approval page, Telegram and the assistant call it a Google login (kind `google`), not a passkey.

**The owner's Chrome mode (worker 1.9.0; off by default).** `owner-chrome on PROFILE`, typed at the computer with the word `yes`, lets that one worker profile keep Chrome's sign-in and password manager, so Chrome can fill its own saved passwords there. No server job can set it, and `owner-chrome off PROFILE` returns the profile to the locked rule.

**Sign in on the open page (0.59.6, worker 1.9.5).** `web_vault_signin` with `here=true` loads nothing: the machine takes the page open in the home browser, checks it as it checks a fresh page and finds the form itself. For a saved address that stopped working (a one-visit token in it) and for a page the owner led the assistant to. Password logins only. With the machine's own switch on (`browser_worker.py vault-any-address on`, off by default, never set by the server) the open page may be on an https address that is not saved with the login: the approval card and the message name it, and the owner's passkey signs that exact address. Tested against a stand-in shop; not on a live site.

**Limits:** 3 minutes to approve; 3 failed sign-ins lock a login until it is saved again; 6 requests per login per hour; one open request per computer. Resets, new passwords and new accounts are yours. Site passkeys, emailed codes and links, authenticator keys and portal hops between sites are **Not proven**. The vault does not yet check whose account it landed in (known issue F3).

Other ways in, without the vault: saved site logins you sign in to yourself (`/siteconnect`), signing in at the computer (`/homesignin`), and takeover (`/webtakeover`). See [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md).
