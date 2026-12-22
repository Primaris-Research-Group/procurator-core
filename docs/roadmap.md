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

## Next

| Area | Item |
|---|---|
| Agents | **Two agents with shared context:** your chat stays as it is, PROCURATOR-X becomes a second agent for engineering work, each master run gets its own conversation, and they share your decisions. Being built in open pull requests for PROCURATOR-X 0.4 ([the design](engineering/22-two-agents-shared-context.md)) |
| Languages | A fluent reviewer's pass over the Spanish, and the parts still in English ([the list](setup/spanish.md#still-in-english)) |
| Setup | Signed and notarized installers for Mac and Windows |
| Setup | An **Update** button and `procurator upgrade`, `backup`, `rollback` |
| Setup | Turning phone calls on for the first time from the dashboard, and a test-call button |
| Setup | A support bundle: one file with the versions and logs a helper needs, with your data left out |
| Proof | The installers and the Setup guide run by other people on new servers and new computers |
| Proof | The rerun of the live browsing benchmark after the browsing rework, published either way |
| Proof | First live runs of Routines, Handover and voicemail |

## Later

| Area | Item |
|---|---|
| Households | A household layer on the admin's server: add a member in one step, upgrades in order, spend and health in one place |
| Browsing | Platform kits beyond Salesforce (patient portals, HR systems) |
| Editions | PROCURATOR-X ([Preview 1](https://procurator.primaris-research.org/x/), in its own repository): its first live runs on tester boxes, then its lab; the add-on API v1 |
| Setup | An app that rents and sets up the server for you |
| Accounts | Google's verification of a shared sign-in client, so a new server needs no Google Cloud project |
| Channels | Slack or Teams as additional owner channels |
| Security | An independent audit. The internal review's open items are in [Known security gaps](engineering/12-known-security-gaps.md) |
