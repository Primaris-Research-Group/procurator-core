---
title: User guide
product: core
release: 0.57.5
status: reference
audience: owner
---
# User guide

The user guide is the manual: the same topics the assistant answers from when you ask it how to do something (`/manual` in the chat). Each topic says how proven it is. It is published, with search, at [docs.primaris-research.org/procurator/use/](https://docs.primaris-research.org/procurator/use/).

| Topic | Status |
|---|---|
| [Start here](../../integrations/web-plugin/manual/start.md) | Proven |
| [Setup: every part and its next step](../../integrations/web-plugin/manual/setup.md) | Tested |
| [Approvals and safety](../../integrations/web-plugin/manual/approvals.md) | Proven |
| [Routines: fewer cards for a step you repeat](../../integrations/web-plugin/manual/routines.md) | Tested |
| [The dashboard](../../integrations/web-plugin/manual/dashboard.md) | Partly proven |
| [Your Mac and PC as browsers](../../integrations/web-plugin/manual/machines.md) | Proven |
| [Browsing websites](../../integrations/web-plugin/manual/browser.md) | Partly proven |
| [Errands on websites](../../integrations/web-plugin/manual/tasks.md) | Partly proven |
| [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md) | Partly proven |
| [Site rules](../../integrations/web-plugin/manual/sites.md) | Tested |
| [Email, calendar, contacts and texts](../../integrations/web-plugin/manual/email.md) | Proven |
| [Phone calls and voicemail](../../integrations/web-plugin/manual/calls.md) | Proven |
| [Background tasks and agents](../../integrations/web-plugin/manual/work.md) | Proven |
| [Research that builds on itself](../../integrations/web-plugin/manual/research.md) | Tested |
| [Handover to Claude, ChatGPT or Codex](../../integrations/web-plugin/manual/handover.md) | Tested |
| [Task packets](../../integrations/web-plugin/manual/packets.md) | Not proven |
| [Memory, profile and library](../../integrations/web-plugin/manual/memory.md) | Tested |
| [AI models, effort and cost](../../integrations/web-plugin/manual/models.md) | Proven |
| [Settings and privacy switches](../../integrations/web-plugin/manual/settings.md) | Tested |
| [Health](../../integrations/web-plugin/manual/health.md) (off by default) | Partly proven |
| [Home devices, posts, code builds](../../integrations/web-plugin/manual/devices.md) | Not proven |
| [Troubleshooting](../../integrations/web-plugin/manual/troubleshooting.md) | Reference |
| [Testing and checks](../../integrations/web-plugin/manual/testing.md) | Reference |
| [What is proven](../../integrations/web-plugin/manual/status.md) | Reference |
| [For the administrator](../../integrations/web-plugin/manual/admin.md) | Proven |
| [Release history](../../integrations/web-plugin/manual/releases.md) | Reference |
| [Links](../../integrations/web-plugin/manual/links.md) | Reference |
| [About this manual](../../integrations/web-plugin/manual/about.md) | Reference |

**As a book.** `python3 bin/build_guides.py` builds the user guide, the [setup guide](../setup/README.md) and the [engineering guide](../engineering/README.md) as branded HTML and PDF in `dist/guides/`, from these same files.
