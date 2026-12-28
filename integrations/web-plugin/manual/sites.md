---
id: sites
title: Site rules: every website is open; banks when you open them
audience: both
status: tested
keywords: [site policy, site rules, website rules, blocked site, banned site, bank, brokerage, paypal, linkedin, indeed, facebook, instagram, amazon, read only, owner final, google search, social sites, sitepolicy]
commands: [/sitepolicy, /siteauto, /weblane, /healthsite]
tools: [web_site_policy]
since: 0.18.0
---
## What is open
**Every website** (0.59.14): LinkedIn, Indeed, Facebook, Instagram, TikTok, Amazon, eBay, Yelp, airlines, Google search and the rest, signed in too, under the normal rules: your cards for what sends, orders, pays or agrees. The list that closed them or made them read-only is gone.

**Banks, brokerages and payment apps** are closed until you open them. Money moved there does not come back.
- One: `/sitepolicy chase.com browser` · all: `/sitepolicy banks browser` · closed again: `/sitepolicy banks default`.
- On a Mac or PC this needs its browser program 1.9.7 or newer. The vault does not keep bank passwords.

**What a website does itself still counts.** Some (LinkedIn, Indeed, Facebook and Instagram among them) do not allow automation in their terms and may limit an account: your decision, for your accounts. A human check, a block or a warning about your account stops the assistant, and it tells you.

## Your own rules
`/sitepolicy` lists them; `/sitepolicy SITE` shows one; `/sitepolicy SITE MODE` sets one; `/sitepolicy SITE default` takes it out.

| Mode | Meaning |
|---|---|
| browser | Normal rules: task approval, final-step cards |
| read_only | Open pages and follow links; no typing, choices, buttons or sign-in |
| owner_final | The assistant fills the cart or form; **you** press the final order button |
| never | No browser at all |

- Cookie banners are accepted and closed on every page. `/sitepolicy cookies never` leaves them alone; `/sitepolicy cookies default` turns it on again.
- Rules you set before 0.59.14 stay. The built-in list of closed and read-only sites is gone.
- For searches `/gsearch` is faster than Google's own page.
- `/healthsite DOMAIN` marks a site as a health portal (your machines only, read-only, nothing kept).

## Status
Tested: your rules are checked before a browser opens, before every step, and on every page it lands on, after redirects too. The open list (0.59.14) is tested, not yet used live.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "Not opened — chase.com" or "never-list" | A bank you have not opened, or your own rule | `/sitepolicy SITE browser` |
| "read-only for the assistant" | Your own rule | `/sitepolicy SITE default` |
| "refused on this PC" for a bank you opened | That computer's browser program is older than 1.9.7 | Run the new installer there |
