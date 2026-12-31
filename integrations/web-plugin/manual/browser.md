---
id: browser
title: Browsing websites: reading, tabs, screenshots
audience: both
status: partly proven
keywords: [browser, website, web page, read page, scroll, screenshot, tab, tabs, open browser, relaxed, pdf, extract, overlay, cookie banner, pop-up, webshot, webrelaxed, see the page, hover, double click, right click, drag, slider, gesture]
commands: [/webshot, /webrelaxed, /webview, /weblook, /webextract, /webguard, /webtrace, /emailsite]
tools: [web_route, web_browser_open, web_browser_snapshot, web_browser_extract, web_browser_tab, web_owner_screenshot, web_read, web_look, web_see, web_browser_close]
since: 0.1.0
---
## What it does
PROCURATOR opens a real Chrome browser on your Mac or PC (or a cloud browser when neither can take it) and reads the page as text plus its buttons, links and fields. Reading, scrolling, searching a page and closing pop-ups never need your approval.

## How to use it
- Ask in plain words: "Open the county tax site and find the due date", "Read my latest bill on Verizon", "What does this page say about refunds?".
- **Links in email:** ask it to open a page from an email; it never needs you to type the address.
- **Whole pages:** it scrolls and reads everything itself (lists that load as you scroll, PDFs shown in the tab, closed sections). A file the site downloads is read (PDF, text) and **goes into your library** (0.59.15, up to 25 MB); ask for it in the chat.
- **Save a file:** "save the PDF that is open", or "get the packet from my PC's Downloads and send it here".
- **Chrome's own boxes (0.59.15):** a site that wants your location, camera or microphone: **Never**, **This time**, **Always** as buttons in the chat (`/webask`). Notifications are refused.
- **Cookie banners (0.59.14):** accepted and closed by themselves on every page the assistant opens, before it reads the page (`/sitepolicy cookies never` turns it off). A box that also agrees to terms is only closed with its X; other boxes are left. These need browser program 1.9.8 on your Mac and PC.
- **Long pages:** a small, cheap model can answer one question about a long page; daily budget `/webextract AMOUNT` (0 turns it off).
- **Tabs:** up to 4 per browser. "Open Walmart in a new tab and keep Outlook", "switch back", "close the other tab".
- **Pictures on a page (since 0.56.1):** the assistant can read a photo, a medical image, a chart or a diagram with a page-vision check in figure mode. Since 0.57.0 the picture is read at its own full size wherever it is on the page (cloud browser; on the Mac and PC once their worker carries driver 0.46.3), so nothing is clicked to enlarge it; in open-browser mode a click that only enlarges or closes a picture needs no card. If it could not see a picture a choice depends on, the card says so ("NOT SEEN").
- **The assistant sees the page (0.60.0, driver 0.53.0).** It can look at a picture of what is on screen and act where it sees something: "fill the box next to her e-mail with 555-0100", "press the little gear at the top right". Say it the way you would to a person sitting at that computer. It looks again after each such step. Used when the page's own list of buttons and boxes does not have the thing, or when you direct it by what you see.
- **A place the page draws itself** (some forms and editors are one drawing): what is there can only be seen, so a press there is **one card with the marked picture**, unless you asked for that press and `/cards word` is on. Typing ordinary text needs no card.
- **Every gesture of a hand (0.60.0):** rest the pointer to open a menu, double-click, right-click (only where the page has its own menu), press and hold, drag and drop, sliders, typing key by key. Hold and drag are a card in the chat.
- **Screenshots:** `/webshot` (every open browser), `/webshot mac|pc|cloud`, add `full` for the whole page. Password and code boxes are greyed out in every picture.
- **Open browser** (`/webrelaxed on|off`): when on, the browser may go anywhere on the web, redirects and sign-in hosts included, and ordinary sign-in confirmations (Next, Send notification) need no card. New installs start with it off; it never relaxes the never-list, purchases, final submits, passwords or bot checks.
- `/webview SITE mobile|desktop|auto` sets a site's page layout. The narrow layout lasts only while one operation runs, so a site on it has its page resized twice for every read and every step; since 0.57.9 no site is put on it automatically, and one that an earlier trial put there is read at full width (`/webview` lists it as not used). Set it yourself only for a page that cannot be worked at full width. `/weblook N` sets how many page-vision checks a task may use (30 unless you change it; at most 6 on one unchanged page). `/webguard on|off` is the injection screen. `/webtrace TASK_ID` shows step traces (`/webtrace off` stops recording). `/emailsite SENDER SITE` tells it that links in mail from SENDER open on SITE.

## Status
- Proven: reading on the Mac, the PC and the cloud browser; PDF bills; your machines first.
- Partly proven: in the Nov 29 live pilot of 40 real tasks, 16 of 31 reading tasks passed. The causes were fixed in 0.53 to 0.55 and pass all lab batches, but the live rerun is pending.
- Tested, not yet used live: seeing the page and acting at a place on the picture, and the new gestures (0.60.0).
- Tested: the open browser and 4 tabs (0.54.3 and later); the never-list on every page and redirect (0.55.1).

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "The page check did not complete" | The page was slow or heavy | It retries once as a lighter read (0.55.0); ask again in a moment |
| "This is a lighter read" | Frames and hour grids were left out | Fine for reading; ask again if you need the frame |
| A dialog's text instead of the page | A pop-up is open; the read covers it on purpose | Say "close the dialog" |
| "tab limit" | 4 tabs are open | Close one ("close the other tabs") |
| "on the never-list" | The site is banned for the assistant | See `/manual sites` |
| "Driver … older" | The worker on that machine is outdated | Reinstall the worker (`/manual machines`) |

## Limits
No CAPTCHAs or bot checks, by any gesture (you clear them with `/webtakeover`); no picture for the assistant on a health portal; never a password, code or card number at a place on a picture; no banks, brokerages or payment apps; no file:, javascript: or chrome: addresses; at most 4 tabs per browser.
