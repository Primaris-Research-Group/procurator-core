# Roadmap

What is planned, in the open. Nothing here is a promise or a date; each item moves to the changelog when it ships, with the proof level it has earned. What works today is in [the status table](../integrations/web-plugin/manual/status.md).

## Shipped in 0.57 (December 2026)

| Item | Release |
|---|---|
| A first install that reaches its setup link with nothing typed by hand; the first passkey made in setup; `sudo procurator` on the server | 0.57.0 |
| Routines; voicemail for your cell; a Windows PC two people share | 0.57.0 |
| Research that builds on itself; Handover to Claude, ChatGPT and Codex; sources by citation | 0.57.2, 0.57.3 |
| The Setup guide (`/setup`, `procurator doctor`); a computer joins with a code; passwords imported into the vault; the Phone page | 0.57.4 |
| Setup without a terminal: Settings › API keys, Your details for forms; `PROCURATOR-for-Mac.pkg` and `PROCURATOR-for-Windows.cmd`; Haiku in the chat | 0.57.5 |

## Shipped in 0.58 (December 2026)

| Item | Release |
|---|---|
| Tasks waiting for you close; long errands keep going on one approval; saved logins on every computer | 0.57.6 to 0.57.9 |
| Handover packs sent to your phone; heavy research prepared for your own ChatGPT or Claude plan | 0.57.10, 0.58.0 |
| Token guardrails: limits on one reply, the cheaper step worker, medium effort, the 5-minute prompt cache | 0.58.1, 0.58.2 |
| Fewer approval cards on routine errands (`/cards`); Sign in with Google in the vault (browser worker 1.9.0) | 0.58.3 |
| Read-only tasks that start by themselves and keep their own rules; a locked Mac that says so | 0.58.4, 0.58.5 |
| Email: reply, reply all and forward in the thread, any file from a received email, sending from app-password mailboxes; long Google Docs corrected in place; PROCURATOR-X builders registered from the server's console | 0.58.6 |
| Spanish: Telegram, approval cards, the installers, setup and the dashboard; the approval rules read websites in Spanish | 0.58.7, 0.58.8 |

## Shipped in 0.59 (December 2026)

| Item | Release |
|---|---|
| Faster browsing; Outlook messages written in one step | 0.59.0 |
| Calls and voicemail turned on from the dashboard, orders by phone, calls in Spanish; one Google sign-in for a new server | 0.59.1 |
| What stopped the first new owners on their own servers, in the installers, setup and email | 0.59.2, 0.59.3 |
| A Windows PC that answers to its name; order pages; the vault past dead sign-in links | 0.59.7 |
| Source files and archives sent in the chat are read, and can go along with a code build | 0.59.8 |
| The assistant does the work in the chat; $0.50 a reply, then "continue" or "assign an agent"; six tasks at once; failures with a code | 0.59.11 |
| "Continue as", every website open, no price limits, cookie banners, any file into the chat, Slack read only | 0.59.14 |

## Next

| Area | Item |
|---|---|
| Release | **0.59.15 to 0.59.23, built and tested, in [an open pull request](https://github.com/Primaris-Research-Group/procurator-core/pull/27):** long reviews in parts, downloads into the library, Chrome's own questions as buttons, icloud.com in your own browser, no lock after an unanswered press, an approval that is always answered, `/cards word` |
| Memory | **A baseline of what memory finds today,** in English and Spanish, before anything about it changes; then procedures learned from verified errands, as suggestions that never approve anything |
| Agents | **Two agents with shared context:** your chat stays as it is, PROCURATOR-X becomes a second agent for engineering work, each master run gets its own conversation, and they share your decisions. Being built in open pull requests for PROCURATOR-X 0.4 ([the design](engineering/22-two-agents-shared-context.md)) |
| Languages | A fluent reviewer's pass over the Spanish, and the parts still in English ([the list](setup/spanish.md#still-in-english)) |
| Setup | Signed and notarized installers for Mac and Windows |
| Setup | An **Update** button and `procurator upgrade`, `backup`, `rollback` |
| Setup | A support bundle: one file with the versions and logs a helper needs, with your data left out |
| Proof | A new server set up from the guide alone, without the maintainer beside it |
| Proof | The rerun of the live browsing benchmark after the browsing rework, published either way |
| Proof | First live runs of Routines, and of Handover with Claude and ChatGPT |

## Later

| Area | Item |
|---|---|
| Households | A household layer on the admin's server: add a member in one step, upgrades in order, spend and health in one place |
| Browsing | Platform kits beyond Salesforce (patient portals, HR systems) |
| Editions | PROCURATOR-X ([Preview 1](https://procurator.primaris-research.org/x/), in its own repository): master runs that end verified, then its lab inside a run; the add-on API v1 |
| Setup | An app that rents and sets up the server for you |
| Accounts | Google's verification of a shared sign-in client, so a new server needs no Google Cloud project |
| Channels | Slack or Teams as additional owner channels (reading Slack is in 0.59.14) |
| Security | An independent audit. The internal review's open items are in [Known security gaps](engineering/12-known-security-gaps.md) |
