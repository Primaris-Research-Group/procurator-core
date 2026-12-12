---
id: links
title: Links: your dashboard, the documentation, the source code and where to ask
audience: both
status: reference
keywords: [link, links, resources, resource links, url, address, website, web site, docs, documentation, install guide, github, repository, source code, discussions, support, report a bug, security report, dashboard link, dashboard address]
commands: [/panel, /dashboard, /manual]
tools: [procurator_manual]
since: 0.56.5
---
## On your server
| What | Where |
|---|---|
| Your dashboard | `…/assistant/dashboard`. Send `/panel` (or `/dashboard`) in Telegram for a private sign-in link that works once, for 45 minutes |
| Dashboard sign-in with a passkey | `…/assistant/dashboard/signin` |
| This manual | `/manual` in Telegram; the assistant reads the same topics |

The assistant fills in your server's own address where this page shows `…`. It cannot sign you in or send the one-time sign-in link itself: that stays your command, so a page or an email can never get the assistant to hand one out.

## Public
| What | Where |
|---|---|
| Home page | https://procurator.primaris-research.org/ |
| Documentation | https://docs.primaris-research.org/procurator/docs/ |
| Install guide | https://docs.primaris-research.org/procurator/setup/install/ |
| Installers for a Mac or a Windows PC | https://docs.primaris-research.org/procurator/setup/downloads/ |
| What is proven (the test record) | https://docs.primaris-research.org/procurator/start/proven/ |
| Source code | https://github.com/Primaris-Research-Group/procurator-core |
| Questions and ideas | https://github.com/Primaris-Research-Group/procurator-core/discussions |
| Security problems | Report them privately on the repository's Security tab, never in Discussions |

The public pages describe the latest public release, which can differ from what runs on your server. For this server, ask the assistant which version it runs, or send `/manual releases`.
