---
title: "What PROCURATOR is"
level: reference
sources: ["integrations/web-plugin/manual/admin.md", "docs/editions.md"]
---
# What PROCURATOR is

PROCURATOR is an autonomous administrative agent that one person runs for themselves. You talk to it in a chat app on your phone; it does the work on a server you rent and on your own Mac or Windows PC, and it asks before anything leaves your hands.

Three things set it apart:

- **Approval is enforced outside the model.** Anything that sends, submits, calls, books or pays comes to your phone as a card that shows exactly what will go out. Your approval is bound to a fingerprint of that content and checked by a separate process; if the content changes, the approval is void. The model cannot produce an approval.
- **The model never holds a credential.** Passwords are sealed to each of your computers and typed there by the vault after your Face ID. Keys and tokens live with root-owned brokers on your server. A page that tries to talk the model into something has nothing to steal.
- **It runs where your accounts already are.** Browsing happens in Chrome on your own Mac or PC, from your home connection, signed in as you. There is no PROCURATOR cloud and no account with us.

## What it does

| Area | In short | Guide |
|---|---|---|
| Email, calendar, contacts | Reads, searches and drafts Gmail, iCloud, Yahoo and AOL mail, and replies or forwards in the same thread; sends only after your approval. Reads Outlook in your own signed-in browser. Calendar events, reminders, tasks | [Email](../use/email.md) |
| Websites | Opens a real Chrome on your Mac or PC (or a cloud browser for non-sensitive pages), reads pages, fills forms and carts, and stops for you before anything final | [Browser](../use/browser.md), [Errands](../use/tasks.md) |
| Sign-ins | Passwords sealed for one machine and typed there, never seen by the model; you approve each sign-in with Face ID. Import your logins from Chrome, Apple Passwords or your password manager | [Sign-ins and the vault](../use/signin.md) |
| Phone calls | Places calls you approve, lets you listen in, and reports with a transcript. Answers the calls you miss as your voicemail | [Calls](../use/calls.md) |
| Background work | Longer tasks that run while you do something else, handled by one of 12 built-in agents or your own, and checked by a second model (from another provider when you have connected one) | [Background tasks](../use/work.md) |
| Research | Keeps every search and source, never searches a settled question twice, reads cases and regulations by citation, and can hand a matter to Claude, ChatGPT or Codex and check what comes back | [Research](../use/research.md), [Handover](../use/handover.md) |
| Routines | A low-stakes step you have approved three times can be saved, with your passkey, to run with one card or none, inside fixed limits. Off by default | [Routines](../use/routines.md) |
| Memory and documents | A searchable memory of your chats, files you send, and documents from Drive | [Memory](../use/memory.md) |
| Languages | Writes to you in English or Spanish: chat, approval cards, setup, installers and dashboard | [PROCURATOR in Spanish](../setup/spanish.md) |
| Dashboard | Usage and cost, machines, activity, agents, the vault, exports, and a Setup page that lists every part with its next step | [Dashboard](../use/dashboard.md), [Setup](../use/setup.md) |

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
| **PROCURATOR-X** | An add-on laid over a matching PROCURATOR release: code builds on your own Mac, PC or a separate workbench server, with build approvals by passkey. In preview, in its own repository. Its next version adds [a second agent that shares context with your chat](../engineering/two-agents-shared-context.md) | No: [its own pages](https://procurator.primaris-research.org/x/) |

An add-on reaches the core only through declared extension points, and the core never imports add-on files. See [Add-ons](../engineering/add-ons-and-layers.md).

## Licence and project

- Licence: **Apache License 2.0**. The OpenClaw gateway is MIT-licensed; its notice ships with the source.
- A **Primaris Research Group** project. PROCURATOR is not affiliated with, endorsed by or sponsored by any website, company or service named on these pages; names appear only to say what was tested.
- Not independently audited. See [Security](../engineering/security-model.md).

## Who it is for

One owner per server. Everything is built around one person approving their own actions: one chat account is allowed to command it, and the dashboard has no way to approve a send, a call, a booking or a post. A household works as one server per person, each with their own bot, passkey and model key, sharing computers by Windows account; that setup is written in the [setup guide](../setup/household-network.md) and is **Not proven** until a member has been added by following it as written. Several people on one install is **Not in this release**.
