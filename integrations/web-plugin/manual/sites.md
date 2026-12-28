---
id: sites
title: Site rules: every website is open; banks when you open them
audience: both
status: tested
keywords: [site policy, site rules, website rules, blocked site, banned site, bank, brokerage, paypal, linkedin, indeed, facebook, instagram, amazon, icloud, apple notes, reminders, icloud drive, photos, find my, read only, owner final, google search, social sites, sitepolicy]
commands: [/sitepolicy, /siteauto, /weblane, /healthsite, /homesignin, /homeready]
tools: [web_site_policy]
since: 0.18.0
---
## What is open
**Every website** (0.59.14): LinkedIn, Indeed, Facebook, Instagram, TikTok, Amazon, eBay, Yelp, airlines, Google search and the rest, signed in too, under the normal rules: your cards for what sends, orders, pays or agrees. The list that closed them or made them read-only is gone.

**Banks, brokerages and payment apps** are closed until you open them. Money moved there does not come back.
- One: `/sitepolicy chase.com browser` · all: `/sitepolicy banks browser` · closed again: `/sitepolicy banks default`.
- On a Mac or PC this needs its browser program 1.9.7 or newer. The vault does not keep bank passwords.

**What a website does itself still counts.** Some (LinkedIn, Indeed, Facebook and Instagram among them) do not allow automation in their terms and may limit an account: your decision, for your accounts. A human check, a block or a warning about your account stops the assistant, and it tells you.

## iCloud (0.59.18)
Your Notes, Reminders, iCloud Drive, Photos, Calendar and Contacts open as icloud.com in the browser on your Mac or PC, never in the cloud browser.
1. `/homesignin icloud.com pc` (or `mac`): a Chrome window opens on that computer. Sign in there yourself, tick **Keep me signed in**, and trust the browser.
2. `/homeready icloud pc`.
3. Ask: "Read my note about the lease", "Put the rental agreement from my iCloud Drive in the library".

- **Reading and downloads** run at once. A downloaded file is in your library.
- **A change is always a card**, whatever your browser mode or a task allows: typing in a note, ticking a reminder, New, Delete, Move, Share. iCloud saves as you type and has no Save button.
- **Find My** is only looked at: no sound, no lost mode, no erase. Apple Account pages are read only.
- iCloud **mail** stays with the mail tools (`/manual email`).
- With Advanced Data Protection on, Apple closes icloud.com until you allow access on your iPhone. Apple may ask you to sign in again now and then.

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
Tested: your rules are checked before a browser opens, before every step, and on every page it lands on, after redirects too. The open list (0.59.14) is tested, not yet used live. iCloud (0.59.18): tested on made-up pages in a real Chrome and on Apple's signed-out pages; not yet with a signed-in account.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "Not opened — chase.com" or "never-list" | A bank you have not opened, or your own rule | `/sitepolicy SITE browser` |
| "read-only for the assistant" | Your own rule | `/sitepolicy SITE default` |
| "refused on this PC" for a bank you opened | That computer's browser program is older than 1.9.7 | Run the new installer there |
| "iCloud opens only in the owner's own Chrome" | No computer of yours is online, or the cloud browser was asked for | Turn the Mac or PC on |
