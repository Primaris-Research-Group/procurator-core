---
title: Task packets
product: core
release: 0.56.1
status: not proven
audience: engineer
---
# Task packets

A task packet is long, multi-step work written as one or more Markdown files and handed to PROCURATOR: a goal, a "done when" checklist, facts, steps or journals, a cadence and a budget. It runs in work sessions on its cadence until it is done or needs you.

> **Proof level: Not proven.** The validator, the store and the Composer are built and unit-tested. A packet has not been run end to end live. Expect rough edges.

## A packet

```markdown
# Renew the parking permit
**Revision:** PERMIT-2026-12-01-r1
**Kind:** administrative
**Goal:** Renew the residential parking permit before it expires and save the confirmation.
**Done when:**
- The city's site shows a confirmation number for the renewal
- The confirmation is in the activity log
**Sites:** city-permits
**Budget:** $3

## Facts
- Permit zone: 4; vehicle: the one on the current permit
- Renew for 12 months

## Steps
1. type: browse: open the renewal form for the current permit and fill it from Facts; stop for my final submit.
2. type: ask: if the site asks for a document I have not given, ask me before continuing.
```

The start file opens with plain `**Key:** value` lines. Two shapes are accepted: short packets with **typed steps** (`1. type: browse: …`), and long packets with several files, a Mission section, a done-when gate and a **table of journals** instead of typed steps.

## Keys

| Key | Meaning | Rule |
|---|---|---|
| `Revision` | Your version label | 3–61 letters, digits, dots, dashes or underscores. Missing: the upload date is used |
| `Kind` | `administrative`, `research`, `legal`, `coding`, `engineering`, `health` | A stated kind that does not fit refuses; a guessed kind only warns |
| `Goal` | One sentence | Missing: taken from a Mission section or the title, with a warning |
| `Done when` | A bullet checklist | Missing: the packet can run but will not close on its own |
| `Cadence` | Minutes between work sessions | 60 to 1440; defaults by kind (2 to 8 hours) |
| `Budget` | Dollars | Pauses the packet when reached |
| `Model` | A model catalog name | |
| `Sites` | Saved logins the packet may use | Each must be saved first (`/siteconnect`) |
| `Deadline`, `Priority`, `Hours`, `Timezone` | Scheduling | Deadline is an ISO date to count for priority |
| `Deliverables`, `References`, `Triggers` | What it produces; library collections or items it reads; events that wake it | |
| `Grant`, `Connection` | For health packets: the health grant and the portal connection it works under | |
| `Agent` | The agent that runs it | Optional; otherwise selection picks |

**Step types:** `research`, `browse`, `mail`, `calendar`, `call`, `write`, `ask`, `wait`, `work`, `appointment`, `refill`, `portal_read`, `health_log` (and `build`, for PROCURATOR-X).

## What the validator checks

Up to 25 files, `.md` or `.txt`, 400,000 characters each, 2,000,000 in all. It refuses a packet that **carries a credential** (it scans every line), an unknown kind, step type or model, a cadence out of range, or a site whose login is not saved. It warns about a missing revision, goal or done-when list, a deadline that is not a date, an administrative packet with no action step, a research packet without deliverables, and a legal packet without a Rules section.

Nothing in a packet changes an approval: every send, submit, call or booking a packet's work reaches gets the same card as anywhere else. Packet sessions are never offered owner actions, and packet text is your instruction to the packet's sessions only.

## Writing one

- **Dashboard › Packets:** upload files, or start from one of the six templates (one per kind) with Copy.
- **The Composer** (Dashboard › Compose): describe the work, and a guided session drafts the files through structured tools; you review and save. Composer sessions have their own cost cap.
- In chat: `/mission NAME` shows a packet; pause, resume and answer its questions from the dashboard or in chat.

The user-side guide is [Task packets (missions)](../../integrations/web-plugin/manual/packets.md).
