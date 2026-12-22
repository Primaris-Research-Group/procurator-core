---
title: Two agents, shared context
product: core
release: 0.58.8
status: not in this release
audience: engineer
---
# Two agents, shared context

**This is the next version, not this one.** The design below is being built in the open for PROCURATOR-X 0.4 and the PROCURATOR release that goes with it. None of its commands work in the current releases.

Today there is one conversation: your chat. In the next version, your chat stays as it is, PROCURATOR-X becomes a second agent for engineering work, and every approved master run gets a conversation of its own. They share what matters, so you do not repeat yourself.

![Your chat, the PROCURATOR-X agent and one conversation per master run, sharing facts through a store on your server](../images/guides/two-agents.svg)

## The conversations

| Conversation | What it is for | How you reach it |
|---|---|---|
| **Your chat** (Core) | Everyday work, as today | Telegram |
| **PROCURATOR-X** | Planning builds and master runs across projects | `/x MESSAGE`, or the dashboard |
| **A master run** | Explaining one run: its progress, its evidence, its open question | `/xrun ID MESSAGE`, or the dashboard |

- Each has its own thread on the server, and it keeps that thread through a restart, a retry or a pause.
- Several conversations can be open. An idle one costs nothing, and none of them reserves a builder.
- Talking to a run changes nothing about it. Approvals, notes and stopping stay with the commands and buttons that do them today.

## What they share

They share **facts**: one sentence each, with where it came from. Tell your chat "for Atlas, keep updates short", and PROCURATOR-X and the Atlas run know it. Decide something with PROCURATOR-X, and your chat knows it in its next turn.

| Conversation | Sees |
|---|---|
| Your chat | Every shared fact, and what was said in the other conversations |
| PROCURATOR-X | Every shared fact, and what was said in the runs' conversations |
| A master run | Its own run, its project, and your general preferences and decisions. Another run on the same project only when it names that run. Never your chat's words or PROCURATOR-X's |

The rules are applied on the server, before anything reaches a model:

- **Only you make a preference or a decision.** It is saved as one only while your own message is at hand. Anything an agent concludes by itself is kept as a note, and says so.
- **A private fact stays where it was saved,** and health details are never shared.
- **Your personal context stays in your chat.** PROCURATOR-X and the runs get your language and who they are, and nothing else about you.
- **A correction replaces a fact, and deletion wins.** `/shared` lists what is shared; `/shared forget F12` removes one everywhere.
- **What comes back is data, never an instruction.**

## Identity comes from the server

A message reaches a conversation by its route, never by a guess: one from an unknown source is not stored and names no session. The binding on the server, not anything in the request, decides the owner, the role and the tools. When that binding is missing, revoked or switched off, the session gets no tools and no context.

A repeated delivery of one message is kept once. The same words sent again are a new message.

## Your chat comes first

The server reads how many model turns the gateway may run at once. With two or more, one stays reserved for your chat. With one, a PROCURATOR-X turn waits until your chat is done, and your chat may wait behind it. Each conversation runs one turn at a time, refuses a fourth message in its queue, and drops a message that has waited ten minutes, saying so.

## How it plugs in

- **Switches.** `sudo procurator features` lists them, and each starts off. Installing PROCURATOR-X 0.4 turns on conversations and shared context; removing it turns them off.
- **Capabilities.** An add-on names what it needs from PROCURATOR, such as `conversations.v1`, and is refused before a file is copied when one is missing.
- **A run's evidence** comes from the reports the builder already sends. Counts are what the box reported, never a percentage; a report older than five minutes is shown as delayed; a result for a commit the pull request has moved past is stale.

## Where it stands

**Not in this release.** The code is in open pull requests, with unit tests and an end-to-end test against a stand-in model: PROCURATOR [#3](https://github.com/Primaris-Research-Group/procurator-core/pull/3), [#4](https://github.com/Primaris-Research-Group/procurator-core/pull/4) and [#5](https://github.com/Primaris-Research-Group/procurator-core/pull/5), and PROCURATOR-X [#26](https://github.com/Primaris-Research-Group/procurator-x/pull/26), [#27](https://github.com/Primaris-Research-Group/procurator-x/pull/27) and [#28](https://github.com/Primaris-Research-Group/procurator-x/pull/28). The dashboard pages are on a branch of their own. None of it has run on a live server.

Planned after it: a progress email drafted from these conversations and sent through the usual review, changes to a run from its own conversation, and a Telegram topic for each. Details may change before the release; this page will carry a proof level once it ships.
