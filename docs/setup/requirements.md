---
title: Requirements
product: core
release: 0.56.1
status: reference
audience: owner
---
# Requirements

## A server
- **Ubuntu 24.04**, with a public address. Any provider works; the reference box is a DigitalOcean droplet.
- **Size:** 4 GB of memory works; **8 GB is recommended** (the reference box has 2 vCPUs and 8 GB, and runs several agents at once).
- **Disk:** 50 GB or more. Browser traces and page archives are kept for a while; the dashboard shows how much.
- **A domain is optional.** Without one, the installer gives the server a free HTTPS name (`<your-ip>.sslip.io`).
- **Ports 80 and 443** must be reachable from the internet: the installer puts HTTPS in front of the dashboard and the certificate is issued on the first visit.

What the installer itself refuses or adjusts:

| Check | Refused below | What it does |
|---|---|---|
| Operating system | anything but Ubuntu 22.04 or 24.04 | stops before changing anything |
| Memory | 2 GB | under 3.5 GB it adds 2 GB of swap and the gateway runs with low-memory limits |
| Free disk | 15 GB | stops before changing anything |

It installs Docker Engine with the Compose plugin, git, Python 3 and Caddy (for HTTPS) itself.

## Accounts and keys
| What | Needed | Notes |
|---|---|---|
| An AI model key | Yes | Anthropic (Claude) by default; others can be added. Use a key in its own workspace or project with a monthly spend limit, where your provider offers one |
| A phone with the chat app | Yes | Telegram today. You create your own bot; only your account can talk to it |
| A Mac or a Windows PC | Recommended | Your own computers do the browsing, with your own sign-ins. Without one, only the cloud browser is available, and never for health portals |
| Google account | Optional | Gmail and Calendar, through your own Google OAuth client |
| iCloud | Optional | Mail, calendar and contacts with an app-specific password |
| Twilio | Optional | Phone calls |
| Browserbase | Optional | The cloud browser, for non-sensitive pages when your computers are off |

## What it costs
- **The server**, at your provider's price.
- **Model use**, billed by your provider on your own key. The dashboard's **Usage** page shows tokens and cost per day and per source, and **Today** shows the day against a budget you set.
- **Browser tasks** cost about **12 cents each** in model use in the live pilot of 40 real tasks ($4.72 in all, Nov 29, 2026), against a target of 10 to 25 cents. The dashboard's token counts matched the providers' own consoles within 3% (Nov 26 to Dec 2).
- Optional services (Twilio, Browserbase) at their prices.

PROCURATOR itself is free and open source (Apache-2.0). There is no PROCURATOR cloud and no account with us.

## Not in this release
- A Mac app that rents and sets up the server for you.
- Signed release archives and a `procurator upgrade` command. Upgrades are done by running the installer again.
