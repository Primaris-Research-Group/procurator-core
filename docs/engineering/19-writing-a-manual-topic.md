---
title: Writing a manual topic
product: core
release: 0.56.1
status: reference
audience: engineer
---
# Writing a manual topic

The user guide on this site, `/manual` in chat, and the assistant's answers to "how do I…" all come from the same files: `integrations/web-plugin/manual/*.md`. One topic per feature area. Write it once and all three show it.

## Front matter

```markdown
---
id: browser
title: Browsing websites: reading, tabs, screenshots
audience: both
status: partly proven
keywords: [browser, website, read page, screenshot, tab, tabs]
commands: [/webshot, /webrelaxed]
tools: [web_browser_open, web_browser_snapshot, web_owner_screenshot]
since: 0.1.0
---
```

| Field | Rule |
|---|---|
| `id` | Equals the file name |
| `title` | Short; the part before a colon is used as a label |
| `audience` | `user`, `assistant` or `both`. Topics for the assistant only are not published on this site |
| `status` | One of the manual's words: `proven`, `partly proven`, `tested`, `not proven`, `limit`, `reference`. This site shows it as the page's badge |
| `keywords` | Words people use; the search in chat ranks by them |
| `commands`, `tools` | Every command and tool the topic covers. Each must be registered; this site links each to its reference entry |
| `since` | The release that introduced the area |

## Body

Every feature topic has these sections, in this order: **What it does**, **How to use it**, **Status**, **Troubleshooting** (a table: `You see | What it means | What to do`), **Limits**. This site collects every topic's troubleshooting table into Messages you may see, so write the "You see" column in the exact words the user sees.

Write plainly, for the person using it. Use the status words exactly as the manual defines them, and never call a feature working when its status is Tested or Not proven. A status moves up only when a live run is recorded; put the date in the status table (`status.md`).

## What the manual test checks

`integrations/web-plugin/manual.test.mjs` runs with every deploy and fails when:

- a topic does not parse, has an unknown status or audience, or its id differs from its file name;
- the manual's version is not the plugin's version, or the status title or release history lacks this release;
- a registered command is not documented, or the manual names a command or tool that does not exist;
- a command written in the code is missing from `inventory.json` (a stale inventory);
- a topic carries a phone number, an e-mail address, an IP address, or a line of the private denylist when present;
- a topic is over 7,000 characters, or a feature topic lacks Status or Troubleshooting/Limits;
- everyday questions land on the wrong topic, or `/manual` stops paging, rendering or searching.

## After adding a command or tool

```bash
node bin/manual-inventory.mjs       # rewrites integrations/web-plugin/manual/inventory.json from the plugins themselves
cd integrations/web-plugin && node --test manual.test.mjs
python3 docs/site/build.py --src <exported tree> --preview   # this site; fails on a name the inventory does not register
```

A new topic also needs a line in this site's page map (`TOPICS` in `docs/site/build.py`) and in the navigation (`docs/site/zensical.toml`); the build fails until it has one.
