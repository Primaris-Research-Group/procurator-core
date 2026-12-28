---
id: models
title: AI models, effort, speed and cost
audience: both
status: proven
keywords: [assign, assign an agent, over budget, reply budget, model, ai model, switch model, sonnet, opus, fable, gpt, sol, terra, astra, haiku, effort, think, cost, price, usage, tokens, meter, budget, cheaper, faster, slow, meter, effort]
commands: [/assign, /budget, /ai, /ai_sonnet, /ai_opus, /ai_fable, /ai_sol, /ai_astra, /ai_terra, /ai_haiku, /effort, /meter, /webspeed, /weblook, /webextract, /gsearch, /webstats]
tools: [assistant_capabilities]
since: 0.13.0
---
## Models
- `/ai` shows the chat model and the list with prices; `/ai NAME` switches (shortcuts `/ai_sonnet`, `/ai_opus`, `/ai_fable`, `/ai_sol`, `/ai_astra`, `/ai_terra`, `/ai_haiku`). `/ai new` lists newer models your accounts offer.
- **Haiku 5.5** (0.57.5) costs a tenth of Terra and is fastest; it is strongest at quick one-step requests. `/ai haiku` switches the chat to it; `python3 bin/chat-default-config-update.py PATH` on the server makes it the default at medium effort, with Terra as its fallback. Long multi-step jobs (sign-ins, forms, research) do better on Sonnet or Terra. A model call whose conversation is over 100K tokens costs 5x on Haiku; the chat compacts at 80K and stops reading at 95K, so it normally stays under that.
- **The newest models (0.59.17, checked Dec 27):** Claude Sonnet 5.6, Opus 5.6, Haiku 5.5 and Fable 5.2; GPT-6.2 Sol, GPT-6.1 Terra and GPT-6.3 Astra. Sonnet and Opus think at medium effort unless you set another. If a 5.6 model refuses a request, the 5.5 one answers instead. An update moves the older choices once; an older model you pick later stays.
- `/ai packets MODEL` and `/ai composer MODEL` set the model for missions and the Composer.
- **Effort** (how hard a model thinks): `/effort low|medium|high|xhigh|max [MODEL]`; `/effort jobs LEVEL` for background tasks only; `/effort default`. A `/think` in the chat wins for the chat. Background tasks think at medium at most; heavy work and "research this…" run at high, and an effort you name for a task (`/job T-7 effort high`) wins.

## Cost controls
- `/meter` shows usage (chat, missions, calls); `/meter 30` for 30 days; `/meter turns` for recent replies.
- **Budget of one reply (0.59.11): $0.50.** Then its tools stop, it writes up what it has, and its progress is saved. You choose: "continue" (a new $0.50), or "assign an agent": a background agent finishes it from everything already read, for up to your limit per task (`/heavy limit`, $2.00). Name one if you like: "assign the legal agent", `/assign research sonnet`. A reply still running at $0.75 is stopped, and saved too. 40 model calls also count as over budget, against loops. `/budget usd 0.5`, `/budget turn 40 60`, `/budget off`.
- `/meter cache` (since 0.58.1; `/meter cache 30` for 30 days): for each model, what one model call carries and how much of it was read from the prompt cache, written to it, or not cached, then the same for each kind of work (your chat, background tasks, browser tasks). "Not cached" input is billed at the full input price; a model or a kind of work where that share stays high is where to look.
- **Prompt cache (since 0.58.1):** Claude models keep their prompt cache for 5 minutes. Background tasks, helpers, verifiers and the browser step worker make their model calls seconds apart, so they never needed the 1-hour cache they were paying for (its writes cost twice the input price; the 5-minute cache costs a quarter more). A chat that itself runs on a Claude model keeps the 1-hour cache it had.
- `/webspeed on|off` runs routine browser steps on a cheaper model (`/webspeed haiku|terra|sonnet` picks it).
- `/weblook N` caps page-vision checks per task (30 by default, at most 6 on one unchanged page); `/webextract AMOUNT` caps the daily budget for long-page answers.
- `/gsearch cap N` and `/gsearch budget AMOUNT` cap Google Search.
- `/webstats week` shows completion, approvals and cost per site.
- The dashboard's **Usage** tab: cost per day, per source (your chat, background tasks, browser tasks, packets, calls, tests) and per model. A `*` marks an estimate from list prices: the gateway reports no cost for the GPT models or for Claude 5.6, so their cost is estimated (cached input 5%, cache writes 125% of the input price). The provider consoles are the bill.

## Status
Proven: model switching, effort, `/meter`. Browser tasks cost about 12 cents each in the live pilot ($4.72 for 40 tasks).

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| Replies are slow | High effort or a large model | `/effort medium` or a faster model |
| Costs higher than expected | Long tasks or many page checks | `/meter turns`; lower `/effort jobs`; `/webspeed on` |
| "the gateway refused the routine-step model" | The gateway's allowed-model list lacks the cheap model, so browser tasks run on your chat's model | A deploy adds it (0.57.8); until then `/webspeed terra` or `/webspeed sonnet` |
| "model not available" | The account does not offer it | `/ai` and pick one from the list |
| Dashboard cost lower than the provider console | Page checks and screens (Haiku), voice calls and the vault's sign-in agent run outside the meter | Compare with the console; they are usually a few dollars a month |
