---
title: Architecture
product: core
release: 0.57.5
status: proven
audience: engineer
---
# Architecture

![The path of a request: phone, gateway, brokers, your computers; approvals only from the owner; the dashboard shows but does not approve](../images/guides/architecture.png)

## The parts
| Part | What it is | Where |
|---|---|---|
| **Gateway** | OpenClaw, in a pinned container. It runs the model conversation and the chat channel (Telegram today), and loads PROCURATOR's plugins | `compose.upstream.yaml` (pinned image), `compose.private.yaml` (local overrides) |
| **Plugins** | JavaScript modules inside the gateway: `procurator-web`, `procurator-mail`, `procurator-voice`. They declare the model's tools and the owner's commands, and pass each call to a broker | `integrations/*-plugin/` |
| **Brokers** | Python services (standard library only) that hold every credential and do the work: web (browsing, dashboard, vault, tasks, memory, health), mail, voice | `integrations/web/`, `integrations/mail/`, `integrations/voice-http/` |
| **Sockets** | Two Unix sockets per broker: `tools.sock` for calls that start with the model, `approval.sock` for the owner's commands | Under the broker's state folder; group-readable by the gateway only |
| **Relay** | How your computers reach the server: each pulls jobs over its own restricted SSH key | `integrations/builder/build-relay.py` |
| **Browser workers** | On your Mac or Windows PC: Chrome with your sign-ins, a driver per job, the vault's machine side | `integrations/browser-worker/`, driver `integrations/web-plugin/runner.cjs` |
| **Dashboard** | A private web app served by the web broker: overview, tasks, usage, machines, activity, vault, settings | `integrations/web/dashboard*.py` |

## A chat turn
1. You write to your bot. The gateway receives it and runs the model with the tools your agent allows.
2. The model calls a tool. The plugin checks it is declared and allowed (deny by default), then sends it to the broker over `tools.sock`.
3. The broker does the read or prepares the action. Text from pages, mail and documents comes back **fenced** as untrusted data and screened for instructions aimed at the assistant.
4. The reply goes back through the gateway to your chat.

## An approval
1. A tool that would send, submit, book, buy or post does not act. The broker prepares the exact action and its **fingerprint**: a SHA-256 hash of exactly what will run.
2. You get a card showing that action, with a **Copy approval line** button. The line carries the action's id and a code derived from the fingerprint.
3. You send the line. It reaches the broker only on `approval.sock`, which answers only the gateway itself or root on the server; the model has no way to write to it.
4. The broker checks the code against the fingerprint of what is about to run. If anything changed, the approval is void and you are shown the new version.

## A browser step
1. The web broker picks a computer (your computers first; see chapter 3) and queues a job.
2. That computer's worker pulls the job over the relay, starts one driver process for it, and attaches to its own Chrome (Playwright over the DevTools protocol).
3. The driver reads the page, acts within what was approved, and returns a snapshot. Sign-ins use the vault: the machine types the password; the model never sees it.

## Background work
Long tasks run as background sessions with their own limits (time, steps, cost), resume after a restart, and stop at `needs_owner` when they need you. Agents (twelve built in) choose the model, the helpers and the verifier, and the tools each role may use.

## Where state lives
| What | Where |
|---|---|
| Keys, the bot token, the gateway token | `/opt/procurator/.env` (mode 0600) |
| App passwords, OAuth tokens, the library key | `/opt/procurator/secrets/` and `/var/lib/procurator-*` (mode 0600 files) |
| Memory, library, tasks, activity, pending approvals | SQLite and files under `/var/lib/procurator-web` and `/opt/procurator/state` |
| Server settings | `/etc/procurator/instance.env` |
| Vault logins | Sealed per computer; the server stores and relays sealed data only |
| Chrome profiles and sign-ins | On each computer, under `~/Procurator/browser` |

The next chapters go deeper: [Approvals and risk classes](08-approvals-and-risk-classes.md), [Browsing and the vault](09-browsing-and-the-vault.md), [Agents and background work](10-agents-and-background-work.md), [Data and retention](11-data-and-retention.md), [Languages](21-languages.md). The next version adds a second agent beside your chat: [Two agents, shared context](22-two-agents-shared-context.md).

