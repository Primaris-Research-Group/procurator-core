---
id: sites
title: Site rules: the never-list, read-only sites, final buttons
audience: both
status: tested
keywords: [site policy, never list, never-list, banned site, bank, brokerage, paypal, amazon, ebay, walmart, target, airline, read only, owner final, google search, social sites, sitepolicy]
commands: [/sitepolicy, /siteauto, /weblane, /healthsite]
tools: [web_site_policy]
since: 0.18.0
---
## The four modes
| Mode | Meaning |
|---|---|
| never | No browser at all. Banks, brokerages, payment apps, personal social sites, Google search pages, and sites that forbid agents. |
| read_only | Reading only: open pages and follow links; no typing, choices, buttons or sign-in. Amazon, eBay, Yelp, airlines, ChatGPT and Claude. |
| owner_final | The assistant fills the cart or form; **you** press the final order button (with `/webtakeover` or at the machine). Walmart, Target. |
| browser | Normal rules: task approval, final-step cards, spend limit. |

The reason for each default is shown by `/sitepolicy DOMAIN` (most are a site's own terms or a risk to your account).

## Commands
- `/sitepolicy` lists your changes; `/sitepolicy amazon.com` shows one site; `/sitepolicy DOMAIN browser|read_only|owner_final|never|default` changes it.
- The fixed financial list (banks, brokerages, payment apps) **cannot** be changed.
- Google Flights, Hotels and Maps pages open normally; for searches use `/gsearch` (Google answers with sources).
- `/healthsite DOMAIN` marks a site as a health portal (your machines only, read-only, nothing kept).

## Status
Tested (0.55.1): the never-list is checked on every page the browser lands on, after redirects, in the open browser and inside approved tasks; "Continue with Google / Apple / Facebook / Microsoft" is refused on every path.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "on the never-list" | The site or a redirect is banned | Do it yourself; or `/sitepolicy` if it is not a fixed site |
| "read only" when you asked to buy | The site blocks agents | It sends you the link; buy it yourself |
| It stops at the order button | owner_final site | Press it yourself with `/webtakeover` or at the machine |
