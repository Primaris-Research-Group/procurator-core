---
title: Known security gaps
product: core
release: 0.57.5
status: reference
audience: engineer
---
# Known security gaps

An internal architecture and safety review in November 2026 listed what had to change before PROCURATOR could be shared. This page gives each finding and its state **as read in the 0.56.1 source**, and then what the 0.57 releases added. Rows marked *to confirm* have not been re-checked against the code since; they are open items, not assurances.

> **Not an audit.** The review was done inside the project. PROCURATOR has not been independently audited.

## Release blockers

| Id | Finding | State at 0.56.1 |
|---|---|---|
| B1 | The owner's identity was written into code and prompts | **In progress.** The release repositories were exported behind the denylist, literal and secret scans (all at zero); the working source is being cleaned so that releases can be cut from the repositories directly |
| B2 | Deployment artefacts and history in the tree | **Built.** The public tree is an allow-listed export with fresh history, not a push of the working copy |
| B3 | Synthetic test services (a mock health record, a mock pharmacy) deployed by default | **Built for new installs.** `PROCURATOR_TEST_SERVICES` is off on new installs |
| B4 | No licence, notice or security policy | **Built.** Apache-2.0, the OpenClaw notice and a current `SECURITY.md` ship with the source |

## High

| Id | Finding | State at 0.56.1 |
|---|---|---|
| H1 | The approval socket trusted the caller by socket path and file mode | **Tested.** The broker asks the kernel who is calling (`SO_PEERCRED`) and answers only the gateway process and root on the server (0.55.1, fixed for stacked init processes in 0.55.2) |
| H2 | Hard limits were implicit and scattered | **Partly built.** Home-device rules are in `policy/hard-blocks.json`; the purchase cap, card rule, credit applications and the never-list are enforced in code but not yet in one policy file |
| H3 | State at rest is plain text protected by file mode | **Open.** Library files can be encrypted (AES-256-GCM, optional); memory, tasks, the activity log and the library's index are not encrypted |
| H4 | The gateway's configuration-schema check covered one plugin | *To confirm* |
| H5 | Gateway hooks run with conversation access | *To confirm*: to be documented and scoped |

## Medium

| Id | Finding | State at 0.56.1 |
|---|---|---|
| M1 | `/webtask` compared 16 hex characters of the content hash | **Tested.** The full SHA-256 is checked on the server (0.55.1) |
| M2 | Mail and document bodies are not injection-screened (they are fenced) | **Open** (*to confirm*) |
| M3 | Notes the model writes to memory are read back into prompts | **Open.** They are the model's own writing and should be tagged and kept out until you confirm them |
| M4 | Approval windows differ by kind; mail drafts never expired | *To confirm.* Today's windows: 10 minutes for browser and call cards, 30 for email, trash and calendar |
| M5 | No daily caps on call minutes or browser sessions; the daily budget pauses packets but not chat or calls | *To confirm* |
| M6 | Errors swallowed in places without a counter | *To confirm* |
| M7 | The brokers run as root on the host | **Open.** The web broker's service runs as root; dropping root is planned |
| M8 | Builds run on the owner's own computer | PROCURATOR-X; not in this release |

## New with the 0.57 releases

| Id | Gap | State at 0.57.5 |
|---|---|---|
| N1 | The Mac package and the Windows installer are not signed or notarized | **Open.** Preview installers: the operating system asks the owner to confirm once. Each release publishes SHA-256 checksums; signing is the next step |
| N2 | A group of servers that shares one Google sign-in client through the optional relay also shares that client's secret, which ships with their release | **Open, by design of a shared web client.** The relay never sees a token and each server exchanges its own code with its own PKCE verifier; a server with its own client (`bin/set-oauth-client.sh google`) is not affected |
| N3 | The dashboard can now start changes that need root (a computer's key, a model key in the gateway's environment, the phone line) | **Tested.** The web broker cannot make them itself: it writes a request that a root applier validates against a fixed list of actions, and each one needs a passkey session; adding a computer and buying a number also need an assertion bound to that exact change |
| N4 | Routines let an approved step run without a card | **Tested.** Off by default; saved only with a passkey; eight checks before every press; money, messages, sign-ins, deletions and record-keeping sites can never be routines. Not yet run on a live website |
| N5 | Handover gives other AI apps access to research | **Tested.** Off by default; per-app grants; health work, Google's answers and approval codes never leave; work that comes back is stored as outside work and never acted on |

## Found with the 0.58 releases

| Id | Gap | State at 0.58.8 |
|---|---|---|
| N6 | The rules that decide whether a click needs the owner are lists of words, and they read only English. On a page in Spanish, buttons such as "Comprar ahora", "Pagar" and "Enviar" were treated as ordinary links, and "1.284,20" was read as 1.28 against the spending limit | **Fixed in 0.58.7. Tested**, not yet run on a live website in Spanish. Servers older than 0.58.7 have the gap: [upgrade](../setup/upgrade-and-backup.md) before using websites in Spanish |
| N7 | A page in a third language | **Tested.** No button on it counts as routine; each one goes to the owner. Links and choices that only select something are not stopped ([Languages](21-languages.md)) |

## Found since, and fixed

The November review was followed by an outside rule review of the browser code against ten rules (only an approval executes; final and protected steps always reach the owner; type-then-send holds; retries never double an effect; page text is untrusted; passwords never pass through the model; no social sign-in or CAPTCHA solving; never-list and dangerous addresses refused; health portals read-only; the open browser relaxes only addresses). Its findings were fixed in 0.55.1:

- the never-list is checked on every navigation, redirect and landing address, not only on links that leave a site;
- social sign-in is refused in every mode and lane, and in the vault;
- a submit control, or any button in a form holding entries, is at least "commit" and needs a card;
- an entry that cannot be read back is not confirmed, so a combined send waits.

0.56.1 added: a button's warning inside a form is read again (it had been lost since Dec 1), and an error thrown inside a page can no longer carry the page's own words into the assistant's view.

Report a gap you find: [Reporting a vulnerability](../../SECURITY.md).
