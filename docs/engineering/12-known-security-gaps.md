---
title: Known security gaps
product: core
release: 0.56.1
status: reference
audience: engineer
---
# Known security gaps

An internal architecture and safety review in November 2026 listed what had to change before PROCURATOR could be shared. This page gives each finding and its state **as read in the 0.56.1 source**. Rows marked *to confirm* have not been re-checked against the code yet; every row is checked again at the first tagged release before this page is published.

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

## Found since, and fixed

The November review was followed by an outside rule review of the browser code against ten rules (only an approval executes; final and protected steps always reach the owner; type-then-send holds; retries never double an effect; page text is untrusted; passwords never pass through the model; no social sign-in or CAPTCHA solving; never-list and dangerous addresses refused; health portals read-only; the open browser relaxes only addresses). Its findings were fixed in 0.55.1:

- the never-list is checked on every navigation, redirect and landing address, not only on links that leave a site;
- social sign-in is refused in every mode and lane, and in the vault;
- a submit control, or any button in a form holding entries, is at least "commit" and needs a card;
- an entry that cannot be read back is not confirmed, so a combined send waits.

0.56.1 added: a button's warning inside a form is read again (it had been lost since Dec 1), and an error thrown inside a page can no longer carry the page's own words into the assistant's view.

Report a gap you find: [Reporting a vulnerability](../../SECURITY.md).
