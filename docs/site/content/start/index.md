---
title: "What PROCURATOR is"
level: reference
sources: ["integrations/web-plugin/manual/admin.md", "docs/editions.md"]
---
# What PROCURATOR is

PROCURATOR is an administrative agent that one person runs for themselves. You talk to it in a chat app on your phone; it does the work on a server you rent and on your own Mac or Windows PC, and it asks before anything leaves your hands.

## What it does

| Area | In short | Guide |
|---|---|---|
| Email, calendar, contacts | Reads, searches and drafts Gmail and iCloud mail; sends only after your approval. Reads Outlook in your own signed-in browser. Calendar events, reminders, tasks | [Email](../use/email.md) |
| Websites | Opens a real Chrome on your Mac or PC (or a cloud browser for non-sensitive pages), reads pages, fills forms and carts, and stops for you before anything final | [Browser](../use/browser.md), [Errands](../use/tasks.md) |
| Sign-ins | Passwords sealed for one machine and typed there, never seen by the model; you approve each sign-in with Face ID | [Sign-ins and the vault](../use/signin.md) |
| Phone calls | Places calls you approve, lets you listen in, and reports with a transcript | [Calls](../use/calls.md) |
| Background work | Longer tasks that run while you do something else, handled by one of 12 built-in agents or your own | [Background tasks](../use/work.md) |
| Memory and documents | A searchable memory of your chats, files you send, and documents from Drive | [Memory](../use/memory.md) |
| Dashboard | Usage and cost, machines, activity, agents, the vault, exports | [Dashboard](../use/dashboard.md) |

How well each of these is proven is on [What's proven](proven.md).

## The parts

```
your phone (chat app) ──► your server: OpenClaw gateway (container)
                                       ├─ web, mail and voice plugins
                                       └─ PROCURATOR brokers (hold the credentials, apply the rules)
                                              │
                         your Mac / Windows PC ◄┘  browser worker: Chrome with your sign-ins
```

- **The gateway** is [OpenClaw](https://github.com/openclaw/openclaw) (MIT), pinned to one image per release. It runs the chat channel, the AI models and the sessions.
- **Three plugins** (web, mail, voice) give the model its tools. Every tool is declared in a connector manifest with a risk class.
- **The brokers** are Python services outside the container. They hold every credential and decide what may run; the model reaches them only through a socket and never sees a password or key.
- **Browser workers** on your own computers drive Chrome with your sign-ins. Your computers come first; a cloud browser is the fallback for pages that are not sensitive, and is never used for health portals.

The full picture is in [Architecture](../engineering/architecture.md).

## Editions

| Edition | What it is | On this site |
|---|---|---|
| **PROCURATOR** | Everything above | Yes |
| **PROCURATOR-X** | An add-on laid over a matching PROCURATOR release: code builds on your own Mac or PC, with build approvals by passkey | Not in this release |

An add-on reaches the core only through declared extension points, and the core never imports add-on files. See [Add-ons](../engineering/add-ons-and-layers.md).

## Licence and project

- Licence: **Apache License 2.0**. The OpenClaw gateway is MIT-licensed; its notice ships with the source.
- A **Primaris Research Group** project. PROCURATOR is not affiliated with, endorsed by or sponsored by any website, company or service named on these pages; names appear only to say what was tested.
- Not independently audited. See [Security](../engineering/security-model.md).

## Who it is for

One owner per server. Everything is built around one person approving their own actions: one chat account is allowed to command it, and the dashboard cannot approve anything that leaves the box. A household works as one server per person, each with their own bot, passkey and model key, sharing computers by Windows account; that setup is written in the [setup guide](../setup/household-network.md) and is **Not proven** until its first real run. Several people on one install is **Not in this release**.
