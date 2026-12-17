---
title: Browsing and the vault
product: core
release: 0.58.3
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
| `never` | No browser at all. Fixed for banks, brokerages and payment apps (no setting changes it); also Meta's social sites, Google's search pages (use `/gsearch`), and social sites in general (reached only through their official APIs) |
| `read_only` | Public reading only: open pages and follow links; no typing, choosing, buttons or saved logins |
| `owner_final` | The assistant may fill the cart or checkout, but you press the final buy button yourself (takeover) |
| `browser` | The normal rules: task approvals, final reviews, the purchase cap |

You can change any mode except the fixed financial list with `/sitepolicy`. The never-list is checked on every navigation and redirect, and on the address a page actually lands on (0.55.1).

## Reading a page

The driver reads the page as text plus its fields, buttons and links, each with its form, its label and any warning the page attaches. It scrolls lists that load as you scroll, reads PDFs a page opens, expands closed sections, and names the business platform that drew the page (Salesforce, Microsoft, ServiceNow, SAP, Oracle, low-code builders) where it can tell. Page text is untrusted: it is fenced, screened for instructions aimed at an AI, and can never grant a permission.

- **Tabs:** up to 4 per browser. A tab a page opens by itself (an advertisement) is closed at once and named, never followed.
- **Pictures:** page-vision checks read a photo, chart or diagram when a choice depends on it, within a per-task budget (`/weblook`). A card says "NOT SEEN" when the assistant could not look.
- **Screenshots** (`/webshot`) grey out every password, code and card box in every frame.
- **The page watch** (worker 1.7.26 and later): a page process that uses 150% of a processor for a minute, holds 2 GB of memory, or answers nothing for a minute is stopped and the page loaded again in the same tab, and you are told. Tested; not yet proven on a Mac or PC.

## Acting on a page

Every control is classed before it is pressed (neutral, navigate, commit, final, protected; see [Approvals](08-approvals-and-risk-classes.md#buttons-and-their-classes)). Typing uses real key presses and leaves the box so the page records the value; an entry that cannot be read back never counts as typed, and a send then waits. Type-then-send can be one card: the entries and the button are approved together, and the button is pressed only if every entry took.

**What it never does:** solve CAPTCHAs or press-and-hold checks, imitate human input to avoid bot detection, route through proxies, use social sign-in (the one exception is the vault's own Google login, below), or open `file:`, `javascript:` or `chrome:` addresses. When a site asks for a human, you clear it (`/webtakeover`, or at the computer) and say done.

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
4. Whatever the site asks after the password (where to send a code, the code, "trust this device") the assistant finishes with you in chat, only on a screen that is still part of that sign-in, for up to two hours. It never types into a password box there, never touches a human check, and never presses anything that orders, pays, enrolls or changes the account.

**Bringing logins in (0.57.4).** A password export from Chrome, Apple Passwords, Firefox, 1Password, Bitwarden, LastPass, Dashlane, Proton Pass, NordPass, Keeper or KeePassXC is read **on a paired computer only**. A page there lists the logins (never the passwords) to tick; the owner approves the whole import once with a passkey after comparing a code; the computer seals every login for every paired computer, and the server receives sealed copies only. Banks and payment sites, entries without an https address and entries without a password are skipped; authenticator keys are counted and not imported. The dashboard's Vault page starts it (**Import on …**, worker 1.8.1). Tested.

**Every paired computer (0.57.7, worker 1.8.2).** A saved login works on every paired computer. One saved before a computer was paired is sealed for it by a computer that has it, when both are on. A site passkey stays on the computer that made it.

**Sign in with Google (worker 1.9.0; not run live).** For a site the owner enters with his Google account, `browser_worker.py vault-google add NAME SIGN-IN-ADDRESS --account EMAIL --also OTHER-ADDRESS`, typed at the computer, saves a login with no secret in it. It is approved on the phone with the same code-compare card as a site passkey.
- On a sign-in, after Face ID, the driver presses the site's own Google button. Then, on `accounts.google.com` only, it presses the saved account's tile, once, and waits for the site to show the account.
- Every other Google screen stops with a named result and nothing pressed: verify it's you, a passkey, a password box, consent, a missing account, or a button that led elsewhere. With `--wait` (up to 20 seconds) the owner at the computer can answer Google himself.
- These results never count toward the three-try lock.

**The owner's Chrome mode (worker 1.9.0; off by default).** `owner-chrome on PROFILE`, typed at the computer with the word `yes`, lets that one worker profile keep Chrome's sign-in and password manager, so Chrome can fill its own saved passwords there. No server job can set it, and `owner-chrome off PROFILE` returns the profile to the locked rule.

**Limits:** 3 minutes to approve; 3 failed sign-ins lock a login until it is saved again; 6 requests per login per hour; one open request per computer. Resets, new passwords and new accounts are yours. Site passkeys, emailed codes and links, authenticator keys and portal hops between sites are **Not proven**. The vault does not yet check whose account it landed in (known issue F3).

Other ways in, without the vault: saved site logins you sign in to yourself (`/siteconnect`), signing in at the computer (`/homesignin`), and takeover (`/webtakeover`). See [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md).
