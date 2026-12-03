---
title: Several computers
product: core
release: 0.56.1
status: proven
audience: owner
---
# Several computers

One assistant can use several of your computers: a Mac and a Windows PC, for example. Each runs its own browser worker, registered with your server. Your computers come first; the cloud browser is the fallback, for pages that are not sensitive, and never for health portals.

## Which computer opens a site
The server decides in this order, and says which computer and why when it matters:

1. **Hard rules:** health portals open only on your own computers.
2. **What you said** for this request ("on my PC"), or `/routeonce SITE mac|pc|cloud` for the next browser only.
3. **Your standing choice** for the site: `/weblane SITE home|mac|pc|cloud|either|default`. `/weblane` alone shows every choice.
4. **What worked before** on that site (older runs count less).
5. **Where the site's saved login** is signed in.
6. **Your order:** `/homeorder mac pc` or `/homeorder pc mac`.
7. **The cloud browser**, last.

## Everyday controls
| Command | What it does |
|---|---|
| `/homepause pc` | Sets a computer aside (`/homepause pc off` brings it back) |
| `/homeprofile shared` or `separate` | One Chrome profile for every task (default), or one per site |
| `/jobs` | Who holds each computer's browser right now |
| `/webshot` | A picture of the page a task is on |

## When a computer is off
A computer that is asleep, shut or offline simply drops out: tasks go to the next one in the order, then to the cloud browser where that is allowed. Nothing is lost. The Machines tab and `/weblane` show which are online.

## The page watch
A website's own scripts can run away and freeze a page. Every worker watches its own browser pages and stops one that uses 150% of a processor for a minute, holds 2 GB of memory, or answers nothing for a minute while working flat out; it then reloads the page in the same tab and tells you once. It never touches your own Chrome or anything else on the computer. Settings live in `~/Procurator/browser/config.json` (`"watch"`).

## Versions
Each computer reports its worker and driver version. When the server is newer, Machines says **update needed** and the item appears under *Needs your attention*: run that computer's installer again.

## Not in this release
- Several workers for different people under one Windows account. A shared PC is set up with one Windows account per person: see [A shared Windows PC](shared-windows-pc.md).
- A lock that keeps two people's assistants off the same website at the same moment.
