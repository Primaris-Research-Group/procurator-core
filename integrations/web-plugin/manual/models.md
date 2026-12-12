---
id: models
title: AI models, effort, speed and cost
audience: both
status: proven
keywords: [model, ai model, switch model, sonnet, opus, fable, gpt, sol, terra, astra, haiku, effort, think, cost, price, usage, tokens, meter, budget, cheaper, faster, slow, meter, effort]
commands: [/ai, /ai_sonnet, /ai_opus, /ai_fable, /ai_sol, /ai_astra, /ai_terra, /ai_haiku, /effort, /meter, /webspeed, /weblook, /webextract, /gsearch, /webstats]
tools: [assistant_capabilities]
since: 0.13.0
---
## Models
- `/ai` shows the chat model and the list with prices; `/ai NAME` switches (shortcuts `/ai_sonnet`, `/ai_opus`, `/ai_fable`, `/ai_sol`, `/ai_astra`, `/ai_terra`, `/ai_haiku`). `/ai new` lists newer models your accounts offer.
- **Haiku 5.5** (0.57.5) costs a tenth of Terra and is fastest; it is strongest at quick one-step requests. Long multi-step jobs (sign-ins, forms, research) do better on Sonnet or Terra. A model call whose conversation is over 100K tokens costs 5x on Haiku; the chat compacts at 80K, so it normally stays under that.
- `/ai packets MODEL` and `/ai composer MODEL` set the model for missions and the Composer.
- **Effort** (how hard a model thinks): `/effort low|medium|high|xhigh|max [MODEL]`; `/effort jobs LEVEL` for background tasks only; `/effort default`. A `/think` in the chat wins for the chat.

## Cost controls
- `/meter` shows usage (chat, missions, calls); `/meter 30` for 30 days; `/meter turns` for recent replies.
- `/webspeed on|off` runs routine browser steps on a cheaper model (`/webspeed haiku|terra|sonnet` picks it).
- `/weblook N` caps page-vision checks per task (30 by default, at most 6 on one unchanged page); `/webextract AMOUNT` caps the daily budget for long-page answers.
- `/gsearch cap N` and `/gsearch budget AMOUNT` cap Google Search.
- `/webstats week` shows completion, approvals and cost per site.
- The dashboard's **Usage** tab: cost per day, per source (your chat, background tasks, browser tasks, packets, calls, tests) and per model. A `*` marks an estimate from list prices: the gateway reports no cost for GPT-6.1 Terra or GPT-6.2 Sol, so their cost is estimated (cached input 5%, cache writes 125% of the input price, as the OpenAI console bills them). The provider consoles are the bill.

## Status
Proven: model switching, effort, `/meter`. Browser tasks cost about 12 cents each in the live pilot ($4.72 for 40 tasks).

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| Replies are slow | High effort or a large model | `/effort medium` or a faster model |
| Costs higher than expected | Long tasks or many page checks | `/meter turns`; lower `/effort jobs`; `/webspeed on` |
| "model not available" | The account does not offer it | `/ai` and pick one from the list |
| Dashboard cost lower than the provider console | Page checks and screens (Haiku), voice calls and the vault's sign-in agent run outside the meter | Compare with the console; they are usually a few dollars a month |
