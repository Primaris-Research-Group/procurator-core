---
title: Security model
product: core
release: 0.57.5
status: tested
audience: engineer
---
# Security model

**PROCURATOR is not independently audited.** This chapter states the design and what the release's checks verify; `SECURITY.md` says how to report a vulnerability.

## Trust boundaries
| Trusted | Not trusted |
|---|---|
| The owner, through their own chat account and passkey | Web pages, emails, documents, transcripts, calendar text |
| The brokers and the plugins' gates (code) | The model's decisions about what to do next |
| The owner's computers, each with its own key | Other people's assistants, even on the same PC |

## One approval path
- Every model tool is declared in a connector manifest (`integrations/web/connectors/*.json`) with a risk class: `read`, `draft`, `own_write`, `owner`, `external`, `public`. An undeclared tool refuses.
- Anything that sends, posts, calls, submits or pays is `external` and needs an approval bound to the full SHA-256 fingerprint of the exact action. Cards expire (10 minutes for browser and call cards, 30 for email and calendar).
- Approvals arrive only on `approval.sock`. The broker checks who is asking (the peer's process): it answers the gateway process and root on the server, and refuses any other process, including others inside the gateway's container.
- The model has no shell, process or file-writing tool.
- The dashboard shows and explains. It has no endpoint that approves a send, a call, a booking, a post or a purchase on a website. With the owner's passkey it approves vault sign-ins and changes to the installation itself: adding a computer, saving a routine, buying the assistant's own phone number, saving a service key.
- A routine (chapter 8) is the one case where an approved step runs again without a new card. It is saved only with a passkey, covers one low-stakes step on one kind of page, is checked eight ways before every press, and can never cover money, messages, sign-ins or deletions. It is off by default.

## Untrusted text
Page text, mail bodies and documents are wrapped as untrusted data before the model sees them and screened for instructions aimed at the assistant (a heuristic, plus a small model on browser tasks). They are never treated as instructions, whatever they say.

## Websites
- **Never-list:** banks, brokerages and payment apps are refused before any browser starts, until the owner opens one with `/sitepolicy` (0.59.14). There is no built-in list of read-only sites any more; the owner can make any site read-only, or keep its final button for himself.
- **Health portals** open only on the owner's own computers, never in the cloud browser. Health values are labeled at the source and checked at every exit.
- **Bot checks and CAPTCHAs are never solved** by PROCURATOR, and input is not disguised as human. The owner clears them in a window on their own computer and can take over at any time.

## The vault
Saved logins are sealed for one machine and typed by that machine. The model never sees a password. Each sign-in needs the owner's approval with their passkey (Face ID). Since 0.60.0 that approval is over a picture of the page and the places marked on it; the computer refuses to type when the address, the picture or a mark is not the one that was signed. A model proposes the places and can only point: it sees the page's picture, never a value, and nothing it answers types anything. A site's second step (a code, a choice of where to send it) is handled only inside an approved vault sign-in.

## Computers
Each computer has its own SSH key, pinned to one mode on the server (browser jobs or build jobs, never both). A browser key cannot fetch build work, and the reverse.

## Secrets and data
Keys and tokens live in the server's `.env` (mode 0600) and the brokers' state folders, never in the model's context. A key entered on the dashboard (Settings › API keys) is checked, saved and never shown again; the assistant is never asked to carry a key, a password or a code, and refuses one pasted in chat.

The web broker runs with a read-only view of the system. The few setup changes that need root (a computer's key, a model key in the gateway's environment, the phone line) go through a separate root applier that accepts a fixed list of actions and validates each request. Memory keeps chat turns and task records for 400 days; health-labeled text is not indexed.

## The dashboard and the remote connector
- The dashboard signs in with a passkey or a one-time chat link (`/panel`). Its cookie is `__Host-procurator` (Secure, HttpOnly, SameSite=Strict); every write needs a CSRF header and this site's Origin. Build and vault actions need a fresh passkey assertion bound to that exact request.
- Apps connected through the remote MCP connector (OAuth 2.1 with PKCE, a passkey consent per app) can search and read memory (never health, matters only when allowed), save a conversation and queue a task that starts only after the owner's `/mcprun`. They cannot send, call, book or buy. Chapter 13.

## Fail closed
- An approval whose content changed is refused, never "close enough"; a repeated approval line does nothing again.
- A press whose result is unknown is never repeated by itself; a second press needs its own card, and a third is not offered.
- An entry that cannot be read back never counts as typed, so a combined send waits.
- A work session whose setup cannot be loaded does not start; a health task whose model cannot be set stops.
- Library encryption with a missing or wrong key reads and writes nothing in a weaker form.

## Principles
- **The owner is the human in the loop.** Anything that leaves their hands waits for their approval of its exact content; they can take over any browser and stop everything (`/stopall`). The assistant never deploys, restarts or changes the server.
- **It does not pretend to be a person:** no CAPTCHA solving, no humanized input, no proxies or rotating addresses, no social sign-in.
- **Websites:** every one is open except banks, brokerages and payment apps, which only the owner opens (`/sitepolicy`, 0.59.14), and what he closes himself. A human check, a block or an account warning stops the assistant; nothing works around one. `/gsearch` uses Google's API under its terms.
- **It tells the truth about itself:** no fake success; features carry the proof level they have earned; missing facts are delivered as marked blanks, never invented.
- **No telemetry:** PROCURATOR's own code sends nothing to the project.

## Known gaps
The findings of the November 2026 safety review and their state at this release are in chapter 12. The project has not been independently audited.

## Release gates
Every release passes a scan for owner values (a private denylist), a scan for personal literals (`bin/release.py literals`), a secret scan (gitleaks, over the whole history) and every test suite. Chapter 6 lists them.

## What the deploy test checks on a live box
The maintainers' deploy test runs these on the server after each deploy: the owner socket refuses a process inside the gateway's container; the model has no shell; owner-only actions are refused to the assistant; banks are refused; relay keys cannot cross modes; cloud CAPTCHA solving is off; health portals are refused in the cloud browser; a sign-in's second step is refused outside an approved sign-in.
