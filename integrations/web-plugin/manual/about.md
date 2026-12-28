---
id: about
title: About this manual: status words and how to search it
audience: both
status: reference
version: 0.59.16
keywords: [manual, help, guide, status, proven, tested, legend, search, how to use the manual]
commands: [/manual]
tools: [procurator_manual]
since: 0.20.0
---
This manual is PROCURATOR's own guide. The same files answer you in Telegram (`/manual`) and answer the assistant when you ask it "how do I…" (the `procurator_manual` tool). Every topic has the same parts: what it does, how to use it, its status, troubleshooting, limits.

## Status words (used in every topic)
| Word | Meaning |
|---|---|
| Proven | Worked live on a real account and real machines, and the date is recorded. |
| Partly proven | Some paths worked live; others have not been run live yet, or failed. |
| Tested | Automated tests and/or the browsing lab pass. Not yet run live. |
| Not proven | Built, but no successful live run is recorded. Expect rough edges. |
| Limit | Does not work, is not supported, or is refused on purpose. |
| Reference | A guide page (this one, the status table, troubleshooting), not a feature. |

Status is per release. A feature can move up a level only when a live run is recorded; the assistant must use these words and never say a feature works when the manual says Tested or Not proven.

## How to read it in Telegram
- `/manual` lists the topics. `/manual browser` shows one topic; long topics come in pages (`/manual browser 2`).
- `/manual find WORDS` searches every topic, for example `/manual find card expired` or `/manual find /mailsend`.
- `/manual status` is the full tested-versus-proven table.
- `/manual troubleshooting` lists symptoms and what to do.
- `/manual commands` and `/manual tools` list everything this server has registered right now.

## Topics
start, links, approvals, routines, status, browser, tasks, machines, signin, sites, email, slack, calls, work, packets, memory, health, devices, models, settings, testing, troubleshooting, admin, releases, assistant.
