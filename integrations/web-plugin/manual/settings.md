---
id: settings
title: Settings and privacy switches in one place
audience: both
status: tested
keywords: [language, idioma, spanish, español, english, settings, privacy, switch, turn off, turn on, permissions, dashboard, panel, morning brief, coach, quick, live view, connections, defaults]
commands: [/permissions, /panel, /quick, /brief, /coach, /routing, /memory, /library, /webrelaxed, /pagelines, /webguard, /webtrace, /homeprofile, /homeorder, /homepause, /mailautocc, /healthchat, /healthpolicy, /livereveal, /connections, /connectors, /prefs, /language, /idioma, /remind, /stopall, /keyexpiry]
tools: [owner_preferences]
since: 0.20.0
---
| Switch | What it controls | Default |
|---|---|---|
| `/permissions` | Shows what it may read, do alone, do with approval, never do | (shows only) |
| `/language es\|en` (also `/idioma`) | The language PROCURATOR writes to you in: replies, approval cards and notices. Also: the server installer (`--lang es`), the setup page, dashboard Settings, and `sudo procurator language es` on the server | English |
| `/routing takeover on\|off` | A new, separate request sent while the assistant is still working on one (after 45 seconds or 3 steps): a background task takes over the first and the assistant answers the new one. A correction or an addition stays with the reply in progress. Never while a step that sends, signs in or calls is under way | off |
| `/routing ask\|auto\|off` | Who does the work. `ask`: the assistant, in the chat. A background task starts when you ask for one, or by itself for heavy work (legal work, research, an analysis of 25 or more documents), on Sonnet or Sol at most. `auto`: big requests start background tasks by themselves. `off`: PROCURATOR neither starts one nor stops the assistant from starting one | ask |
| `/budget usd 0.5` | What one reply may spend before it stops and you choose: "continue", or "assign an agent" (`/assign`) | $0.50 |
| `/budget read on\|off` | A long read goes on in parts by itself, up to 8 parts or about $2 for one request; off: no limit, and a reply that reads too much is lost | on |
| `/memory on\|off` | Memory saving | on |
| `/library auto on\|off` | Saving files you send | on |
| `/webrelaxed on\|off` | Open browser (any address, light sign-in steps) | off on new installs |
| `/pagelines compact\|classic` | How a page's buttons are listed for the assistant. Compact costs less; classic is the way before 0.59.24, if it picks wrong buttons | compact |
| `/webguard on\|off` | Injection screen on pages | (send the command alone to see) |
| `/keyexpiry PROVIDER YYYY-MM-DD` | When a model key expires (anthropic, openai, gemini, browserbase); `none` forgets it | no date kept |
| `/webtrace off` | Step traces | (see `/webtrace`) |
| `/homeprofile shared\|separate` | One Chrome profile for all tasks, or one per site | shared |
| `/homeorder mac pc` | Which machine is tried first | Mac, then PC |
| `/mailautocc bcc\|cc\|off` | A copy of sent mail to you | (send `/mailautocc` to see) |
| `/brief 6:30\|off\|now` | Morning brief | (send `/brief` to see) |
| `/remind 7pm TEXT\|list\|cancel N` | A reminder you set yourself: the assistant messages you here at that time (`tomorrow 9am`, `in 30m` work too) | |
| `/coach on\|off` | Wellness coach | off |
| `/healthchat on\|off` | Lab results in this chat or by private link | (send `/healthchat` to see) |
| `/quick` | Short housekeeping answers without the AI | |
| `/panel` | Sign-in link to your dashboard (`/panel logout` signs out every device) | |
| `/livereveal CODE` | Lets the dashboard Live view show masked parts of one task | masked |
| `/connections`, `/connectors` | Connected accounts and services | |
| `/stopall` | Stops every running task and waiting sign-in | |

The dashboard shows overview, tasks, usage, machines, activity and traces. **Needs your attention** at the top of the Overview lists everything waiting for you: approvals in Telegram, background tasks with a question, machines to update. The dashboard can never approve anything except vault sign-ins (and builds on PROCURATOR-X) with your passkey.

## Keys and your details (0.57.5)
- **Settings › API keys** (passkey): OpenAI, Gemini, Browserbase, Google Places, Finnhub, YouTube, Duffel, Travelpayouts, SimpleFIN, CourtListener. A key is checked with its provider where that is free, saved on the server and never shown again. A model key counts after **Restart the assistant** (refused during a call).
- **Settings › Your details for forms** (passkey): phone, address, date of birth, insurance IDs. The assistant sees only their names (`/webfacts`); values are filled in on the server.
- Never paste a key, password or code in chat; the assistant will not ask for one.

## Model keys (since 0.56.1)
- **Refused key.** If Anthropic or OpenAI refuses this server's key (it expired or was revoked), you get "KEY REFUSED" in Telegram once when it starts and once a day while it lasts, with the command that replaces the key, and "KEY WORKS AGAIN" afterwards. It is also in **Needs your attention** and on **Setup** in the dashboard.
- **Expiry date.** Tell the assistant when a key expires: `/keyexpiry anthropic 2027-06-01`. It warns you 14 days and 3 days before, and on the day. `/keyexpiry` alone lists the dates. Only the date is stored, never a key.
- **While a key is refused** the injection screen uses the other provider for ordinary pages and keywords only on health portals; `/webguard` says which. A verdict made without any model is checked again after ten minutes.

## Status
Tested: every switch has tests. Proven in daily use: `/panel`, `/routing`, `/memory`, `/quick`.
