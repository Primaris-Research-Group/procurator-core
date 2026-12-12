---
id: packets
title: Task packets (missions) and the Packet Composer
audience: both
status: not proven
keywords: [mission, missions, packet, task packet, multi-day, composer, compose, cadence, deadline, event, inbound, wake, compose]
commands: [/mission, /compose, /eventroute, /composerbench, /buildfrom]
tools: [mission_compose, mission_list, mission_get, mission_next, mission_log, mission_fact, mission_question, mission_deadline, mission_propose_done, mission_wake, mission_watch]
since: 0.10.0
---
## What it does
A **task packet** describes a job worked through over days: the goal, what "done" looks like, the facts, what to do when a step fails, and limits (budget, hours, deadline, saved logins, health grant). A running packet is a **mission**: it wakes on a cadence, does the next step, logs it and asks you when it must.

## How to use it
- Make one by chat: `/compose describe the job` (or the Compose tab on the dashboard). The Composer asks questions, shows the packet as it grows, checks it, previews the plan and saves a **draft**. It never runs anything.
- Activate it yourself: `/mission activate NAME`. Control: `/mission pause|resume|close NAME`, `/mission cadence NAME MINUTES`, `/mission budget NAME AMOUNT|none`, `/mission model NAME sonnet|opus|sol|terra|haiku|main`, `/mission dryrun NAME` (a plan with no actions).
- `/mission upload [name]` gives a link to upload a packet folder.
- `/eventroute SOURCE KIND PACKET` wakes a packet when an email or event of that kind arrives.
- Every action inside a mission keeps its normal card (email, call, browser).

## Status
Not proven: missions and the Composer pass their tests (`/composerbench` runs 8 scripted owners), but no packet has been run end to end live. Try one with `/mission dryrun` first and watch the first live steps.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| A packet is a draft | Composer packets start as drafts | `/mission activate NAME` |
| The mission does nothing | It waits for its cadence or a question | `/mission NAME`; answer its question |
| "over budget" | The packet budget is used up | `/mission budget NAME AMOUNT` |
