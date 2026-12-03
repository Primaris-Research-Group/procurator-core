---
title: User guide
product: core
release: 0.56.1
status: reference
audience: owner
---
# User guide

The user guide is the manual: the same topics the assistant answers from when you ask it how to do something (`/manual` in the chat). Each topic says how proven it is.

| Topic | Status |
|---|---|
| [Start here](../../integrations/web-plugin/manual/start.md) | Proven |
| [Approvals and safety](../../integrations/web-plugin/manual/approvals.md) | Proven |
| [The dashboard](../../integrations/web-plugin/manual/dashboard.md) | Partly proven |
| [Your Mac and PC as browsers](../../integrations/web-plugin/manual/machines.md) | Proven |
| [Browsing websites](../../integrations/web-plugin/manual/browser.md) | Partly proven |
| [Errands on websites](../../integrations/web-plugin/manual/tasks.md) | Partly proven |
| [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md) | Partly proven |
| [Site rules](../../integrations/web-plugin/manual/sites.md) | Tested |
| [Email, calendar, contacts and texts](../../integrations/web-plugin/manual/email.md) | Proven |
| [Phone calls](../../integrations/web-plugin/manual/calls.md) | Proven |
| [Background tasks and agents](../../integrations/web-plugin/manual/work.md) | Proven |
| [Task packets](../../integrations/web-plugin/manual/packets.md) | Not proven |
| [Memory, profile and library](../../integrations/web-plugin/manual/memory.md) | Tested |
| [AI models, effort and cost](../../integrations/web-plugin/manual/models.md) | Proven |
| [Settings and privacy switches](../../integrations/web-plugin/manual/settings.md) | Tested |
| [Health](../../integrations/web-plugin/manual/health.md) (off by default) | Partly proven |
| [Home devices, posts, code builds](../../integrations/web-plugin/manual/devices.md) | Not proven |
| [Troubleshooting](../../integrations/web-plugin/manual/troubleshooting.md) | Reference |
| [What is proven](../../integrations/web-plugin/manual/status.md) | Reference |

**As a book.** `python3 bin/build_guides.py` builds the user guide, the [setup guide](../setup/README.md) and the [engineering guide](../engineering/README.md) as branded HTML and PDF in `dist/guides/`, from these same files.
