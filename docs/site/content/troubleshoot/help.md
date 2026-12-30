---
title: "Getting help"
level: reference
sources: ["SECURITY.md", "integrations/web-plugin/manual/testing.md"]
---
# Getting help

1. **Check first.** `/setup check` in chat, **Setup › Check everything** on the dashboard, or `sudo procurator doctor` on the server test every part live and give the fix for whatever fails.
2. **Search.** In chat, `/manual find WORDS` searches the same guide these pages are built from. On this site, use the search box, [Messages you may see](messages.md) and [Known issues](known-issues.md).
3. **Ask a question** in [GitHub Discussions](https://github.com/Primaris-Research-Group/procurator-core/discussions), in the Q&A category.
4. **Report a defect** as an [issue](https://github.com/Primaris-Research-Group/procurator-core/issues). Every defect becomes a test before it is fixed, so the more exact the report, the faster the fix.

## What to include

- The release (`/manual status` shows it) and the worker version (`browser_worker.py check`).
- The time it happened and the exact words you saw.
- For a browser problem: `/webshot` (password, code and card boxes are greyed out in every picture), or the task id.
- For a background task: `/job T-N`.
- `/webstats` output, and for the administrator the relevant log lines (see [Runbooks](runbooks.md#logs)).

!!! warning "Leave out what is yours"
    Before you post anything, remove names, addresses, account numbers, message text and page text that are not needed to show the problem. Never post `.env`, anything under `secrets/`, a token, a key or a password.

## Security problems

Do **not** open a public issue. Report privately: see [Reporting a vulnerability](../engineering/reporting-a-vulnerability.md).

## What not to expect

PROCURATOR is an open-source project, not a service. There is no support contract or response time. The project will not solve a website's bot check for you, and banks, brokerages and payment apps, closed until you open them, are at your own risk; see [Principles](../engineering/security-model.md#principles).
