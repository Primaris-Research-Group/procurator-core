---
id: health
title: Health: portals, lab results, appointments, pharmacy, coach
audience: both
status: partly proven
keywords: [health, patient portal, mychart, lab results, labs, appointment, doctor, pharmacy, refill, prescription, grant, coach, nutrition, calories, iphone health, apple health, healthgrant, healthadult]
commands: [/drivehealth, /healthadult, /healthstatus, /healthconnect, /healthauth, /healthgrant, /healthrevoke, /healthread, /healthrecords, /healthchat, /healthpolicy, /healthsite, /healthconfirm, /healthpair, /healthdevices, /healthgoal, /coach]
tools: [health_status, health_grant_propose, health_portal_read, health_labs_list, health_labs_review, health_portal_book, health_pharmacy_refill, health_effect_begin, health_effect_settle, health_receipt]
since: 0.21.0
---
## How it is kept safe
- Off until you turn it on: `/healthadult yes`.
- Portals open only on **your** machines, read-only unless a grant says otherwise. Health content is never kept in memory or shown in shared places.
- Your own Google Drive may hold health details (Dec 21): a record or document the assistant files for you there (its own folder, or a private folder of yours) keeps them. Never a shared folder, a post or another person without a grant. `/drivehealth off` refuses them again.
- Anything that changes something (book, cancel, refill) needs a **health grant** you approved with exact actions and limits (`/healthgrant`). A page, a caller or the assistant can never create or widen one. `/healthrevoke GRANT` ends it.
- "Request received" or "waitlisted" is not a confirmation; the assistant reads the provider's state before saying it is done. `/healthconfirm` records something you confirmed yourself.

## Commands
`/healthstatus`; `/healthconnect PROVIDER "Institution"`; `/healthauth CONNECTION`; `/healthread …` (what stored health data it may read and for how long); `/healthrecords` (counts; `delete` removes them); `/healthchat on|off` (lab results in this chat or by private link); `/healthpolicy`; `/healthsite DOMAIN`; `/healthpair` and `/healthdevices` (iPhone app); `/coach on|off|status` (optional wellness coach); `/healthgoal`.

## Status
- Partly proven: reading a patient portal on a home machine (lab results, live Nov 16).
- Tested: grants, effects, lab trends, nutrition, coach.
- Not proven: bookings, refills and portal hops between sites; the iPhone app is not released.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "health module is off" | Not turned on | `/healthadult yes` |
| "no grant covers this" | The action needs your grant | Review the proposed grant; approve with `/healthgrant` |
| Portal asks to sign in | Portal session ended | Sign in at the machine (`/homesignin`) or use the vault |
| "uncertain" after a booking | The portal did not confirm | It re-reads; check the portal; `/healthconfirm` if you see it |

## Limits
No clinical urgency judgments; clinical questions go to you or your care team. Never stores portal content in memory.
