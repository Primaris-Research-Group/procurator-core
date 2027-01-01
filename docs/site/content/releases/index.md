---
title: "Releases"
level: reference
sources: ["integrations/web-plugin/manual/releases.md", "integrations/web-plugin/manual/status.md"]
---
# Releases

This site documents release **@RELEASE@** of PROCURATOR core (browser worker @WORKER@, driver @DRIVER@), the newest public release. The source, the release notes and the installers for each computer are on GitHub:

- [The latest release](https://github.com/Primaris-Research-Group/procurator-core/releases/latest): notes, `PROCURATOR-for-Mac.pkg`, `PROCURATOR-for-Windows.cmd`, the shell installers and their SHA-256 checksums. [Download the installers](../setup/downloads.md) explains them.
- [Release history](history.md): what changed in each release, from the product's own manual.
- [What's proven](../start/proven.md): the status table for this release.
- [Known issues](../troubleshoot/known-issues.md): open defects and limits of this release.
- [Versions](../reference/versions.md): what one release is made of.

## New in the latest releases

- **Pages that could not be read, and a reason for every failed step (0.59.23).** A page whose text held one invisible line separator could not be read on any computer; now it can. A step that fails says why in the chat, and `/errors` lists the last ones. An icon without words that deletes or submits comes to you as a card instead of a refusal. New and off until you send it: `/cards word`, with which a browser step you ask for in the chat runs without a card. Orders, payments, iCloud changes and steps inside a task stay cards. Update the server; from 0.59.14, run the installer once on each computer too. Not yet used live. [Approvals](../use/approvals.md)
- **An approval is always answered, and GPT models no longer run out of room (0.59.21, 0.59.22).** After you approve, you always hear what happened, with a picture of the page. An approval sent after the card's 10 minutes brings a fresh card by itself. Replies on GPT models read more before they stop.
- **An unconfirmed press no longer locks the browser (0.59.20).** When a site did not answer after a click, every browser stopped until you sent `/webresolve`. Now nothing stops: the assistant looks at that page by itself and goes on, and other websites open meanwhile. An order button is still never pressed twice by itself, and a new order card says so when an earlier one on that website was never confirmed. [Approvals](../use/approvals.md)
- **Your iCloud, as a page in your own browser (0.59.20).** Notes, Reminders, iCloud Drive and Photos open as icloud.com on your Mac or PC, where you sign in once yourself; never in the cloud browser. Reading and downloads run at once. Everything that changes something is a card, in every browser mode and in tasks: typing in a note, a tick, New, Delete, Move, Share. Find My is only looked at. Update the server; the computers need nothing new after browser program 1.9.8. Tested on made-up pages in a real Chrome; not yet used live. [Site rules](../use/sites.md)
- **Long reviews, downloads and Chrome's own boxes (0.59.15).** A review of many or long documents goes on in parts by itself and ends with one complete answer. What the browser downloads is in your library, and can be sent into the chat. When a website wants your location, camera or microphone, you answer with a button in the chat.
- **"Continue as you", no price limits, every website, no cookie banners (0.59.14).** On your Mac or PC the assistant can press Chrome's own Google account box ("Continue as …") and a site's Google button; the first time on a site you approve it, because Google then gives the site your name, email and picture. An amount on a page no longer stops anything: an order or a payment comes to you as a card with its total, whatever it is. The built-in list of websites that were closed or only read is gone; banks and payment apps stay closed until you open them (`/sitepolicy`). Cookie banners are accepted and closed before a page is read. Update the server, then each computer (browser program 1.9.7). Tested in real Chrome with a stand-in for Google; not yet used live. [Sign-ins](../use/signin.md)
- **Any file, in the chat (0.59.13).** Ask for a file and the file itself arrives in the chat: any type, up to 50 MB, from your library or Google Drive, with no email in between. The Library tab has **Send to chat** beside **Download**, and now keeps every type of file, videos and engineering drawings included. Tested on the real gateway with a stand-in Telegram; not yet used live. [Memory and library](../use/memory.md)
- **The assistant does the work, and a reply keeps to its budget (0.59.11).** Requests are done in the chat; a background task starts when you ask for one, or by itself for legal work, research and an analysis of 25 or more documents. One reply may spend $0.50. Then it writes up what it has, its progress is saved, and you choose: "continue", or "assign an agent", which finishes it from everything already read. A running task can be changed, and a reply that fails says why.
- **Build material in the chat (0.59.8).** Source files in any common encoding are read as text, and a `.zip` or `.tar` you send is opened and read file by file instead of being stored unopened. With PROCURATOR-X 0.3.11 a code build or master run can take such files along as reference files; the approval names each file.
- **A Windows PC by its name, order pages, and dead sign-in links (0.59.7).** A PC added with a join code answers to "my PC". A button such as "View order details" is no longer refused because a card or password is named elsewhere on the page. The vault gets past a saved sign-in link that no longer works, and waits for an "I am human" box before it types. The Windows installer no longer asks for a server address it did not need. Update the server, then each computer.
- **Calls and voicemail on a new server, with real calls (0.59.3).** What stopped them on the first new server is fixed, a failed try can be repeated, and an approved email leaves only from the address in its review. iCloud replies go out in their thread, a failed send says why, and an email takes up to 30 recipients.
- **After the first new owner's install (0.59.2).** The setup page asks "Is this you?" before it makes anyone the owner, installers say when a step is missing, every Outlook answer names its mailbox, Outlook in Spanish is read as in English, and lists of emails hide sign-in codes.
- **Calls and Google on a new server (0.59.1).** Turn on calls from the dashboard, order by phone, calls in English and Spanish, and one Google sign-in for Calendar, Tasks, Contacts, Drive, Docs and sending. First used with a real number and a real Google account on December 23.
- **One look everywhere (0.58.9).** The dashboard, sign-in and passkey pages, the setup page and the installers have the design of this website, with the logo. The dashboard is dark on every device; **Settings › Appearance** has Dark, Light and Match this device, for each device by itself. Forms, numbered steps and tables work better on a phone.
- **Spanish (0.58.7, 0.58.8).** Telegram, approval cards, the server, Mac and Windows installers, setup and the dashboard, chosen once. Websites in Spanish get the same approval cards as websites in English. [PROCURATOR in Spanish](../setup/spanish.md)
- **Installers (0.58.6 to 0.58.8).** The server installer asks for your language first, and the Mac and Windows installers follow the computer's. A PROCURATOR-X builder is registered with one line on the server's console, with no second computer. [Install on a server](../setup/install.md)
- **Email (0.58.6).** Reply, reply all and forward in the same thread, attach any file from a received email, and send from Gmail, Yahoo and AOL mailboxes connected with an app password. [Email](../use/email.md)
- **PROCURATOR-X 0.3.15.** Files you send go along with a build, the workbench has a browser for tests, a run asks at its limits, and the review reads the whole change. It needs PROCURATOR 0.59.14. [Its pages](https://procurator.primaris-research.org/x/)

These pass automated tests; most have not run live yet. [What's proven](../start/proven.md) says which.

## A public preview

PROCURATOR has been in daily use on its maintainer's own accounts since November 2026, and its source has been public since December 2026. Releases below 1.0 are a **public preview**: the safety kernel (approvals, the vault, the never-list) is the most mature part; the installers and setup pages are the newest. Every feature carries the proof level it has earned, and nothing on these pages is a support promise.

`main` only ever holds releases, so installing or upgrading from the repository always gives the newest one. Each release is tagged `vX.Y.Z`; the tag builds the Mac package and attaches the installers and checksums.

## Deprecations

| What | Replaced by | Removed |
|---|---|---|
| The unversioned dashboard API paths (`/api/…`) | `/api/v1/…` | after one more release |
| The `procurator_session` cookie | `__Host-procurator` (read once so devices stay signed in) | on next sign-in |

## Roadmap, in the open

What is planned next is listed on the pages where you would look for it, marked **Not in this release**:

- **Agents:** two agents with shared context, for PROCURATOR-X 0.4. Its code is in open pull requests; [the design](../engineering/two-agents-shared-context.md) is published ahead of it.
- **Languages:** a fluent reviewer's pass over the Spanish, and the parts still in English.
- **Setup:** signed installers, an **Update** button and `procurator upgrade`, first-time phone activation from the dashboard, a support bundle.
- **Households:** a household layer on the admin's server (add a member in one step, upgrades in order).
- **Browsing:** platform kits beyond Salesforce, the rerun of the live benchmark after the browsing rework, the overnight live suite.
- **Building:** the add-on API v1. PROCURATOR-X (code builds on your own machines) is released on its own, as a preview: see [its pages](https://procurator.primaris-research.org/x/).
