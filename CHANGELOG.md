# Changelog

All notable changes to PROCURATOR. The project was built as one owner's assistant from October 2026 and opened as a public tree at 0.30.0; earlier entries are condensed from the internal release notes.

## 0.60.1 — 2027-01-01 — a tick goes on the box, and says whether it took (web 0.60.1, mail 0.9.17, voice 0.10.0, worker 1.9.9, driver 0.53.1)

**Update the server, then run the installer once on each computer** (driver 0.53.1).

- **A tick box with a link in its words is ticked.** "I have read and agree to the *Consent for …*": where a page hides the real box, its words were pressed in the middle, and the middle could be the link. The document opened and the box stayed empty. Now the box is pressed, or the square the page draws for it, or its plain words, never a link or a button inside them; where there is nothing else to press, the keyboard does it. The same for round choices.
- **The box is read after the press.** One that stayed as it was is reported as such, in the chat too, and nothing after it in the same step is pressed. Before, the answer was "Done".
- **A tick is not a submission.** It keeps its review card where it agrees to something, but it needs no PRESS AGAIN card and is never locked after two presses.
- **"I ended that reply without an answer. Please send it again." no longer follows a card.** The plugin's memory of a reply was kept per registration, and a sent message could be reported to another one. There is one memory now, and the server that sent the card has the last word.

**Not proven:** on a real e-signature page. Tried in real Chrome on made-up pages built ten ways.

## 0.60.0 — 2026-12-31 — the assistant sees the page and uses its hands, and a vault sign-in is approved on a picture (web 0.60.0, mail 0.9.17, voice 0.10.0, worker 1.9.9, driver 0.53.0)

**Update the server, then run the installer once on each computer** (browser program 1.9.9, driver 0.53.0). A server on 0.60.0 with an older computer keeps working the old way there and says so.

- **A vault sign-in on a picture, whatever the page is built of.** Until now the vault looked for the form with rules, and each new kind of page needed a new rule. Now the computer sends a picture of the sign-in page, a model marks the user ID, the password and the button on it, and the owner sees those places numbered on his phone. He moves any with two taps and approves with Face ID, which covers the address, the picture and the places. The computer checks that the page still looks the same, then clicks and types there. Tried in Chrome on one form built six ways: ordinary boxes, a closed component, a frame of another website, a drawing with no box at all, a drawing with one hidden box, and boxes a site keeps "read only" or covers with words. `/vaultroute classic` brings the old way back for this release.
- **The way to the form, the same for every website.** When the saved page shows no form, the model takes the way a person would: close a notice, press Log in, choose which product or account the login is for (a list, a tile, a tab), Continue; or the website's front page first when the saved address is old. At most ten steps, nothing typed. When only the owner knows the choice, the assistant asks him once and keeps his answer with the login. A page that reads like a human check is looked at before it is called one.
- **Pictures are right on dense screens** (every Mac laptop), on a page made larger and beside scroll bars. The first real sign-in pages, tried on a Mac before the release, showed the page in the top left quarter of each picture and every click beside its box.
- **The same place though it looks different.** A button that is pale until the boxes are filled, a form pushed down by a line of help, a box already filled on the screen before, and a page a notice slid over no longer count as "the page changed". A sign-in that opens in a new tab is followed there; a page that keeps Chrome busy or never finishes loading no longer holds the sign-in; a form cut off at the edge of the window is scrolled to. Found on real sign-in pages.
- **The next screen of a sign-in comes by itself on the page that is already open:** one tap for the password screen, a field for a code, a field for another box the form needs. Face ID again when the address is new.
- **The assistant sees the page (`web_see`).** It gets the picture of what is on screen and can fill or press a place it sees there, so the owner can direct it in words ("the box next to her e-mail"). What is at the place is asked of Chrome and every existing rule applies to it. A press on something the page draws itself is one card with the marked picture.
- **Hands:** rest the pointer (menus that open on hover), double-click, right-click, press and hold, drag and drop, sliders, Space, typing key by key. A file window a page opens by script no longer hangs on the screen.
- **Human checks stay the owner's,** by every gesture and at every place.
- **iCloud Notes on a PC:** `browser_worker.py webgl on` at that computer gives its Chrome WebGL in software. Off by default.
- **A switch set at a computer stays set.** The running browser program wrote back the settings it had started with, so `owner-chrome off` could come back on.
- **The Vault page draws itself again when an import has finished,** so the new logins are listed without a reload.

**Tried on real sign-in pages before the release:** 91 public websites on a Mac with a made-up login, nothing sent. On every one that showed its form the model marked the right boxes and the text arrived there; about half end after the user name, because no such account exists.

**Limits.** Banks were not tried (the vault does not sign in there). Picture sign-ins need an Anthropic key on the server. No picture for the assistant on a health portal. `typed: true` is the assistant's choice; a list that opens only while typing is not noticed by itself. The step list grew by about 500 tokens and the new tool adds about 310.

**Not proven:** any of it on the owner's own computers or on a real website.

## 0.59.23 — 2026-12-29 — pages that could not be read, a card instead of a dead end, `/cards word`, and a reason for every failed step (web 0.59.23, mail 0.9.17, voice 0.10.0, worker 1.9.8, driver 0.51.0)

**Update the server and restart the assistant.** Coming from 0.59.14: everything under 0.59.15 to 0.59.22 below comes with it, and each computer needs the installer once (browser program 1.9.8, from 0.59.15). Coming from 0.59.15 or later: nothing to do on the computers.

- **A page with a line separator in its text is read again.** On Dec 29 every read of a pizza site's home page on the PC "did not complete" while pictures of it worked. Its text holds one U+2028; the driver's JSON leaves that character as it is, and the server cut the answer into lines at it, so a good read counted as no answer. The same for U+2029 and U+0085, for steps, for a browser's start and for the vault. An answer now ends at a newline only (`answer_lines`). The browser program 1.9.8 passes the answer on whole, so the server alone cures it.
- **A read that does not complete says why.** The old sentence is followed by the reason from the read's own answer, in words, and written to the log. Fixed words only, never page text.
- **A press by position that submits, removes or commits is a card, no longer a refusal.** An icon without words has no ref, so it could be pressed by no route at all. An order, a payment, a password box and a human check are still not pressed by position.
- **`/cards word` (off until the owner sends it).** A browser step he asks for in his chat runs with no card when the assistant quotes his own message that asks for it and the server finds the quote in what the plugin recorded of his messages (15 minutes). On his word another provider's sign-in, a credit application and the button beside a password box are pressed too. Still a card: orders and payments, a change in iCloud (0.59.20's rule), a second press, a page with text addressed to the assistant, every step inside a task. Back: `/cards fewer`.
- **A page with more than 120 buttons, boxes and links no longer stops a press.** A button that removes, submits or saves was refused there ("the page lists more controls than can be checked"), with no card to approve. It is now one card, which says how much of the page was read, or runs on the owner's word where `/cards word` is on. An upload there is an ordinary card. A page with more filled fields than one message holds sends them as a file with the card. Inside a task and for a routine such a press always comes to the owner.
- **An icon without words is not pressed on a guess.** On a long page the assistant first finds out which row it belongs to (a page look), and the card says so. If a row above was removed after the card was sent, the card no longer holds: the next row's button stands in that place.
- **Page reads cost the assistant less (`/pagelines`).** In the list of a page's buttons, boxes and links, a row's text, a form's address and a list of choices are written once and pointed to after that (`=e12`); an address on the page's own website is written from its path. Measured in Chrome on five made-up pages: 10 to 33 percent fewer characters for the same 120 controls. `/pagelines classic` writes the lists as before.
- **No "I ended that reply without an answer" after a card that took a while to reach.** A reply counted as the same reply for four minutes from its first model call. When the work before a card took longer and the model then ended without words, the gateway's repeat asking was taken for a new reply, the card was forgotten, and the line told the owner to send his request again. The four minutes now count from the reply's last step.
- **The wide read (driver 0.52.0, needs the installer on each computer).** The server gets every control of a long page, up to 400 instead of 120, so a card is complete, the "long page" warning is not needed, and a control anywhere on the page is found by its ref with no search. The assistant is shown the old 120 and as many more as fit a tenth under what the old list cost. A browser program from before 0.52.0 works as it did.
- **Icons without words (driver 0.51.1, needs the installer on each computer).** A page read says which picture such a button carries (a bin, a pencil) and which row it is in, and a search for the row's words or for "delete" finds it; bare icons a page presses by script are listed too. An approved press lands on the reviewed row or on nothing. When the site asks "Delete this?" about a removal the owner approved, OK is answered (a box about an account, an order or a payment is still Cancel).
- **The owner is known by the account, not by the name Telegram shows.** An owner whose Telegram account carries a nickname was refused: "your message comes from a Telegram account that isn't confirmed as yours". The gateway's prompt says "Allowlisted != owner" and shows the nickname; the welcome interview had saved another name. Each turn of the owner's chat now says which account number is the owner's, that the server checked it, and that the shown name does not matter. Approvals are unchanged. Until a server has this: `/profileset preferred_name NAME (their own Telegram account shows the name NICKNAME)`.
- **Every tool step that fails carries a reason,** the assistant is told to pass it on, and `/errors` lists the last ones above the failed replies.

- **An update renews the relay the computers connect to** (`bin/install.sh`). It is a copy made when a computer joins, and updates left it as it was: a server on 0.59.14 would have refused the downloads and permission boxes of 0.59.15.
- **An update raises the old context limit of OpenAI models** (130,000 tokens to 200,000, see 0.59.21) on servers where `/ai` had written it (`bin/configure-gateway.py`). Any other number stays.

**Limits.** `/cards word` proves that the words are the owner's; whether they cover the step is the assistant's judgment. A message he forwards from someone else is not marked by the gateway and counts as his words. The browser program's own half of the first fix goes with its next version.

**Not proven:** a live read of that page through this version; a real gateway with `/cards word`; a card for an icon on a live site.

## 0.59.22 — 2026-12-28 — an approval is always answered, a late one brings a fresh card, and the log says what a request carries (web 0.59.22, mail 0.9.17, voice 0.10.0, worker 1.9.8, driver 0.51.0)

**Update the server and restart the assistant.**

Seen in use on Dec 28, on GPT-6.1 Terra:

- **An approval is always answered.** He approved a card, got "Done (action …)", and then nothing; he sent `/webshot` himself. The woken assistant had ended without words, and the gateway's line for that counted as "he has heard from the assistant", so neither the reminder nor the fallback came. Now such a line settles nothing: PROCURATOR itself says what the approval did and sends the page as it is (`followup.mjs`).
- **An approval after the card's 10 minutes brings a fresh card.** "A fresh Telegram review is required." left him to ask for one in words. The 10 minutes stay; the assistant is now woken to send the same review again on the page as it is, and he approves that one (`register.mjs`).
- **What a request carries, in the log.** `prompt weight` (every 30 minutes: the system prompt by section, the tool list by tool) and `tools used` (after each reply). Sizes and names only. For making requests lighter from a server's own numbers.

## 0.59.21 — 2026-12-28 — replies on GPT models no longer run out of room, and no "ended without an answer" after a card (web 0.59.21, mail 0.9.17, voice 0.10.0, worker 1.9.8, driver 0.51.0)

**Update the server and restart the assistant.** Nothing to do on the computers.

Seen in use on Dec 28, on GPT-6.2 Sol and GPT-6.1 Terra: "That reply ran out of room while it was reading … doing it again" twice, and "I ended that reply without an answer. Please send it again." three times. Read from that morning's gateway log, then reproduced on the pinned gateway (OpenClaw 2026.10.9).

- **The reading limit counted less than the gateway does.** Once the provider has reported a count in a conversation, the gateway adds the whole system prompt to it a second time (4 characters a token, times 1.2). The limit of 0.59.10 did not know that, so a reply read on until the gateway refused its next model call, by 1,000 to 4,000 tokens each time. The meter now counts as the gateway does (`economy.mjs`, `again`).
- **OpenAI models run under a context cap of 200,000 tokens, was 130,000** (Nov 26). The standing instructions and tools take about 65,000 tokens by now; with the second system prompt an OpenAI model had room for about 15,000 tokens of reading in one reply. The models take 1,050,000. The update raises a server that is at 130,000; the conversation itself is still shortened between two messages.
- **A reply the gateway recovers by itself is left alone.** After an overflow in the middle of a reply the gateway shortens the conversation and goes on with the same reply. PROCURATOR had already written "that reply ran out of room … doing it again" and queued the request a second time: it ran twice. It now asks the gateway first; while that reply still runs, nothing is said and nothing is started.
- **Shortening between two messages is asked again when the timing was bad.** "Session has an active run" or "has queued work" was taken for a failure, and the conversation was then left alone until it had grown by 40%: 123 messages. Now it is asked again, up to six times.
- **No "I ended that reply without an answer" after a card.** A model that ends without words is asked again by the gateway, and each asking was taken for a new reply, so the card that had gone out was forgotten. And a turn PROCURATOR starts itself (the wake after an approval) that does nothing and says nothing leaves no line at all.

**Tests:** the pinned gateway with a scripted model and a system prompt as long as the real one. 0.59.20: refused at 118,179 against 110,000, the note, the request queued again. 0.59.21 under the old cap: never over 105,000, no refusal. Under the new cap: a 12-document review in parts, never over 166,000 against 180,000.

**Not proven:** a live reply on GPT-6.2 Sol or GPT-6.1 Terra with this version.

## 0.59.20 — 2026-12-28 — an unconfirmed press no longer locks the browser, and iCloud opens as a page in the owner's own browser (web 0.59.20, mail 0.9.17, voice 0.10.0, worker 1.9.8, driver 0.51.0)

Until now every icloud.com address was refused, from the time when it stood for iCloud mail only. **Update the server.** The computers need nothing new after 0.59.15 (browser program 1.9.8).

**No lock after an unconfirmed press**

Taking an item out of a grocery cart timed out, and after that no page opened on any website until the owner had typed a `/webresolve` line. One unconfirmed step held up every browser.

- **It holds up nothing now.** Other browsers, new pages and the task itself go on. In that one browser the assistant looks at the page before its next step, by itself. Nobody has to type anything; `/webresolve` still answers, and is not needed.
- **An item in a cart may be taken out again** after a look. It was kept to one press like an order button.
- **What stays:** a final button (order, payment, submit) is not pressed twice by itself; a second press is still the owner's PRESS AGAIN card.
- **New:** a card for a final button says **CHECK FIRST** when an earlier one on that website was never confirmed within the last day, also from another browser or task. A free booking that a task could confirm by itself becomes a card in that case.
- Fixed before it shipped: a second new note or a second delete in iCloud would have been refused as a second press.

**iCloud in the browser**

- **Notes, Reminders, iCloud Drive, Photos, Calendar and Contacts open as icloud.com** in the browser on the owner's Mac or PC, never in the cloud browser, not by a route for one task or a site rule either. The owner signs in there once by hand: `/homesignin icloud.com pc`, then `/homeready icloud pc`. A signed-out page is recognised and said with the way in.
- **Reading and downloads run at once; every change is a card** (`icloud_web.py`), in the open browser mode, inside an approved task and under its grants. iCloud saves as you type and has no Save button, so typing in a note, a tick, an icon without a name, New, Delete, Move and Share all count as changes. The mark is part of the plan and of its fingerprint.
- **Find My is only looked at:** sound, lost mode, erase and remove are refused, with no card. Apple Account pages are read only.
- iCloud mail stays with the mail tools; `icloud.com/mail` still answers with their names.

Tested on made-up iCloud pages in a real Chrome and on Apple's signed-out pages. Not yet used with a signed-in account.

## 0.59.15 — 2026-12-27 — a long review goes on by itself, what the browser downloads is in the library, and Chrome's own boxes come to the chat (web 0.59.15, mail 0.9.17, voice 0.10.0, worker 1.9.8, driver 0.51.0)

Three failures of one evening. **Update the server, restart the assistant, then run the installer again on each computer** (browser program 1.9.8): downloads and permission boxes travel with it. The long reviews need only the server.

**Long reviews**

- **A reply no longer dies with "Context overflow" (P-CTX-1).** A review stopped after three reads because the conversation was full before it began: Claude shortens a long conversation on its own side and reports the short size, so the gateway's copy grew unseen, and after `/ai` the next model got it whole. When a reply ends and the conversation is over about 36,000 tokens, PROCURATOR has the gateway shorten it before the next message (it keeps the last 12,000 tokens as they are).
- **A read longer than one reply goes on in parts by itself** (`readon.mjs`). The reply that is full writes up what it has and ends with "Reading on: …"; the next part starts a few seconds later, and the last part gives the complete answer. Up to 8 parts or about $2 for one request, then you are asked. Your own next message comes first. `/budget read off` turns it off.
- **A reply that still runs out of room is done again once, by itself,** after the conversation has been shortened, when it had only read. A reply that had acted is yours to continue, as before.

**Files from the web**

- **What a browser step downloads goes into the library, the file itself,** up to 25 MB, any type, and from there into the chat (`chat_send_file`). Until now only its text travelled and the file stayed in the computer's Downloads folder. A health portal's downloads are not filed by themselves.
- **`web_save_file`:** the PDF that is open in the browser, or a file already in the Downloads folder of your PC or Mac, by its name. Only that folder, never a file that holds passwords or keys.
- The assistant no longer offers a copy it has no way to make.

**Chrome's own boxes**

- **"… wants to know your location", camera, microphone:** noticed, and sent to you as buttons: **Never on this site**, **Allow this time**, **Always on this site**. The box is closed and the page stays as it is, entries included. Only you can answer; the assistant is told that you were asked and goes on. `/webask` lists what is open and what you decided. A website's wish to send notifications is refused and closed by itself.
- The browser's watch process no longer makes every tab "visible", and no longer takes the place of your own Downloads folder.

**Tests:** the long review on the pinned gateway 2026.10.9 with a scripted model (24 documents, 576,000 characters, 3 parts, one answer; the failure reproduced and recovered); downloads, Chrome's real boxes and the whole path from a click to the chat with a real Chrome, the browser program, the relay and the server.

**Not proven:** a live review on Claude or GPT with these settings; live sites; Windows and Mac Chrome.

## 0.59.14 — 2026-12-27 — the assistant signs in with "Continue as", opens every website, reads Slack, and puts any file in the chat (web 0.59.14, mail 0.9.17, voice 0.10.0, worker 1.9.7, driver 0.50.0)

0.59.4 to 0.59.6 and 0.59.12 to 0.59.14 were built and used on the maintainer's own server first; this release brings them here, on top of 0.59.8 to 0.59.11 below. **Update the server, restart the assistant, then run the installer again on each computer** (browser program 1.9.7): "Continue as", cookie banners, elements handled with a script and the new vault sign-ins travel with it.

**Websites and buying**

- **`web_continue_as`: Chrome's own account box, and a site's Google button.** The box ("Sign in to … with google.com · Continue as …") belongs to Chrome, not to the page, so no page read showed it. The browser program listens for it from the moment a browser starts, and a read says that it is there. The tool picks the account and says whether the site let the owner in; it also works through the site's own Google button and the account list behind it. An account Google already knows on that site goes at once; the first time, one card, because Google then gives the site the owner's name, email and picture. Several accounts: it asks. Never a password, a passkey, a code or Google's own permission screens. (Listening only from the browser's start is on purpose: Chrome 159 crashes when a program begins to listen while Google is still checking a picked account.)
- **Every website is open.** The built-in table of sites that were closed or only read is empty. Rules you set with `/sitepolicy` stay, and it still closes a site (`never`, `read_only`, `owner_final`). Banks, brokerages and payment apps are closed until you open them: `/sitepolicy SITE browser`, or `/sitepolicy banks browser` for all. Some sites forbid automated use in their terms and may limit an account; a human check still stops the assistant.
- **No price limits.** The per-purchase cap, a task's spending limit and every rule that read an amount on the page as a reason to stop are gone: a job's pay was read as an order over the cap. What decides is the button and the address. An order, a payment or a checkout still comes as a card with the total the page shows, and nothing is bought without your approval. `/spendcap` says so; `/spendcard` is unchanged. "Sign up", "Apply" and "Start" are not buying words.
- **Cookie banners are accepted and closed by themselves**, in code, before a page is read and when one comes up late: no card, no model call. Only a box that is about cookies; never one that asks for anything else (terms, an age, a sign-up, a tick box about something else). `/sitepolicy cookies never` turns it off.
- **Elements a page handles with a script** (a row, a card, a title without a link) are listed and pressed like links. Starting an interview is always a card.
- A refusal on a home computer no longer offers a takeover link, which exists only for cloud browsers.

**The vault**

- **Sign in with Google works when Chrome answers with its own account box,** and a site you are signed in to already is said before you are asked. A Google login is added at the computer (`vault-google add`) and approved on the Vault page.
- **Sign in on the page that is open** ("sign in on this page"): the vault loads nothing and asks for Face ID as always. An address that was not saved is refused and named, unless you switch on any address at that computer (`vault-any-address on`, off by default).

**Slack, read only**

- One new tool, `slack_read`: channels, threads, search, people and direct messages, with names, your time zone and links. Nothing read is kept. A workspace is connected on **Settings › Slack** with an app of your own that has read permissions only. **Not used with a live workspace yet.**

**The chat**

- **`chat_send_file`: ask for any file and the file itself arrives in the chat,** from the library or Google Drive, any type, up to 50 MB. The Library tab has **Send to chat** beside **Download**, and keeps every type of file.
- **"Assign an agent", "close the browsers", "show me the notes" and "run here" work in words on Telegram.** The gateway names the sender differently before a reply than for a command, and the check took the owner for someone else.
- **"The tool run finished, but no final summary was produced" is gone.** It followed cards since November. The gateway requires words after a message of the owner and does not take NO_REPLY there, and PROCURATOR's own instruction after a card asked for exactly that. A card now asks for the sign 👆, which is taken out of the chat again; a line of the gateway that still comes is deleted after a card or a file, and otherwise changed into what was done.

**The installer** says where to run it when it is started on a Mac by mistake, and changes nothing there.

**Tests:** new suites for every part, in real Chrome with stand-ins for Google, sign-in pages and banners, and the plugin on the pinned gateway 2026.10.9 with a stand-in Telegram server and a scripted model. On the maintainer's own server since December 27.

**Not proven:** Slack has not met a live workspace, and "Continue as" and the cookie rules have few live runs behind them. The iCloud connector is not in this release.

## 0.59.11 — 2026-12-27 — the assistant does the work, a reply keeps to its budget, and an agent can take over with everything already read (web 0.59.11, mail 0.9.17, voice 0.10.0, worker 1.9.6, driver 0.48.1)

Three steps built one after the other (0.59.9, 0.59.10 and 0.59.11) and brought here together. **Update the server.** The computers' browser program is unchanged (worker 1.9.6).

**The reply budget had never stopped a reply**

- The limits of 0.58.2 were counted on the gateway's `llm_output`, taken to come after every model call. On the pinned gateway it comes **once, after the whole reply**, so nothing was counted while a reply ran: in a test a reply spent $2.04 under a $0.60 limit. Now each answer of the model is counted from `before_message_write`, with its own usage, before the tools it asks for run.
- **$0.50 a reply** (`/budget usd AMOUNT`). At the budget the tools stop, those of every plugin and connected server, and the reply writes up what it has. One that goes on is cut off at one and a half times the budget. 40 and 60 model calls are a guard against loops. An answer that asks for no tool is never cut off. Numbers saved by `/budget` in earlier releases are ignored, because they meant something else.
- **Its progress is saved, and you choose:** "continue" (a new budget), or **"assign an agent"** (`/assign`, `/assign legal`, `/assign research sonnet`; Spanish too). The task starts with the request, everything the reply had read, the steps that ran, the answer so far and the browser it had open, and may spend up to `/heavy limit`. Kept: the last three replies, 12 hours to assign, 7 days at most on disk. A reply that used health records is never kept, and text labeled as health details stops the hand-over.

**The assistant does the work in the chat**

- `/routing ask` is the default: a background task starts when you ask for one or accept the offer of one, or by itself for heavy work: legal work, research, an analysis of 25 or more documents. Read from your words in code; no model is asked. "Do it yourself" keeps a request in the chat. `/routing auto` brings back the earlier behaviour.
- A task leads on nothing above Sonnet or Sol unless you name the model.
- **Up to six work sessions at once** on a gateway that runs eight turns; a new server of 7.5 GB or more is set to eight.
- **A running task can be changed** (`work_steer`, or `/job T-12 tell WHAT CHANGES`) and stopped from the chat (`work_stop`).
- **A task can take over a reply** (`/routing takeover on`; off by default): a new, separate request while the assistant is still working hands the first one to a task. A correction stays with the reply. Never while a step that sends, signs in or calls is under way, in any plugin.

**A reply that reads too much, and a reply that fails**

- What one reply reads is measured against what the gateway will accept for the next model call, and on Haiku against the 100,000 tokens above which a call costs five times as much. A result over the limit is cut to what fits and says so. Before, such a reply was lost ("Auto-compaction failed before the next model request").
- **A failed reply gets a code, its cause, what had already run and the next step** (`P-CTX-1`, `P-MOD-429`, ...). `/errors` lists the last ones.

**Also**

- **An old `/ai` or `/effort` choice no longer comes back after a restart.** The gateway kept the note of the saved change for its next restart, posted it in the chat ("Gateway restart config-patch ok … /ai terra") and woke the assistant, which reported the old model as the current one. The change is saved without a note now, and the gateway says nothing. Run on the pinned gateway with and without the note.

Tested here: 60 new or changed plugin tests and 24 server tests, and the existing suites. The same modules were run on the pinned gateway 2026.10.9 with a scripted model in the maintainer's own tree (over budget, assign, continue, takeover, seven sessions at once); this tree was not. **Not tested:** a real model, Telegram, a live server.

**Known:** a new server's chat still starts on Sonnet 5.5; `/ai haiku` switches it. A background task's own budget is counted between its work sessions. The gateway's own error line still arrives before the coded one.

## 0.59.8 — 2026-12-26 — build material sent in the chat is read, and a code build can take it along (web 0.59.8, mail 0.9.17, voice 0.10.0, worker 1.9.6, driver 0.48.1)

The owner sends a script, a page or a .zip of a project in the chat and expects the assistant to open it and to build from it. Until now a text file was read only when it was UTF-8, and an archive that was not a chat export was stored unopened ("kept, not opened"). **Update the server.** The computers' browser program is unchanged (worker 1.9.6). The second part is used by PROCURATOR-X 0.3.11.

**Files in the chat and the library**

- **Source code and pages in any common encoding are text.** UTF-8 with or without a byte order mark, UTF-16 and UTF-32 by their marks, and Windows-1252 for older PHP, HTML and CSV files. Bytes with a NUL, more than a trace of control characters, or mostly outside plain ASCII are still not text.
- **A .zip or .tar is opened and read file by file** (`.zip`, `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`). In the library the first part is the list of files and each text file is its own part, so `library_search` finds a line of code and `library_read` opens that file. `owner_file_read` returns the list, then each file under its path. A ChatGPT or Claude export is still read as a chat export.
- **Within limits, and said when a limit is met.** 5,000 entries, 500 MB declared size, 600 text files of at most 400 KB each, 12 MB of text per archive. The archive is read in memory: nothing is unpacked to disk and nothing is run. Links, entries with a password and archives inside the archive are listed, not opened. `.git`, `node_modules`, `__pycache__` and similar folders are counted, not listed.
- **Keys and password files are listed, never read**: `.env`, `*.pem`, `*.key`, `id_rsa`, `.npmrc`, `wp-config.php` and the like. The library's text is searched and quoted; a key has no business there.
- **Archives kept unopened by earlier releases are opened** by the library's regular refresh, twenty at a time.

**Reference files for a code build (for PROCURATOR-X)**

- **`library_reference`**, an owner-socket action: what a library item is (name, size, sha256) and, on request, the original through the inbox folder. Only an item the conversation may read; never one with a health label.
- **The build relay's `ref` command**: a builder gets the reference files of a build it claimed, three megabytes at a time. Only the files the approved plan lists, only when the file on the server has the size and sha256 the plan states, only while the build runs. The plan is what the owner approved, so the existing approval covers exactly those bytes; there is no second approval.
- **A build with reference files waits for a builder that can fetch them** (the builder says so when it checks in).
- **A builder says what it can do** (`features` in its check-in: short names with a few words each, for example a browser for tests), and a build whose plan `needs` one of them waits for a builder that has it. Used by PROCURATOR-X 0.3.12.

**A command pasted as formatted text (X22)**

- **The chat says so, instead of answering as if it had run.** A command copied out of a code block reaches the bot in the typewriter font. Telegram marks it as code and not as a command, the gateway turned the mark into backticks, and the assistant answered "I received your answer" to a `/masteranswer` that nothing had received. Now a message that is one command and nothing else, hidden by formatting (code, bold, italic, quote) or by an invisible character, is caught before the assistant. So is a line that Telegram did not mark as a command.
- **Commands that only read, and answers and notes that name their build or run by its id, are run as sent**: `/manual`, `/buildstatus`, `/buildlog`, `/buildreview`, `/masterstatus`, `/buildnote`, `/masteranswer`, `/masterpause`, and the status forms of a few others.
- **Every other command is answered with NOT RUN**, the clean line, and a button that copies it. Approvals, sending, calls and settings run only from a line the owner sends plainly: a forwarded message looks the same at this point, and nobody approves by forwarding.

Tested here: 26 new library and broker tests, 9 relay tests, and the existing library, document and connector suites; 11 tests of formatted commands, and the same messages through the pinned gateway 2026.10.9 against a stand-in Telegram server (before the change the command reached the assistant; after it, it ran or was answered with NOT RUN). **Not tested on a live server yet:** a real Telegram upload of a .zip, .py, .php or .html through the gateway. The gateway's own download limit for a bot is 20 MB per file.

## 0.59.7 — 2026-12-25 — a Windows PC answers to its name, an order button is not a payment form, and the vault gets past a dead sign-in link (web 0.59.7, mail 0.9.17, voice 0.10.0, worker 1.9.6, driver 0.48.1)

Three things that stopped real errands on December 25, and one question the Windows installer should never have asked. **Update the server, then run the installer again on each computer:** the vault's part travels with the browser program. 0.59.4 to 0.59.6 were builds for the maintainer's own server and are not part of this release.

**A PC added with a join code**

- **"My PC" finds it.** The join registers a Windows PC as `pc`, and every word "pc" meant the older name `home`. No computer had that name, so `/homesignin SITE URL pc`, a page asked for "on my PC" and the vault's own opening answered "Their PC is offline" in the same minute that `/weblane` showed it online. One place now decides which registered computer the word means. Macs and PCs added before the join code were not affected.
- **"Offline" is said only of a computer that is added and silent.** When no computer has that name, the answer says so and lists the ones that are added.
- A second PC that joins where an older one is registered as `home` is named `pc-2`: two computers never answer to one word.
- **The Windows installer asks for no server address in step 2.** That step installs Chrome, Node.js and Python and threw the answer away; an empty answer stopped the setup. Where a shell installer does need the address, an answer that is not one is explained and asked again.

**A button refused as "a payment form"**

On December 25 the assistant could not open an order on a store's purchase history: "View order details" was refused three times, in two read-only tasks and in chat, with "Complete credential, identity-number, or payment forms yourself using browser takeover". No card was sent, and the assistant told the owner to click at the computer. The page is built by script and has no `<form>`. The rule that protects a sign-in or card box outside a form held every plain button on such a page.

- **Only something that can hold typed text is a protected field.** A promotion tile, a row or a heading whose words name a card or a password is content. It was counted as a card box when the page made it focusable or handled it with a script. Every input that takes text, a text area, a select, an editable region, an ARIA text box, a web-component field, a frame and a canvas still count.
- **A real card or sign-in box built by script holds its own buttons, not the whole page.** A button is now "elsewhere" when the driver's page read shows it outside the field's own box, the box has a button of its own and at most six typed fields, the page around is not one long form, and the button's words are not those of a send button. For a password box the two must also not sit together in a small box. Never on a cart or checkout page, across a frame, for a button with no words, or on a page that is not in English or Spanish. Any doubt keeps the refusal.
- **The refusal says what stopped the press.** It names the field, says that no approval card can allow it, and no longer offers a takeover link on a home computer, where there is none.
- Unchanged: a protected field is never typed into or clicked; a button in the same form as one, the box's own button, and every sign-in, payment, final and consent button are judged as before.

**The vault** (worker 1.9.6)

- **The saved sign-in address is where the search starts, not a page that must still work.** Sites change these addresses, and some carry a one-time token. When the saved one is dead (an error status, or a page with no way in that says something went wrong), the vault tries it without its query, then the site's home page, and follows the site's own Sign In button. Every start is on the saved address's own website; where a password may be typed has not changed. After 22 seconds no new start is opened.
- **A site that never answers no longer blocks the browser.** The tab was left loading when the vault gave up, and no later sign-in could connect to that Chrome. The load is stopped now.
- **Human checks are read from the browser's own frame list,** so a check box in a closed shadow root is seen and named. Before, such a page ended as "kept its sign-in button greyed out".
- **A check stops a sign-in only when it is in the way.** "Sign in with Google" looks for Google's button first; an "I'm not a robot" box in the email form beside it no longer reads as a check over the whole page. A greyed-out Google button is waited for and never pressed.
- **On the password way the check comes first.** A box only a person can tick is waited for before the user ID and password are typed. Tick it in the PROCURATOR window on that computer, before you approve or within 20 seconds after, and the vault goes on by itself.
- A "Just a moment..." page gets 20 seconds instead of 3. A site that refuses every start says so (`site_refuses_this_browser`), and so does a Google button that stays greyed out (`google_button_disabled`).
- The vault still never ticks, drags, holds or solves a check.

**Tests:** `test_pc_name_0597.py`, `test_windows_prepare_196.py`, `test_protected_0597.py` (28, from page reads made by the real driver in Chrome), `runner.protected0597.test.cjs`, `vault_1_9_6_checks.test.cjs` (25, real Chrome, stand-in pages and a stand-in Google), `test_vault_words_0597.py`.

**Not proven:** none of it has run on a live site or on an owner's server as released. The shop pages, the sign-in pages and the PC in the tests are stand-ins.

## 0.59.3 — 2026-12-23 — calls turn on on a new server, and an email leaves only from the approved address, iCloud replies go out (web 0.59.3, mail 0.9.17, voice 0.10.0, worker 1.9.3, driver 0.48.1)

On December 23 a new server turned on Google, calls and voicemail with real accounts for the first time. It works; this release fixes what got in the way. The browser worker is unchanged.

**Calls**

- **The phone service starts on a new server.** The installer keeps `/opt/procurator` for root alone, so the call bridge, which runs as its own user, could not read its program ("Permission denied") and turning on calls always failed. Root now copies its two files to `/usr/local/lib/procurator-voice-http` at each start and it runs from there. The install folder stays closed.
- **It is not started while calls are off.** It used to fail and start again every three seconds from the install on.
- **A second try works.** With the phone settings already there, nothing was left to change, and OpenClaw refuses an empty list ("--batch-file must contain at least one config update").
- **A failed try really ends with calls off.** OpenClaw takes a settings file that shrank to under half for a damaged one and puts its backup back at the next start, and that backup had calls on: the page said "on" and "everything is back as it was" at once. The undo now looks again, turns calls off with OpenClaw's own command, and says so only when it is true.
- What failed is said in words, and in the owner's language. The example in "Your own cell phone" no longer looks like a saved number.
- **The fresh-install check starts the phone service** as its own user on a new machine (`bin/install-gate.sh`, 5c).

**Email**

- **An approved email leaves from the address in its review, or not at all.** With two Gmail accounts the review could name one and the message leave from the other. A draft now names the Google account that is connected for sending; if another one is connected before the approval, or `PROCURATOR_MAIL_GMAIL` names a different one, nothing is sent and the reason is given.

**iCloud mail** (relay 4; stress-tested with the real mail service and relay against stand-ins for Apple's servers, then used on the owner's server)

- **Replies and reply-alls go out, in their thread.** Since the mail release of December 21 a reply carries thread headers, and the iCloud relay refused them. With an older relay the reply goes as a separate email and the review says so.
- **A failed send says so, with the reason.** Refused password, sender or message, "try later" and an unreachable server ended as "unconfirmed" for ever. They are now "NOT sent". Only when the connection is lost after the message was handed to Apple is the outcome unknown, and then it says that; nothing is sent twice by itself.
- **Up to 30 recipients** (20 each in To, Cc and Bcc; it was 5 and 8 in all). Needs relay 4 for iCloud.
- `mail_manage` on iCloud also flags, archives and moves to a folder; an answered message gets its "replied" mark; lists show flagged mail, and searches take `cc` and `flagged`.
- **Every mailbox:** long Outlook and Exchange message IDs no longer break a reply's thread, a subject arrives exactly as reviewed, text pasted from Windows is accepted, text after a picture in an iPhone email is shown, an email attached to an email can be read and forwarded, answering your own sent message goes to the people it went to, and a very long original no longer makes a draft that cannot be reviewed.
- A server with an iCloud relay updates the relay with its own mail deploy; until then replies go as separate emails and eight recipients is the limit.

**Guides**

- Google: what to do when **Publish app** is grey (test users, 7 days), which of the two address boxes to use, and not to photograph the page with the secret. Voicemail: an iPhone without the Live Voicemail switch needs nothing turned off.

**Known:** an update does not restart an assistant that is already running. After the installer: `docker restart -t 60 procurator-openclaw-gateway-1`.

**Not proven:** the fixes themselves have run on no real server as released; the first new server got through with the same change made by hand. The two-account check for email is tested on stand-ins.

## 0.59.2 — 2026-12-23 — what the first new owner's install showed: setup, installers, two Outlook mailboxes, and lighter research (web 0.59.2, mail 0.9.16, voice 0.10.0, worker 1.9.3, driver 0.48.1)

On December 22 a new owner installed PROCURATOR in Spanish on a new server, with an iPhone and a Mac. This release fixes what got in the way. A new worker version, so the dashboard asks each connected computer to update once.

**Setup**

- **"Is this you?"** After Start is pressed, the setup page shows the name, user name and photo of that Telegram account and asks before it makes it the owner. A new phone number had opened the account of the person who had that number before.
- **The bot answers a plain Start** ("open me from the setup page") instead of staying silent, and the page has a code to scan and a line to send by hand for a computer without Telegram.
- **"You're set up" waits for the passkey**, or for an explicit "Finish without a passkey".
- **The warning about the setup link stands above the link and its code**, in words about screenshots, and `sudo procurator setup-link` shows the code too.

**Installers**

- **A join line that fails is explained and asked for again**, up to five times, and the window says NOT FINISHED when the computer was not added (it ended with "Done").
- **One server installer at a time**, and lines pasted ahead are not taken as answers.
- **An add-on that does not fit the new version is found before anything is downloaded or changed.**
- No example of a website the new owner does not have; the remaining English lines of the Spanish install and of the Accounts page are translated.
- The guides say which step belongs on which screen: the server's console, the phone, or the computer being added.

**Chat**

- **An answer Telegram did not confirm is sent again.** The pinned gateway (OpenClaw 2026.10.9) answers a failed or unconfirmed final send with "I couldn't confirm the reply reached Telegram. Check OpenClaw chat history …" and never resends, so the answer stayed in the session only. `delivery.mjs` keeps each chat turn's answer in memory, watches what the gateway reports after a send, and on that line (either wording, or the "won't resend it automatically" notice before the next reply) sends the answer once more under "Telegram did not confirm my last answer, so here it is again": through the gateway, then through the broker, then again after Telegram's own wait. An answer the gateway reported delivered is never resent. Failed sends are written with Telegram's reason to `delivery-log.jsonl` and the gateway's log, without any words of an answer. The gateway's own line still appears first; it goes away only with a newer gateway.

**Email**

- **Outlook and Hotmail in Spanish**: unread mail, searches and the sender of an opened mail are read as on English pages. Another language is named in the answer.
- **Two Outlook mailboxes**: every answer names its mailbox (`outlook_boxes.py`). With two open and none named, nothing is read and both are listed. If a saved login shows another mailbox than before, nothing is read or typed until the owner says which is right. A second account of one browser keeps its own folders. A login signed in to its own Chrome profile keeps it.
- **Sign-in codes in subjects are hidden when emails are listed** (iCloud, Gmail, Yahoo, AOL, Outlook, mission watches), unless the owner asks for the code. Order, booking and other numbers stay.
- **A school or work Gmail without app passwords can be read** with a Google sign-in of its own, asked by its own button on the Google card and only with the server's own client. It asks for one permission, reading mail, and appears as one more mailbox. When the school blocks the app, the page says that only its administrator can allow it, and what is left.
- A mission watch on iCloud mail never saw a message (it looked for the list under another name). It does now.

**Research cost** (0.58.5 hotfix 12)

- Copying the owner's own emails and records is no longer treated as research: it runs with the few tools it needs. Budgets hold inside a task's own sessions, and work saved so far is handed over in code when a budget is reached. It reads requests in Spanish as well.

**Not proven:** this release has run on no real server yet. The Spanish Outlook labels come from Outlook's Spanish as it is known, not from a recorded page; two mailboxes, the school Gmail and the Windows installer are tested on stand-ins only.

## 0.59.1 — 2026-12-22 — phone calls and Google on a new server, orders by phone, calls in English and Spanish (web 0.59.1, mail 0.9.15, voice 0.10.0, worker 1.9.2, driver 0.48.0)

Found while installing the first tester's server: both worked only where they had been set up by hand in November.

- **Turn on calls** (Setup › Phone, or `sudo procurator calls on`). Checks Twilio, the number, the OpenAI key and its voice before changing anything; installs the phone service; writes the settings with the same scripts the first server uses; restarts; checks that a request Twilio did not sign is refused; then points the number here. A failure at any step puts everything back. **Turn calls off** gives the number its earlier settings.
- **Running the installer again no longer switches calls off**, and a restart from the page keeps the end-of-call fix. That fix now finds the phone service where a new server keeps it, and needs no Node on the server.
- **The assistant on a call can read its brief again:** `phone_line_info` was missing from the connector list, so every use was refused.
- The voicemail greeting starts in Spanish for an owner who chose Spanish. In English nothing changed.
- **Google in one card** (Settings › Connections › Google): save the server's client, connect, test. One sign-in gives Calendar, Tasks, Contacts, Drive, Docs and sending, with no other program (`google_api.py`). Servers with the older setup keep using it.
- **The assistant knows which mailboxes are connected.** It said Gmail was not set up while it could read it. Its status is also checked again when it is more than a minute old, so a computer or account connected a moment ago works at once.
- **The buttons on Machines and Phone work** (`post is not a function`; "Reload the page").
- Calendar times use the owner's own time zone (they were Eastern for everyone).
- The rest of the Phone page is in Spanish.
- **Orders by phone** (voice 0.10.0). Call the assistant's number from your own cell, or send `/callme` and it calls you, and ask for anything as in Telegram. The words go to the same assistant and the same conversation; the answer is said on the call and goes to Telegram; approvals stay in Telegram. "Call me at 5 and remind me about the bank" works too (`phone_call_me`: your saved cell only, now or at a set time). A caller is taken for you only when your phone company confirms the number to Twilio (STIR/SHAKEN level A); otherwise the assistant hangs up and calls your saved cell. On for every server with calls on; Setup › Phone turns it off.
- **Calls in English and Spanish, with the same functions in both.** An approved call has a language on its card (a Spanish opening was refused before, because it does not contain "AI"); menus, hold, voicemail, call screening and closed offices are recognised in Spanish; the voice follows the other side when it changes language; reports and voicemail messages come in the owner's language; the test call speaks Spanish to a Spanish owner. The voicemail greeting offers the other language in one short sentence (it can be turned off).
- The end-of-call fix now also adds the owner's line to the phone service, on servers that had the first fix too, and restarts the assistant so that it takes effect.

**Not proven:** tested with the real assistant, phone engine and call bridge, and stand-ins for Twilio, OpenAI and Google; no real call and no real Google account yet. Calls and Google stay off until the owner turns them on. Not included: marking Gmail read, junk or trash through the new sign-in; more than one Google account for Calendar and Drive.

## 0.59.0 — 2026-12-22 — the first release for the tester pilot: every hotfix, the speed sprint, browser worker 1.9.2, and the Core side of two agents (web 0.59.0, mail 0.9.14, voice 0.9.2, worker 1.9.2, driver 0.48.0)

One release that gathers what was built on separate branches since 0.58.5. Each part keeps its own entry below.

- **The 0.58.5 hotfixes 6 to 11**, which 0.58.6 to 0.58.9 did not carry: attachments on iCloud and app-password mailboxes read and looked at; word-for-word email records of any length in Google Docs, in date order, with attachment text; the owner's own records in their own Drive (`/drivehealth`); a health task moved to an Anthropic model instead of refused, and able to read the owner's mail; Outlook drafts, replies, reply-all and forwards with recipients in one tool (`outlook_compose`).
- **The speed sprint, S1 to S5** (browser driver 0.48.0): a control past the first 120 on a long page can be pressed; a click on a control the page had just drawn again is retried or reported; shorter fixed waits after a press; a same-site tab settled in 0.3 s.
- **Browser worker 1.9.2**: the vault signs in on Spanish pages by the rules it uses on English ones, the worker's own questions in Spanish, its two pages (password import, pairing) in PROCURATOR's look, and the speed driver. A new worker version, so the dashboard asks each connected computer to update once.
- **Spanish web pages:** seven more phrases held to their English twins' approval rules ("Llévatelo ahora", "Generar pedido", "Hacer un giro", "Traspasar fondos", "Tirar a la papelera", "Hacerme socio", "Recargar"), found with a third list of 50 labels the tests had not used; 56 pairs added to the test.
- **Two agents with shared context, Core side** (MA-00 to MA-08 part 1): conversations, shared facts, the turn gate, dashboard conversations, progress emails, proposed run changes, `/xrun`. Every switch is off; PROCURATOR-X 0.4.0 turns `conversations` and `shared_recall` on when it is installed, and `sudo procurator features off conversations` turns them off again.

- **Adding a computer works on a new server.** On a page with no sign-in waiting, `Create a code` answered "post is not a function" and `Same code: add` failed the same way, and the Phone page's number buttons only said "Reload the page": the page script handed its functions over on its last line, after an early return. Found in the first tester install (Dec 22); a test now presses the buttons.

Not in this release: the Apple Companion; Outlook attachments (mail Part B); MA-09 (archive, forgetting across summaries, recovery) and Telegram topics.

## Unreleased — browser worker 1.9.2: the vault signs in on Spanish pages; the two pages on your computer in PROCURATOR's look

- **The vault reads Spanish sign-in pages with the same rules as English ones.** The rules that find the form, choose the password way, read a refusal, ask where a code should go and recognise a human check were lists of English words. One table of Spanish phrases (`integrations/web/signin_words.json`) lets all of them read both languages, on the computer and on the server. The site's own words are still what the owner is shown.
- **A safety gap on Spanish pages is closed.** On the way to a sign-in form the vault refuses to press "Buy", "Pay", "Register" or "Continue with Google". On a Spanish page it did not refuse "Comprar", "Pagar", "Registrarse" or "Continuar con Google". It does now, and tests hold every refused English label to a refused Spanish one.
- **"Create account" and "Delete account" are refused in English too.** The rule let a button through when it also named a sign-in, and the word "account" counted as one. This is the only change to an English page.
- **A sign-in's second screen** (a code, "trust this device?") is read in Spanish on the server, with the same limits on what the assistant may press or type there.
- **The browser worker asks its own questions in Spanish** when the computer's language is Spanish: the join line, the pairing code, `vault-pair`, `vault-import`, and the import and pairing pages. "Sí" is an answer where "yes" was.
- Tests: every sign-in test page also runs in Spanish, once as sites in Spain write and once as sites in Latin America do, and must give the English result. Not run on real Spanish websites yet.
- The password import and vault pairing pages, which the browser worker opens on the Mac or the PC, have the logo and the website's look (they were white pages with blue buttons and no logo). Nothing they do changed: the same steps, the same code to compare, the same words, and they still load nothing from elsewhere.
- **Every connected computer will show "update" on the dashboard** once a server runs this, as with any new worker version. 1.9.1 is the number of the speed release, which was planned first; releasing both together asks for one update instead of two.
## 0.58.5 hotfix 11 — 2026-12-22 — Outlook replies, forwards and recipients in one step; no stale tasks (web 0.58.5; Correspondence agent 6)

From the same morning, 8:30 to 9:30 AM. Seven recipients took an 18-step browser task. A reply inside a thread went to a background task whose agent could only read Outlook ("no tool for it yet"), then to a second browser task that could not type the text ("Outlook's editor isn't accepting my entry"; the owner was asked to open the reply in its own window). Two turns ended with the prompt too large, and after one of them the worker took up the recipients task, finished half an hour earlier, and opened Drafts.

- **`outlook_compose` writes every kind of Outlook message**, one card each: `mode` new, reply, reply_all, forward, or open (the form that is open now).
  - A reply or forward opens the message (`message_id` from `outlook_mail`) and presses Outlook's own Reply, Reply all or Forward: an ordinary press, checked by the server's own classing, no card. One message in the conversation: pressed at once. Several: the answer lists each button with the text beside it (about 1,600 characters, never the page), and the next call names one with `press`. Never a guess.
  - `to` and `cc` take email addresses and go on the same card, typed after the text. A name is refused with how to find the address.
  - What it returns is short: no page read comes back into the conversation.
- **A step on a page of more than 120 controls reaches its control** (the server half of speed S1, which works with driver 0.47.1 as deployed): a read with `find` is remembered, `prepare` reads with it, the plan carries it and the step sends it. Without it the deployed driver answers "Control changed", or, for an ordinary press, presses the one look-alike a plain read lists (in the stand-in: the toolbar's Reply, which answers another message).
- **The Correspondence agent can write in Outlook** (version 6: `outlook_compose` added by name; its browser access is otherwise still read).
- **A finished errand can be closed.** `web_task_complete finished=true` closes an errand task in which nothing final was pressed (a draft, recipients, an edit); its browser stays open. Before, such a task could not be completed at all and stayed active for hours.
- **A failed turn takes a task up again only when the task was stepped in the last ten minutes** (was: the 35-minute run window).
- **The capability card is no longer than before hotfix 10** (7,530 characters; 7,531 before): hotfix 10's wording had made it 41 longer, which with PROCURATOR-X laid over passes the 8,100 limit.

Not changed here: the gateway's own messages ("no final summary was produced", "couldn't confirm the reply reached Telegram"), which followed the over-large prompts; the Send card, which shows the form's subject but not its recipients; attachments.

## 0.58.5 hotfix 10 — 2026-12-22 — a new Outlook draft in one step, whatever its length (web 0.58.5)

From Dec 22, 8:00 to 8:27 AM: the owner gave the subject and body of an email (3,429 characters, 19 lines) and asked for a draft in Outlook. It took five requests. The assistant pressed New mail beside the message list, did not find the form's boxes there, and answered three times that Outlook "won't let me enter the subject or body". The same text went in at once on Outlook's own full-page form.

- **New tool `outlook_compose`** (main assistant): subject and body in, one card out.
  - It opens Outlook's full-page form (`/mail/deeplink/compose`), waits for it, and finds the two boxes by their own labels (English and Spanish Outlook), never by position. Two alike, or none, is "not found": nothing is typed and the answer says how to go on.
  - Both entries are frozen with the exact text in the ordinary browser review: same card, same `/webapprove`, the whole text as a file. There is no other approval.
  - It has no code path that presses Send or fills recipients.
- **A task says what is wrong with a long text.** A task approval holds values of up to 300 characters (500 for a named field), on one line. A longer one was answered with "Shorten it and send it again" when the task was prepared, and with "Ask the owner in Telegram for the value; do not guess" when it was typed. Both now say that the text needs one card of its own, that the website did not refuse it, and not to shorten it (`long_text`). What a task may type without a card is unchanged.

Not established: why the boxes were not found beside the message list. In a likeness of that page the driver lists them (places 115 to 118 of 120).

## 0.58.9 — 2026-12-21 — Every screen in the look of the website: dashboard, sign-in, setup, installers (web 0.58.9, mail 0.9.13, voice 0.9.2)

The owner asked for the installers, the dashboard, the sign-in page and everything else PROCURATOR shows to have the design of the landing page, with the official logos. The colours, fonts and logo had been on the box's pages since 0.56.2; a review of every screen found what still differed.

- **Dark, like the landing page.** The box's pages used to follow the device, so on a light device they looked unlike the website. They are dark now, on every device. **Settings › Appearance** has Dark, Light and Match this device; the choice is a cookie on that device (`pc_look`), so a phone and a computer can differ, and nothing is sent to the server or stored there. Rules left from before 0.56.2 that followed the device by themselves are gone.
- **Every page opens with a heading:** a small amber label with its section, then its name. An add-on's page may bring its own heading (it starts with `class="pagehead"`), which PROCURATOR-X uses for its logo.
- **Sign-in, passkey, expired-link and message pages** sit on the landing page's dotted ground, with the logo, one card, a large heading and fields and buttons of full size. The passkey's name, which was a tiny unstyled box, is a field.
- **Screens that had no design at all** have it: the messages of the private sign-in, upload and activity pages, the page of an app that could not connect, the live view opened from Telegram, the page Telegram opens for the dashboard, the sign-in relay's page, and the public pages for Google's consent screen (only their style; their words are the owner's).
- **Fields and lists.** File buttons, search, date and unnamed fields are styled; numbered steps show their numbers again; cards no longer touch; the setup guide's steps line up. On a phone, tables no longer break words into one letter a line (a wide one scrolls inside its card), and the Handover, Library and Memory forms stack.
- **Installers.** The server, Mac and Windows windows open with PROCURATOR's name and what the window does, in the brand's amber when they are in a terminal and in plain text when they are not (`NO_COLOR` is respected). The Mac package shows the logo, on a light and on a dark Mac, and its two screens can be read in dark mode, where their text used to be black.
- **The server installer, pasted into a Mac by mistake,** says in both languages which computer it is for and changes nothing (it stopped with "bad substitution"; pull request 6).

No function, permission, approval or address changed. The browser worker is unchanged (1.9.0), so no computer needs an update; its own two pages (password import, vault pairing) follow with its next version.

Not in this release: the Mac package has not been built and opened with the new screens yet. The sign-in relay and the public Google pages change when their own servers are updated.

Tests: `test_brand_0589.py` (every tab's heading, both looks and their contrast, the page policies), `tests/test_brand_installers_0589.py`.

## 0.58.8 — 2026-12-21 — Spanish from the first step: installers, setup errors, the passkey page and the dashboard (web 0.58.8, mail 0.9.13, voice 0.9.2)

0.58.7 put Telegram, the approval cards and the setup page into Spanish. A Spanish-speaking new user still met English before and around them: the server installer, an error on the setup page, the page that creates the passkey, the installers on the Mac and the PC, and the dashboard.

- **The server installer asks first.** `bin/install.sh` shows "1) English 2) Español" before anything else on a new server and goes on in that language; `--lang es` (or `en`) skips the question. The box keeps the choice (`PROCURATOR_LANGUAGE` in instance.env), so the setup page opens in it. A choice made while installing stands even when the browser is set to the other language; with nobody to ask (cloud-init, a pipe without a terminal) the installer runs in English and the setup page follows the browser, as before. An upgrade speaks the language the box has and asks nothing; `--lang es` on a box in use changes its language.
- **`sudo procurator language es`** is the same setting as `/language es`, from the server's console.
- **Setup errors** (a wrong key or token, a link that expired, a step that failed) are in the page's language, and so is the setup in the terminal (`bin/connect-accounts.py`, also `--lang`).
- **The dashboard's pages (`page_i18n.py`, `i18n/pages_es.json`).** One function translates every page and answer on its way out: the passkey pages, sign-in, setup guide, accounts, machines, vault, phone, settings and the rest, about 1,100 of our own phrases and the messages of their scripts. Only words change: ids, addresses, form values, `data-post` and `data-body`, codes and scripts' own names do not, an `<option>` without a value keeps sending its English words, and a page in English is byte for byte what the code built. What the catalogue does not know stays in English.
- **Mac and Windows installers** follow the computer's language; one key switches it at the start, and the terminal scripts take `--lang es`. The Mac package has its two screens in both languages. The browser worker is unchanged (1.9.0), so its own two questions while a computer is added are in English; the Spanish window explains them before they come.
- **Add-ons bring their own words:** `i18n/es.<id>.json` and `i18n/pages_es.<id>.json`, read beside PROCURATOR's. PROCURATOR-X uses both.

Not in this release: the browser worker's own questions (join, vault-pair) and its import page, `sudo procurator setup` and `doctor`, the manual and guides, and some rarely used parts of the dashboard. No fluent reviewer has signed off the wording yet, and nothing here has run on a real server, a real Mac or a real PC.

Tests: `test_page_i18n.py` (13), `test_install_language_0588.py` (10), `test_installer_language.py` (7; the Windows file is parsed by PowerShell on GitHub's runners). The fresh-install gate runs the installer a third time with `--lang es` and opens the setup and passkey pages in Spanish.

## 0.58.7 — 2026-12-21 — Spanish: the owner's language, and Spanish web pages held to the same approval rules (web 0.58.7, mail 0.9.12, voice 0.9.1)

The owner asked on Dec 21 for PROCURATOR in Spanish, chosen at setup and on the dashboard, working from Telegram. Reading the code for that showed a safety gap that had to close first: every rule that decides whether a click needs the owner is a list of English words.

- **Spanish pages get their approval cards (`page_lang.py`).** On Core 0.58.6, "Comprar ahora", "Pagar", "Enviar", "Eliminar cuenta" and "Acepto los términos" were classed like any link: of 17 button labels, the 14 that stop in English all ran as routine in Spanish, a read-only task could press "Añadir al carrito", a text box labelled "Contraseña" could be typed into, and "$1.284,20" was read as $1.28 against the spending limit. Now a label is read as written or with its Spanish phrases put into the rules' own English ("Realizar pedido" → "place order"), so every existing rule applies to both; addresses too (`/carrito`, `/iniciar-sesion`). Amounts are read in both conventions ("1.284,20", "84,20 €"). The page's own warnings ("¿Está seguro…?", "no se puede deshacer") reach the card. English text takes the path it took before.
- **A page in another language.** The broker judges a page's language from its text. On a page that is neither English nor Spanish, a button is never routine: it goes to the owner as a commit. Links, ticks that only choose, and controls the rules did recognise keep their class. On a Spanish page, a button that starts with an action verb the list does not know ("Embargar", "Subastar") goes to the owner, and so does, where a price shows, a button none of whose words are known.
- **A wider check before the merge.** The first word list held for the 35 label pairs it was tested on. On 95 more, 21 were still looser in Spanish than in English ("Finalizar", "Contratar plan", "Presentar solicitud", "Postularme"). The list was widened, the unknown-verb rule added, and a second set of 116 pairs written afterwards; all 208 different pairs are now tests, with 60 everyday buttons that must not ask. The phrases are filed by their first two letters: a 3,000-line page's total is read in about 30 ms, not 350.
- **Hidden instructions, away-from-home phrases, saved preferences.** The injection word screen, the "nobody is home" screen for public posts and the guard that keeps a saved preference from granting permission read Spanish.
- **The emergency notice.** "Tengo dolor en el pecho", "No puedo respirar", "Me quiero morir" and the like send the fixed 911 / 988 notice, in Spanish (988: press 2, or text AYUDA), under the same context rules as English.
- **The owner's language (`i18n.py`, `i18n.mjs`, `i18n/es.json`).** English or Español: on the setup page (before step 1; a browser set to Spanish starts in Spanish), in dashboard Settings, and with `/language es` or `/idioma es` in Telegram. The web broker keeps the setting and mirrors it to a one-word file the mail broker and the three plugins read. The model is told to write to the owner in that language; emails, messages and calls to other people stay in the recipient's language.
- **Cards and replies from a catalogue.** What PROCURATOR itself writes is put into Spanish line by line from a catalogue of its own sentences: browser task cards, browser action reviews, purchase approvals, email send and trash reviews, text-message and phone-assignment reviews, their copy buttons, and the commonest replies. Data is never translated: it sits in a placeholder, after a known label, or on a line the catalogue does not know. Command lines, codes, addresses and amounts are never changed, an email's own text is marked and passed through untouched, and approvals bind the content's hash, so what an approval covers is the same in both languages. A card that would pass Telegram's length once translated goes out in English.
- **The rest (`lang_rest.py`).** Lines the catalogue does not know yet (most command replies) are translated by the small model the injection screen uses, never on a message that carries an approval line, and only when the answer keeps every command, number, amount, address, code and quoted text exactly; otherwise the line stays English. Cached, capped at $0.50 a day, switchable in Settings.
- **Also in Spanish:** "cierra los navegadores", "qué está corriendo", `/remind en 20 min …`, `/remind mañana 9am …`, and the 1 / 2 answer to the heavy-research question. Copy buttons now form under a label with an accent ("Aprobación: /mailsend …" made none).

Not in this release: the dashboard's pages (only the Language card is bilingual), the Mac and Windows installers and pairing pages, the vault's sign-in on Spanish login pages (worker side), the manual and the guides, PROCURATOR-X's own catalogue (its replies go through the fallback; its approval cards are in English). Not proven live: every check here ran against the rule functions and the card builders, not a live errand on a Spanish site.

Tests: `test_page_lang.py` (26: 35 and then 208 English/Spanish label pairs never looser in Spanish, in the classifier, in an autonomous task and in a read-only task; ordinary Spanish buttons still run; amounts; page language; English unchanged), `test_language.py` (22: the engine, what it never changes, the fallback's rules, the setup page, every installed copy equal), `i18n.test.mjs` (10: the same cases through the JavaScript engine, `/language`, the emergency notice, quick commands, `/remind`, the preference guard). Deploy web first, then mail; the gateway restarts to load the plugins.

## 0.58.6 — 2026-12-21 — the 0.58.5 hotfixes and mail Part A as a release; PROCURATOR-X builders registered from the server console (web 0.58.6, mail 0.9.11)

The release new users install. It gathers what the owner's server has run since Dec 21 (the entries below, from hotfix 1 to mail release Part A), adds PROCURATOR-X 0.2.0's Core side, and lets a new user register a PROCURATOR-X workbench box without a second computer.

- **Everything deployed since 0.58.5,** unchanged: hotfixes 1 to 5 (long Google Docs corrected in place, private folders read, every agent reads every research source, emails read in full and empty folders searched, long tasks keep their notes) and mail release Part A (reply, reply-all and forward in the thread; any file from a received email; more file types; sending from app-password mailboxes). Mail broker and plugin are numbered 0.9.11 for hotfix 4 and Part A.
- **PROCURATOR-X 0.2.0 compatibility.** `master_orchestrate` is an owner-only server action, and Core's tests check X's release range and plugin files. X 0.3.0 (Preview 1) states `>=0.58.5 <0.59.0`, so it installs on 0.58.6.
- **Builders from the server console.** `sudo procurator machine add NAME 'ssh-ed25519 …' --builder` registers a PROCURATOR-X builder (the workbench box, or a Windows PC's WSL builder) from the line its installer prints. It checks the relay in builder mode (a hello is answered; a shell command and browser commands are refused), prepares `state/procurator-build`, adds one restricted line to root's `authorized_keys` (the same line `bin/setup-builder.sh --enroll` writes; no shell, no forwarding; the file is copied first and every other line is kept) and waits for the builder's first check-in. `machine list` shows builders; `machine remove NAME --builder` removes one. A browser of the same name is a separate line and is never touched. On an install outside `/opt/procurator` it stops before changing anything, because the relay looks for the build folder there. Before this, registering a builder needed `bin/setup-builder.sh --enroll` from a procurator-core checkout on a computer with root SSH to the server.

Tests: 10 new machine tests (line parity with `setup-builder.sh`, the relay's default folder, browser and builder lines kept apart, relay refusals in builder mode, add, list and remove end to end, a stale check-in, bad input and a wrong install folder changing nothing, a failed self-test registering nothing). No new tables or columns: a state folder made by 0.58.3 to 0.58.5 opens as it is.
## 0.58.5 hotfix 9 — 2026-12-21 — a health task runs on an Anthropic model instead of being refused (web 0.58.5)

From T-153 (Dec 21): the follow-up to T-152 stopped before it started: "its agent setup could not be prepared (Refused: the lead model terra is not an Anthropic model, and this task carries health data)". The chat, on GPT-6.1 Terra, started it with `model: terra`, as it had T-152. The owner's request mentioned his health details, so the task ran under Health records (right), and the model it was given was applied on top. The hard check then refused the whole task.

- **The tuner moves every role of a health task to an Anthropic model**, after the agent's defaults and after any model the task was given (`anthropic_for_health`):
  - the lead goes to the first Anthropic model the agent allows, else Sonnet;
  - helpers go to Sonnet;
  - a non-Anthropic verifier goes to the usual Opus or Sonnet check;
  - each change carries its reason ("this task carries health data, so an Anthropic model: sonnet (instead of terra)"), and the replaced choice is kept as `owner.model_replaced`.
- **The hard rule is unchanged:** a finished setup with a non-Anthropic model on a health task is still refused (`setup_problems`), and so is the model at session start (`agents.modelFor`).
- **A health task can read the owner's own mail.** It runs under Health records, which lists no mailbox and takes no research floor: web search would carry health details to a search engine, and memory is off for health. So the rerun could not have searched or read iCloud. It now gets `HEALTH_FLOOR`: the read tools of the owner's mailboxes (Gmail, iCloud, app-password mailboxes) and the document reader. Nothing in it leaves the box.

Tests: the T-153 path (agent and model hints, a non-Anthropic verifier), the chat's model on a health task, a non-health task keeping its model, and the health floor (mail and documents read, no web search, no memory, no drafts). Against the old tuner the new test fails with the T-153 error.

## 0.58.5 hotfix 8 — 2026-12-21 — records of any length, in date order, with attachment text (Google output connector 1.4.2; web 0.58.5)

From T-152 (Dec 21): the record reached 119 emails and stopped. The draft was 2,678 characters short of the old 900,000-character limit, with later emails and attachments still to go. The emails were in the order they were added, so the agent had written two "chronology correction" notes. PDF text could not go in. The agent also kept a five-email batch out: an earlier refusal had said "never", and it would not try again even after the owner allowed health details in his Drive (hotfix 7).

- **Any length.** A draft holds 6,000,000 characters. `workspace_draft_create` makes as many Google Docs as it needs, split between emails:
  - each part is at most 850,000 characters, under Google's limit of about 1,020,000;
  - each is titled "Part 1 of N", opens with which emails it holds, is read back and checked, and goes into the owner's folder;
  - each part is recorded as it is made, so a call that stops part-way is finished by calling again, and nothing is made twice.
- **Date order.** The agent's sections come first, then every email in order of its Date header, whatever order it was added in. Undated emails go last. `order: "added"` keeps the old behavior.
- **Attachment text.** `include_attachments: true` on an email copies the text of each attachment after its body:
  - the text is read by the same document reader as `mail_icloud_attachment_read` (PDF including scans, Word, Excel), using the copy already read when there is one;
  - otherwise the bytes come from the mail service, checked by sha256;
  - pictures are named; a scan still in text recognition adds nothing yet and says to call again.
- **Health details: an owner setting, not a rule.**
  - The draft tool's description says the owner's own records, health details included, may go into the owner's own Drive (`/drivehealth`), and to add again what was refused before.
  - When the owner has turned it off, the refusal names the setting. It no longer says "never".

Tests: connector 41 (date order, three emails in two parts with a failed upload resumed, attachment text with a picture and a scan, the 6,000,000 limit), label check.

## 0.58.5 hotfix 7 — 2026-12-21 — the owner's own records, health details included, may be kept in their own Drive (web 0.58.5; Google output connector 1.4.1)

From T-151 (Dec 21): the word-for-word record of the owner's attorney correspondence stopped. A batch of the owner's own emails carried health details, and every write to Google Drive with a labeled detail was refused ("never written to a third-party store"). The owner decided (Dec 21) that their own records, health details included, may be kept in their own Drive.

- **New label audience `own_drive`.** The Google output connector writes only to the owner's own Drive (the assistant's folder there, or a private folder of the owner's own; shared folders are refused by `workspace_deliver_file` and `workspace_draft_create`). It now asks the label check for `own_drive`, where health and home-presence details are allowed.
- **`/drivehealth on|off`.** On by default. `off` refuses labeled details to Drive exactly as before (setting `labels_own_drive`, owner-only).
- **Unchanged:** public, workspace and third-party `store` audiences still refuse labeled details. Mail and messages to other people still need a grant. A label check that cannot run still writes nothing.

Tests: own-Drive allowed and switched off, other audiences unchanged, the setting owner-only, the connector asking for `own_drive`, and the new command counted and documented.

## 0.58.5 hotfix 6 — 2026-12-21 — iCloud attachments read and looked at, and a word-for-word record of emails in one Google Doc (web 0.58.5; Google output connector 1.4.0; mail broker)

From T-150 (Dec 21): a privileged record of the owner's iCloud correspondence stopped and asked for "a private iCloud-to-document export and attachment-reading route". Two PDFs had returned "Bad document key", and there was no way to put the emails into a doc: one email alone held 65,365 characters, and a new doc took 60,000 characters retyped by the model in one call.

- **iCloud and IMAP attachments are read.** The server's document reader accepted only `drive:`, `gmail:` and `file:` keys. The plugin has sent `icloud:` and `imap:` keys since 0.57.4, so every iCloud, Yahoo, AOL or app-password Gmail attachment failed with "Bad document key". The plugin's test used a fake server and never saw it; a server test now reads both keys through the real reader.
- **Pictures in email are looked at.** `document_look` takes an iCloud or IMAP attachment (`source`, `uid`, `uidvalidity`, `folder_id`, `index`, and `mailbox` for IMAP), fetched read-only and checked by sha256. PNG, JPEG, GIF and WebP go to the vision model with a question. A picture read as a document answers `status: picture` with how to look at it; a very small one is named as a likely logo or signature image. HEIC (iPhone camera format) and pictures over 4.5 MB are refused with what to do: the server has no image converter.
- **Long documents and word-for-word email records.** Two new Google Docs tools:
  - `workspace_draft_add` builds a document on the server in parts that last across work sessions: the agent's own sections, and up to 6 emails a call whose whole text the server copies from the mail service (iCloud, or an app-password mailbox).
    - Each email gets a numbered heading and From, To, Cc, Date, Subject, attachment names and its source.
    - A retry adds nothing twice, and an email already in the draft is skipped.
    - Labeled text is refused in pieces the label check takes whole.
    - A read that fails, or that does not add up to the message's length, adds nothing.
  - `workspace_draft_create` makes the Google Doc (up to 900,000 characters), reads it back, and checks every part in order. A part it cannot find is reported, not hidden. It can file the doc straight into a private folder of the owner's own, with the same checks as `workspace_deliver_file`.
  - The 60,000-character refusal now points to them. gog gets 3 minutes and a 16 MB buffer for these two calls; the 1 MB buffer had failed any doc read back over about 500,000 characters.
- **Whole address lines.** A message read in full (`mail_icloud_read`, `mail_imap_read`) now carries Cc and the whole From and To lines. They had been cut at 250 characters, and Cc was missing.

Tests:
- Google output connector: 3 new tests (one email of 65,365 characters in four pages, an IMAP email, retries, the label check, filing, read-back, every refusal).
- Document reader and look: 4 server tests.
- Plugin: 1 test.
- Reader: 1 test.

Deploy with both scripts (web, then mail).

## Mail release Part A — 2026-12-21 — reply and forward in the same thread, any file from a received email, sending from every connected mailbox (mail broker; web 0.58.5 hotfix 5)

The server half of the mail release the owner asked for on Dec 21. The browser half (Outlook and webmail attachments and compose) is Part B, planned in `claude/PROCURATOR_MAIL_RELEASE_PART_B_BUILD_PLAN_2026-12-21.md`.

- **Reply, reply-all and forward.** `mail_create_draft` takes `mode` (reply, reply_all, forward) and `source` (the account and message id of the email being answered). A reply quotes the original under "On DATE, NAME wrote:" and is sent with In-Reply-To and References, so it lands in the same conversation; on Gmail it also carries the thread id, checked first with a dry run. A forward puts the original inline under "Forwarded message" and carries its attachments; a long original also goes along whole as `Original message.eml`. The review shows "Reply to … (same thread)" or "Forward of …" on its first line.
- **Any file from a received email.** `mail_attachment_to_media` copies an attachment from a Gmail, iCloud or IMAP email into the media store (checked by sha256), so a draft can attach it.
- **More file types.** Email attaches Word, Excel, PowerPoint (new and old formats), RTF, ZIP, plain text, CSV, calendar (.ics) and saved email (.eml) files, besides images, video and PDF. Text types must be UTF-8.
- **Sending from app-password mailboxes.** A Gmail, Yahoo or AOL mailbox connected with an app password (`imap:NAME`) sends through its own SMTP server; Yahoo and AOL get a copy filed in Sent. Bcc is never in the copy.
- Every send keeps the exact-content review and `/mailsend` with the hash; attachments are checked again by sha256 at send.

Tests: 8 reply and forward tests, 3 SMTP tests, contract, Gmail API and document-reader additions. Deploy with both deploy scripts (web first, then mail).

## 0.58.5 hotfix 5 — 2026-12-21 — a long task no longer runs out of notes (web 0.58.5)

From T-148 (Dec 21): a task cataloguing about 60 HOA emails from Outlook saved one note per email and, at note 60, `work_note` answered that the task's notes were full (60,000 characters) and told it to finish with what it had. It stopped before half the searches and before the Google Doc.

- **Room for big catalogues.** A task's notes hold 400,000 characters and 1,500 notes. Notes are stored with the task; a work session still sees only the newest ones in full (40,000 characters), so a bigger store does not make each session dearer.
- **Older notes can be read back.** New engine tool `work_notes_read` (lead and helper agents; risk read): the task's own notes in full, in pages of 15,000 characters, from a note number or matching words. Notes beyond the session's 40,000 characters show their number and "work_notes_read from=N", and the session is told to read them before writing the deliverable. They used to say "see /job", which only the owner can do.
- **If the limit is ever reached,** the agent is told to write the deliverable from its notes and say what is left, not to finish with what it has.
- **A follow-up reads the earlier task's notes.** A task that continues another ("continue T-148") was told to read the earlier notes with `work_get`, which exists only in the chat, so it saw their headings only. It now reads them in full with `work_notes_read task=T-148`: only the task it continues, never a task that handled health records.

Tests: 1 new engine test (150 notes past the old limit, paged and searched read-back, a follow-up reading the task it continues and no other, the new limit message).

## 0.58.5 hotfix 4 — 2026-12-21 — an email is read in full (mail broker; web 0.58.5)

From T-147 (Dec 21): a Correspondence task asked for a verbatim record of the owner's attorney emails could not produce one. Reading one message fetched only its first 128 KB, cut the text at 20,000 characters, shrank it further without saying so when it carried many non-ASCII characters, and labelled every read `excerpt_only`, even a short message read in full.

- **The whole message.** `mail_icloud_read` and `mail_imap_read` (Gmail, Yahoo, AOL) fetch the whole email up to 8 MB; anything bigger is attachments, which keep their own reader. Read-only as before (BODY.PEEK).
- **The whole text, in pages.** The text comes in pages of 20,000 characters with `body_offset`, `body_chars` and `next_offset`; the tools take `offset` to continue. A page shrunk to fit the answer moves `next_offset` back instead of dropping text.
- **Honest labels.** `body_complete` is true only when the whole message was fetched and its text has been returned to the end; `excerpt_only` is its opposite, and `how_to_continue` says what to do.

- **Folders with nothing in them no longer fail.** When nothing matches, iCloud sends no search line and Python's imaplib answers `[None]`. The reader took that for a broken answer, so every search of a folder without a match (Archive and Junk, searched for the attorneys) and every listing of an empty folder failed with "invalid or oversized UID search" (11 times in the mail log on Dec 21). No line now means no messages, and an answer split over several lines is read as one.

Tests: 8 new reader tests, 2 new broker tests, one corrected (a short message read in full is no longer an excerpt). Deploy with the mail deploy script.

## 0.58.5 hotfix 3 — 2026-12-21 — every agent can read every research source (web 0.58.5)

From T-146 (Dec 21): a Document analyst task asked to catalog emails in Outlook on the Mac stopped at once, because Document analyst had no browser tools, so no Outlook reader. The owner could not fix it: a shipped agent's connectors are not among the settings, and `/job … tools full` only unlocks what the agent lists. The same gap had been closed for Correspondence alone on Nov 30 (T-42/T-43); Document analyst also had no web search or page reading.

- **A research floor.** Every task's lead and helpers now get the read tools of the research sources, whatever their agent lists: web search and page reading, Outlook and the home and cloud browsers (open, read, look; no clicks or form steps), Drive and documents, Gmail, iCloud and IMAP mail, calendar, contacts, the library, matters, memory, places, the NPI registry and call transcripts.
- **What it does not change.** Nothing that drafts, writes, sends, books, calls or pays is added; those stay with the agents that list them. An explicit "off" in an agent stays off. Health tasks, the verifier and the heavy-research collector get no floor. A tool the owner removed (`remove_tools`) stays removed.
- The agent page (`agent_get`) and its tool count show what a task under the agent gets. The manual's work topic says it in one line.

Tools per agent (lead): Document analyst 43 → 90, Coding 51 → 95, Phone call 61 → 108, Correspondence 82 → 107, Medical 64 → 89, Financial analysis 71 → 97, Browser workflow 106 → 125, General 102 → 110, Legal 100 → 109, Deep research 91 → 99; Health records and the verifier unchanged. Tests: 6 new agent tests.

## 0.58.5 hotfix 1 — 2026-12-21 — correct a long Google Doc in place, and file it in your own folder (Google output connector 1.3.0; web stays 0.58.5)

From five tasks in a row on one request (Dec 21): compile a transcript of about 57,000 characters into a Google Doc and save it in a named Drive folder. Each task ended with the draft uncorrected and in the assistant's folder, because the only way to change a doc was to retype all of it, and no file could leave the workspace. Unit tests pass; none of it has run live yet.

- **Corrections in place: `workspace_edit_document`.** The assistant sends exact find-and-replace edits (the text as it stands, the new text, how many times it appears) and the server applies them to the doc itself. The doc keeps its link and formatting, and its length does not matter, because its text never passes back through the model. If any text or count does not match the doc, nothing is changed and the reply says what the doc has. A copy of the doc as it was goes to "Earlier versions" before the first change, and the result is read back and compared.
- **A copy by Google: `workspace_copy_document`.** A Google Doc is copied into the assistant's folder under a new name: a final version started from a draft, or a working copy of a doc of yours. The source is never changed.
- **Into your own folder: `workspace_deliver_file`.** A finished file moves from the assistant's folder into a folder of your own Drive that you name. The folder must be yours and private: one shared with other people, a shared drive or a shortcut is refused, since filing there would share the file. The assistant can still correct a doc it filed this way; it creates, changes and deletes nothing else outside its folder.
- **The older tools keep their boundary.** Create, revise, new folder and move still work only inside the assistant's folder. The pinned gog 0.47.1 is unchanged; the connector now also allows its `drive copy` and `docs find-replace` commands, by exact name.
- The capability line, the verifier's "put the correction in the document" step and the manual's work topic name the new tools.

Tests: 15 new connector tests (31 in `integrations/google-output`). No new tables, columns or settings; the connector keeps one small record per filed document beside its request records.

**Hotfix 2 (same day):** the first live run corrected the transcript in place, then refused the owner's private case folder. gog prints Drive's answers from Go structs that leave out every yes/no field that is false, so a private folder carries no `shared` field at all, and the check wanted `shared: false` spelled out. A folder now counts as private when Drive says the owner owns it and does not say it is shared; without `ownedByMe` true nothing is assumed. The refusal now says which of the two failed. 2 new tests (33), and the test fake now prints answers the way gog does.

## 0.58.5 — 2026-12-19 — read-only tasks that keep their own rules, a locked Mac that says so (web 0.58.5; browser worker unchanged at 1.9.0)

Fixes from read-only and errand runs on 0.58.4. Unit tests pass; none of it has run live yet.

- **A1: rules about how the work is done are checked against what the task did.** "Read only", "stay on example.gov", "start at this address" and "no sign-in" are no longer treated as things the answer's page must show. The task's own log decides: the pages it read since it started (not pages that browser read for an earlier task, or while another task held it), its final steps, and its sign-ins (a vault sign-in counts only against "no sign-in" or "no account"; "read only" allows signing in). When only such rules were left and the log confirms them, a "partial" answer is kept as found, and the assistant is told to say so.
- **A4: "Unknown browser task" for a browser ID or a made-up name.** A browser ID with one open task of your conversation now reaches that task, and later calls use the task's own ID. A browser with no task says to prepare one; a browser with a task waiting to start says to use the ID that preparing returned. Another conversation's task or browser is never used or named.
- **A5: "Unsupported text or length" names the field, its limit and the length sent.** Line breaks are allowed in a read-only answer and its requirement notes. Everywhere else they stay refused, above all in values typed into a page, where a line break could act as Enter. Control and text-direction characters stay refused everywhere.
- **A3: no review cards in read-only tasks.** A search box with its Enter or Search button is one step; any other click, key or address goes on its own. A review request for a step the server allows is answered "no review needed", with no card. A step it refuses stays refused. Errands keep their cards and their rule.
- **A8: a button's words alone never make it a search.** A "Search" button that sends an order form (a quantity filled in, a cart or order field, or an address such as /cart/add) was treated as a search. It is now a final step: refused in a read-only task, reviewed in an errand. Site searches, filter forms and whole-page forms with a search box still run.
- **A2: a locked Mac no longer fails silently.** When the Mac reads pages but its clicks and pictures fail twice in a row, the task pauses and you get one message. Unlock it and say continue, or stop the task and have it started again on the PC or in the cloud browser when the message offers that. Neither the routine-step worker nor the chat keeps stepping meanwhile. A read-only task on a public page may move to the cloud browser by itself, never a signed-in, health or home-only site; its answer names both browsers. A Mac is recognised by the system its worker reports, whatever the machine is named.
- **A6: dates and counts in read-only searches.** A search or filter form takes a date, a number of guests or rooms, a price range or a page size the assistant chose, as on a campground's search calendar. A booking form does not. A number never goes into a card, code, SSN, phone, account, member, ID or PIN box, and a date never goes into a birth-date box unless it is one you gave. Your own ZIP code still goes into a ZIP box.

Tests: 109 new server tests and 8 new plugin tests. Server suite 2,372 tests (14 skipped on a machine without the add-on, the example packet or PDF tools); plugin suite 839 tests (825 pass, 10 skipped, 4 todo). Upgrading state from 0.58.3 and 0.58.4 needs no change: no new tables or columns.

## 0.58.4 — 2026-12-19 — fixes from a 40-task live browsing run (web 0.58.4; browser worker unchanged at 1.9.0)

From a run of 40 live tasks on 0.58.3 (15 passed by hand). Automated tests pass; a rerun on 0.58.4 confirmed the first three items live.

- **Read-only tasks start by themselves on every browser.** A read-only (research) task no longer waits for a start card on a home computer, a cloud browser or a test profile. Every change is still refused on the server. `/cards all` keeps the start card.
- **A late answer is still taken.** A read-only task whose browser closed, or whose time ran out, accepts its answer for 10 minutes, checked against the pages it read. Not on health portals; not across a restart.
- **A button is never a protected field.** A button or link whose words name a card or a password (a store-card promotion beside "Add to bag") no longer holds every other button on the page. Real card, password and code boxes are protected as before.
- **Your own email on forms.** On a sign-up, newsletter or contact form you asked for, the assistant types your saved form email (never a made-up address) with the send button in the same review. The card shows it masked, such as `o…r@example.com`.
- **Web test reports.** A "blocked by the site" label ignores sentences that say no block appeared, and the assistant's own refusals. The judge grades the result on the site, not the assistant's bookkeeping.

## 0.58.3 — 2026-12-16 — fewer approval cards, a cheaper chat, heavy research on your own plan (web 0.58.3, browser worker 1.9.0)

This entry covers 0.57.6 to 0.58.3 as released on the maintainer's box. Items marked "not run live" have passed their automated tests only.

**Fewer approval cards on routine errands (0.58.3; not run live).** One day of ordinary errands on the maintainer's box (a practice quiz, a profile on a job site, a résumé upload) sent 62 approval cards. On an errand with no price, no booking and no sign-up, the one task card now also covers:
- saving your own edits on that site (Save, Save and close, Update, Create), when the form holds no price, password, payment field or ticked agreement, and no contact or bank field the task changed;
- ordinary tick boxes in the form being edited, and closing an editor without saving;
- one repeated low-stakes step the card names with a count (a practice-quiz answer, "up to 18 times");
- uploading the files the card names, and typing a web or e-mail address found word for word in a file you gave for the errand.

The card says all of this in plain words. You get one line that follows those steps (edited in place) and a list when the task ends.

**Still a card every time,** checked before any of the above: money, agreements and terms, sign-in, e-mail, phone, address and bank details, anything sent to a person or an organization (applications, claims, messages), deleting (the site's own "Are you sure?" within 3 minutes on the same page is part of that card), who can see something, files the card does not name, and every step on a health, bank, payment or government site.

Also in 0.58.3:
- A read-only task in your own browser starts by itself with a notice. The same errand continued within a day, with nothing new in its scope, needs no new card.
- A menu or a "More details" button is navigation, not a commitment.
- A Save pressed again with different entries is a different save. The same entries again are still a second press, and a third press of one button is never made.
- `/cards` shows the setting, and `/cards all` brings every card back. "Show me each answer" in a request does the same for that one errand.

Replayed against the 62 cards of that day, the rules leave 15. The day's steps are the fixtures of `integrations/web/test_0583_cards.py`.

**Token guardrails (0.58.1, 0.58.2; not measured over a full day yet).**
- **Limits on one reply.** After 12 model calls or $0.30 a reply stops using tools and answers with what is done. At 24 calls or $0.60 it is stopped and you are told. `/budget` shows and sets them.
- **Browser steps from the chat go to the cheaper step worker.** The chat's third step in a row on an errand goes there, and so does a task that starts without `/webtask`.
- **Effort.** Background tasks run at medium effort at most, unless the request says "research this".
- **Prompt cache.** Claude models keep a 5-minute prompt cache, where background tasks were paying for the 1-hour one. `/meter cache` shows what each model and each kind of work reads from the cache, writes to it, or sends uncached.
- **Activity in code.** The activity log is written by the server, not by a model turn.
- **Optional Haiku chat.** `bin/chat-default-config-update.py` puts the chat on Claude Haiku 5.5 at medium effort, with Terra as its fallback; `/ai NAME` changes it back.

**Heavy research waits for you (0.58.0; not run live).** Research likely to cost $2 or more on the API stops before any model runs, as a task waiting for you, with three answers:
- `/handover prep ID` gathers your records into one Markdown pack for your own ChatGPT, Claude or Codex plan. The collector runs on the cheapest model, at most $0.40.
- `/job ID run` runs it here on the API.
- `/jobcancel ID` drops it; nothing was spent.

When the work comes back, PROCURATOR checks in code that every citation exists in the pack and every quoted passage is in its record. A finish run (at most $0.75, on a mid-tier model of the other family) then writes your answer. `/heavy` sets the limit ($0.50 to $25). See `/manual heavy`.

**Handover to your phone (0.57.10).** `/handover send ID` posts a Handover pack into the chat as one Markdown file (or a `zip`), to share into ChatGPT or Claude on a phone. `/handover brief ID` gives its handoff note and the outside work as text.

**Long errands and the browser (0.57.6 to 0.58.2).**
- **Long errands keep going (0.57.8, 0.57.9).** An approved errand runs on one approval: the step worker works in rounds until the list is done, a card is due, or the steps on the card are used. A run that goes quiet for 15 minutes is reported once. `/jobs` says where an approved browser task stands.
- **Shopping errands (0.57.9).** Each product is opened by its link and added on its own page, and the cart is checked once at the end. No site is put on the narrow layout automatically.
- **Step timings (0.57.9).** `bin/web-task-report.sh ID` shows the seconds of each step and page read.
- **Saved logins on every computer (0.57.7, worker 1.8.2).** A saved login works on every paired computer; one saved before a computer was paired is sealed for it by a computer that has it. List errands can run to 300 steps. The computer you name beats a `/weblane` pin.
- **Tasks waiting for you close (0.57.6).** They close when a follow-up delivered, when their approved browser task finishes, or when you close them (`/jobcancel ID`, `/jobcancel waiting`, the dashboard's **Close**).
- **Borrowing an idle browser (0.58.2).** A task waiting for a computer's browser borrows it in a new tab when nothing has used it for 5 minutes, and gives it back.
- **One errand no longer cancels another (0.58.2).** Approving a task pauses another errand's task on the same browser, by name, and `/webcontinue` resumes it.
- **Clearer cards (0.58.2).** Cards name the choices a page keeps as codes and mark the fields the task changed. An errand that cannot spend money says "Money: none".
- **Matters (0.58.0, 0.58.2).** A task finds its matter from a name inside the matter's own words, and `/job ID matter NAME` links one afterwards. Words such as "onboarding" or "profile" never pick a matter.

**"Sign in with Google" in the vault, and the owner's Chrome mode (browser worker 1.9.0; not run live).**
- **The Google login.** `browser_worker.py vault-google add NAME SIGN-IN-ADDRESS --account EMAIL`, typed at the computer, saves a login that presses the site's own Google button and, on Google's own address only, the saved account's tile. Nothing is typed and no secret is stored.
- **Google's other screens are yours.** Every other Google screen (verify it's you, a passkey, consent, a missing account) stops with a named result and nothing pressed.
- **The owner's Chrome mode.** `owner-chrome on PROFILE`, typed at the computer, lets one worker profile keep Chrome's sign-in and password manager. It is off by default, and no server job can turn it on.

**Documentation.** The user guide gains the **Heavy research** topic. The engineering guide is updated for task grants, the step worker and the token guardrails, and Sign in with Google.

## 0.57.5 — 2026-12-12 — setup without a terminal, a Windows installer, Haiku in the chat (web 0.57.5, browser worker 1.8.1)

- **Download the installers (tested; the Windows installer has not yet run on a real PC).** `PROCURATOR-for-Mac.pkg` and `PROCURATOR-for-Windows.cmd` are attached to each release by the new `release` workflow ([docs/setup/downloads.md](docs/setup/downloads.md)). The Windows file is one double-click: it installs WSL and Ubuntu 24.04 when the PC has none (one administrator prompt, maybe a restart), prepares Ubuntu as root (`install-procurator-browser-wsl.sh --prepare-root`), makes a passwordless, non-administrator user when Ubuntu has none, then runs the PC installer with the join prompt. Both are unsigned previews.
- **Settings › API keys.** OpenAI, Gemini, Browserbase, Google Places, Finnhub, YouTube, Duffel, Travelpayouts, SimpleFIN and CourtListener keys are entered on the dashboard with a passkey sign-in, checked with the provider where that is free, saved where the part that uses them reads them, and never shown again. OpenAI and Gemini also go into the gateway's environment through the root setup applier; a **Restart the assistant** button follows (refused during a phone call; it runs on its own so the page answers at once). The `set-web-key.sh`, `set-api-key.sh`, `connect-browserbase.py` and `connect-openai-voice.py` scripts still work.
- **Settings › Your details for forms.** Owner facts (phone, address, date of birth, insurance IDs) are saved on the dashboard; the assistant still sees only their names.
- **The Vault page starts the work on the computer.** **Import on …** and **Pair** ask the computer (worker 1.8.1, vault jobs `import_open` and `pair_open`) to open a page in its own browser: choose the export file (or one found in Downloads), tick the logins, compare the code; the Vault page waits and shows the approval. Under WSL these pages listen on Ubuntu's own address, because the shared-PC setting of 1.7.28 had made `localhost` unreachable from Windows.
- **Phone page.** Shows whether the voice key is saved, and turns text messages on and off (10DLC or toll-free registration).
- **`/ai haiku`.** Claude Haiku 5.5 joins the chat models ($0.10 / $0.50 per million tokens; 5x for a call whose prompt is over 100K tokens, which the meter prices), with Sonnet as its backup; missions, packets and the Composer take it too.
- **Installers run again skip the join.** A Mac or PC that already reaches its server is not asked for a join line (a second join would have added it twice).
- **Messages that named a terminal script** now point to Settings › API keys or Your details for forms.
- Not in this release: turning on phone calls for the first time on a new server, a test-call button, and an update button; they follow.
- **Documentation (Dec 12, after the tag).** The install guide, the setup guide and the site are rewritten around the installers and the Setup guide; the engineering guide gains Routines, Handover, research reuse, the join code, the root setup applier and the dashboard API's setup, key and phone endpoints; the known-gaps page lists what 0.57 added; `/manual links` and the Links page give the real public addresses (they showed an example host); connector setup notes point to Settings › API keys. The landing page lives at procurator.primaris-research.org.

## 0.57.4 — 2026-12-11 — the Install Manager (web 0.57.4, browser worker 1.8.0)

- **Setup guide (`/setup`, `sudo procurator doctor`, the dashboard's Setup page).** Fifteen ordered modules (server, model key, Telegram, passkey, about you, a computer, the vault, passwords, email, Google, phone, voicemail, cloud browser, AI apps, household), each with its state, the next step and a live test where one exists.
- **A computer joins with a code.** Machines › Add a computer makes a join line (15 minutes, once); the computer's installer takes it, both screens show one pairing code, and one approval adds the computer's browser key and pairs its vault. The Mac package (`integrations/browser-worker/macpkg`) brings its own Node.js and Python.
- **Passwords into the vault from an export** (Chrome, Apple Passwords, Firefox, 1Password, Bitwarden, LastPass, Dashlane, Proton Pass, NordPass, Keeper, KeePassXC): read on the computer only, sealed there for every paired computer after one passkey approval; banks and payment sites are skipped. Logins can be copied to a computer paired later.
- **Email.** Gmail, Yahoo and AOL mailboxes read by app password (`mail_imap_*`); **Test read** and **Test send** on each account card; Gmail sent through Google sign-in when outgoing mail ports are blocked; a default sending account.
- **Phone page.** Connect your Twilio account, choose or buy a number (the price is checked again and bound to your passkey approval), point it at the server after checking that the phone service answers, and your carrier's code to forward missed calls (Verizon, T-Mobile, others).
- **Shared Google sign-in** through an optional relay (`integrations/oauth-relay`), so a new server needs no Google Cloud project of its own.
- Not run live outside the developer's box.

## 0.57.3 — 2026-12-11 — Routines, Handover, research that builds on itself, cheaper legal research, site confirmation boxes (web 0.57.3, browser worker 1.7.30, driver 0.47.1)

This entry covers 0.56.3 to 0.57.3 as released on the maintainer's box; 0.57.0's install and passkey work is listed below. None of it has run on a box other than the maintainer's, and the items marked "not run live" have passed their automated and lab tests only.

- **Routines (0.57.0; not run live).** A low-stakes step you approve three times, unchanged, in one clean run on a website you listed can be saved as a routine on the dashboard (Dashboard › Routines, passkey bound to that exact change). Level 1 starts each run with one card; level 2 needs none. Before every press eight checks run (same website, kind of page, control and fields; nothing on the never-list; a clean page; inside its limits; in a browser you use; the assistant not unsure); one failure gives an ordinary card. Two failed checks, a page error, a bot check or a declined card stop the run. Limits: 40 presses a run, 5 runs a day, 30 days. Money, messages to people, sign-ins, deleting, account settings, uploads, signatures, filings and timesheets are never routines, and bank, health, government, mail, payroll and school-record sites cannot be listed. `/routines` and `/routine NAME` in Telegram look and tighten only. Off by default.
- **Handover (0.57.2, 0.57.3; not run live).** `/handover T-12 claude|chatgpt|codex`, `/handover matter NAME`, `/handover chat today` make a pack (findings, the research trail, sources and the text PROCURATOR kept, notes, the report, the verifier's notes) that Claude, ChatGPT or Codex open through the remote connector (`handover_list`, `handover_open`, `handover_read`, `tasks_list`, `task_get`, `memory_overview`, `research_search`). A running task pauses at its next session. Their work comes back with `handover_return` or `/handover return`, is kept as outside work, joins the matter's research as "outside, not yet checked" and never overwrites a settled answer; `/handover back ID` continues with it and checks it against the sources. Per-app permissions; widening needs a passkey session. The dashboard has a Handover page with a zip download. Health tasks never leave. Off by default.
- **Research that does not repeat itself (0.57.2, 0.57.3).** Every search and page read goes into a research trail (400 days). A matter's research ledger holds settled answers, open questions and dead ends; a search on a settled question returns the ledger entry instead, a tried dead end is refused, and a fourth search on one question in a task waits for a note. The gateway's own `web_search` is now denied and replaced by `search_web`, which runs behind the same guard. Follow-ups continue the last task on the matter with its findings; a short question is answered in chat from the ledger. `/research` shows searches run and avoided and spend by matter.
- **Sources by citation (0.57.2, 0.57.3).** `cite_fetch` reads a case by its reporter citation or name (CourtListener, free key: `bin/set-web-key.sh courtlistener`), a CFR section (eCFR) or a U.S. Code section, and keeps each for 180 days. A statute, rule or bill page PROCURATOR read itself is kept by its citation too; pages reached from a Google card and health text are never kept.
- **Legal research: cheaper and better checked (0.56.4, 0.57.3).** The Legal agent leads on Sonnet (budget $6); drafts of a filing, complaint, demand or claim, or a request for depth, run on Opus. The verifier is the other provider's mid-tier model, skips claims the ledger already settled, returns exact `REPLACE` corrections that are applied in code when the rounds run out, and re-reads only what changed. A follow-up question runs light (no helpers, a third of the budget, at least $3) and keeps the earlier task's agent. High-stakes tasks get two verifier rounds; a blank must be searched for before it stays; `document_look` reads one page of a PDF or picture.
- **When a provider runs out of credit (0.57.3; not run live).** The gateway's billing wording is recognised at the first error; a task with no other provider waits for credit (8 tries, every 15.5 minutes) instead of running empty sessions; Gemini closes the fallback lists when its key is on the gateway.
- **Site confirmation boxes (driver 0.47.0, worker 1.7.29; not run live).** A site's own "Are you sure?" (confirm, prompt, "Leave site?") is answered OK once, only on a step you approved as final or commit, and never when it names deleting, cancelling, paying or an amount; otherwise Cancel, and every box is reported. The worker watches each browser, so a box left open is named at once instead of a minute's time-out. An unconfirmed final press is read again every 2 minutes for 2 hours; when the page confirms it, the task closes as done with the reference.
- **Documents and long text (0.56.6, driver 0.47.1).** A form entry takes up to 50,000 characters with its paragraphs; its card shows length, start, end and a fingerprint, and the full text arrives as a file first. A file the site downloads is read in the same step (PDF, text, CSV, JSON, HTML) and a copy is kept in that computer's Downloads. View, Open, Download and Print of a document run in read-only errands.
- **Fewer approvals for reading (0.57.3).** Your approval of a read-only errand covers the next read-only errands on the same website, browser and saved login for 4 hours. Vault sign-ins still ask for Face ID each time.
- **Pictures (0.57.0).** `web_look` in figure mode reads the picture file at its own size.
- **Vault (0.57.3).** A saved login is found by the login page's domain and its short name; a sign-in fallback checks the vault first and names the machine the site is pinned to.
- **Self-knowledge (0.56.5).** The assistant knows its version and gives the dashboard address and the documentation links (`/manual links`).

## 0.57.0 — 2026-12-05/09 — a first install that needs no command typed by hand, the first passkey on the right device, voicemail, browser-task fixes, a Windows PC two people share, a smoother drafting workflow

- **A fresh install runs to its setup link (Dec 9; tested, not proven).** The three faults of the first member install are fixed. (1) `compose.private.yaml` no longer makes `PROCURATOR_OWNER_ID` (or the public address) mandatory: a new box has no owner until the setup page pairs one, and the gateway used to refuse its configuration over it. (2) The installer runs inside one function called on its last line, with `/dev/null` as every step's input, so `curl … | sudo bash` can no longer lose the rest of the script to a step that reads its input, and a download cut off half way runs nothing; the gateway configuration and the setup applier also read nothing. (3) `bin/setup-builder.sh --enroll-browser` needs only the relay, not PROCURATOR-X's worker. A fresh-install gate (`bin/install-gate.sh`, the `install-gate` workflow) now runs the whole installer, piped, on a new Ubuntu 24.04 machine on every push; it has not had its first run.
- **Upgrading over the hand fix.** A server that carries the `sed` edit 0.56.1 needed upgrades cleanly: the installer recognises that edit, keeps the edited file beside the release's (`compose.private.yaml.edited-DATE`) and goes on. Any other hand-edited file the update also changes stops the upgrade before anything is changed, with the file named and the commands to keep a copy.
- **`sudo procurator …` on the server's console.** `passkey-link` (a one-time passkey link with a QR code; it never prints a link to the example address), `setup-link`, `machine add NAME 'KEY'` / `list` / `remove` (registers a home computer with the line its installer prints: no other computer, no SSH, and it works on a server that has no login key at all), `status`, `version`. The browser installers print the `machine add` line first.
- **The first passkey, on the right device.** The setup page has a step 4, **Your passkey**: it makes the one-time link itself, as a button and as a code to scan, and says to create the passkey on the phone you will sign in with. It works only after setup completes, only while the box has no passkey, inside the setup link's two-hour grace window, at most five times. A new passkey link retires an unused earlier one. The enroll page carries the same instruction and its own code.
- **A passkey on the wrong device is explained, not guessed at.** The sign-in page names the passkeys on file (name and date, never an id) and has a short help section: on an iPhone a passkey saved in Chrome is invisible until Chrome is turned on under Settings › General › AutoFill & Passwords; one made on a computer is added to the phone from that computer's Add a passkey. When a device has created a passkey and the server then refuses it (the link ran out meanwhile), the page says the device kept a passkey that will not sign in here, asks the password manager to drop it (WebAuthn signal API, where the browser has it) and says how to start again. Recovery codes get a **Download as a file** button and a line against screenshots and chats. Settings says that a new passkey needs each home computer paired again.
- **QR codes without a dependency.** `integrations/web/qr.py`: byte mode, level L, versions 1 to 13, standard library only, checked module for module against an independent encoder.
- **A provider out of credit (Dec 7; not proven).** When Anthropic or OpenAI refuses requests for the account, the first refusal ends the retries: you get one message, tasks go on with a model of another provider where one is set up, a check by a same-family model is labelled, health tasks wait, and a task that cannot go on stops at once with the reason and keeps its notes. `/ai` gives a Claude model a second fallback on OpenAI when that key is set; `bin/agent-models-config-update.py` does it for a box already set up.
- **Matters.** `/matter NAME folder LINK-OR-NAME` records where a matter's documents are. The chat reads the matter's fact sheet and folder before asking you for a document, and a letter, memo, demand, notice or appeal for a matter runs as a task under the matter's agent, which first looks for earlier letters to the same party.
- **Open browsers.** One left open is said once, not appended to other answers, and the morning brief lists a browser open since the day before. A task that meets your open browser says what it could not check.
- **Mail.** A refused iCloud search names what iCloud answered and is retried once as a text search. After saving a draft the assistant shows its addresses and subject; a new version of a draft cancels the earlier one and moves its unchanged copy from Drafts to Trash. A draft holds only what was asked for.
- **Voice.** The missed-call digest shows each call's length; the plugin's own summary sessions get their report instructions. An incoming call now brings one voicemail message (or one line in the evening list), not a second "Voice call … End reason" report from the gateway: `bin/voice-config-update.py` removes `reports.inboundSessionKey` (approved calls are outbound and are still reported); deploy check A03f warns while it is set.
- **The check always runs, on the right model (Dec 6; not proven).** A task's verifier is a model from another family. When the task runs on a GPT model, Claude Opus checks high-stakes work and Claude Sonnet the rest; a model the server refuses falls back to the other, and a result that could not be checked opens with `UNVERIFIED` and the reason. `bin/agent-models-config-update.py` puts Opus and Sonnet on the gateway's model list (run it once on a box set up before 0.56.3; the installer does it); deploy check A03e warns when one is missing.
- **Fewer, clearer task messages.** A task still at work after 20 seconds sends two lines (title; agent · model · verifier · budget · `/job` link), with a `Note:` line only when you might act on it. The result opens with one line: what ran, who checked it, cost and time. A routed task's start is the chat's one-line reply; the `here:` hint comes once a day. The reasons, matter, memory and change commands are in `/job`. A task's request for a tool or another agent rides in its result when the task ends within a minute; one for a tool that does not exist says so, without `/job … tools full`.
- **Rewrites stay in chat.** The routing step reads everything the assistant said since your last message (it read only the last line), and a short request to reword, reframe, shorten or add to that text stays in chat by rule.
- **Browsers.** An agent that can open a browser can close one, and only one its task opened. A task that stops to ask you something closes its browsers; it keeps them only for a sign-in or an approval.
- **Google Docs.** The title is the doc's name and is no longer written above your text (`title_in_body` when you want a heading). A doc the assistant made can be revised: a new, verified version in the same folder, the earlier one moved to "Earlier versions"; nothing is deleted and no new Google permission is needed.
- **Email.** With no subject given, the assistant writes one and you approve it in the review card; it no longer repeats or points to the card after sending it.
- **Correspondence agent.** Its drafts are checked at medium and high stakes; an added statement is worked into the text; an address by role at your organization is looked up in your own mail and work directory before the web, each marked verified or unverified.
- **Voicemail for your cell (voice 0.9.0; not proven).** Your carrier forwards the calls you don't pick up to the assistant's line; it answers as your voicemail (a greeting with your name and pronoun from `config/owner.json`, English or Spanish, only the questions that are missing) and sends you one `VOICEMAIL` message per message left: who, the message, where to call back, URGENT when the caller says so, and what was said. Hang-ups and robocalls come as one evening list. `/voicemail`, and the assistant can read a voicemail when you ask. A call wraps up at 2½ minutes and ends at 3½; the call bridge refuses the assistant's own call forwarded back, speaks a line over the day's limit (20 calls, 6 a caller) and two calls can run at once. Setup: [docs/setup/voicemail.md](docs/setup/voicemail.md).
- **Calls.** Nothing more is said to a call screener after one sentence; a screened call that ends at voicemail no longer reads as "reached a person".
- **Browser tasks.** A background task's result is sent once, after its verifier has read it ("checking the answer" meanwhile). Replies inside a task are charged to it again. A failed Google search says why, once. Disconnect, Deactivate, Suspend, Downgrade, Discontinue, Terminate, Turn off and Port out need the same card as Cancel. A message sent on a billing page is no longer treated as a purchase. A task waiting for a busy browser tells you who has it. `/webshot` names the site in the picture. `library_read` of a photo of a document returns a full reading (OCR and a vision read, `[unreadable]` instead of a guess).
- **Reminders.** A reply that says a reminder was set, when none was, is set for real or you are told; `/remind 7pm TEXT`, `in 30m TEXT`, `list`, `cancel N`.
- **Commands.** Several slash commands in one message run one by one.
- **A Windows PC two people use (worker 1.7.28; not proven on a real PC).** One scheduled task per Windows account, and `localhostForwarding=false` so one account cannot reach the other's browser; `check` tests it. See [docs/setup/shared-windows-pc.md](docs/setup/shared-windows-pc.md).

## Unreleased — voice 0.8.4 — 2026-11-10 — the assistant can read every call it made

- **Listen-in calls are readable.** A listen-in call rings the owner's cell, so the provider's record is addressed to that cell, but the call reader compared it with the destination. Every listen-in call failed the check: `phone_read_call`, `/calltranscript`, `/callreport`, the summary-recovery sweep and the activity log all said the record was unavailable and the report status read "unknown", while the provider's own report (which skips that check) still reached Telegram. The reader now matches the number actually dialed (`dialed`, saved at placement) on listen-in calls; every other identity check is unchanged.
- **Calls are kept for later analysis.** Each verified ended call is archived on the server (speech lines and the provider's report summary; no audio) under `procurator-voice/call-archive/`, so it stays readable after it ages out of the provider store's recent-events window. The archive is used only when the live store has no record; a live record that fails the identity check is still refused. Archives are deleted after 365 days.
- **Finding the right call.** `phone_read_call` takes the call reference, the provider's call ID or nothing for the latest call. New read-only `phone_list_calls` lists recent calls. The assistant's prompt now lists the last three calls of the week (reference, time, number, task; never transcript text). `/calltranscript` and `/callreport` work bare (latest call) or with a call ID.

## 0.34.0 — 2026-11-09 — a Drive folder you drop files into, saving what the assistant writes, encryption at rest (library, part 3)

- **Drive inbox.** `/library drive inbox set FOLDER_LINK` copies the files in one Drive folder into the library (source Drive, collection `drive`) and keeps checking every five minutes: ten files a check, changed files again, Google Docs/Sheets/Slides as text/CSV, no sub-folders, 25 MB cap. `new` leaves the files already there out. It reads Drive with the read-only tool the document reader already uses, so no new Google permission and nothing written to Drive; it refuses the mirror's own folder so the mirror and the inbox can never feed each other. `/library drive inbox status|pull|pause|resume|off`, and a card on the Library tab.
- **Save what the assistant writes.** `/library outputs on` (off by default) adds the model tool `library_save_output`: a report, plan or draft the assistant wrote is saved to the `assistant` collection, marked as its own writing, never pinned, never used by packets, 10 a day, with card and key shapes scrubbed. Ordinary chat only. You get a line and an Activity entry for each save.
- **Encryption at rest.** `/library encrypt on` seals every stored original with AES-256-GCM under a key in a separate file; existing files are converted, `off` converts back, `rotate` makes a new key. Fails closed (no package, no key, wrong key, tampered file). Does not cover the search text. **Back the key up** (`libcrypt.py export`). Needs `python3-cryptography` (added to the installer; existing servers: `sudo apt-get install -y python3-cryptography`).
- Originals are now read through the library (`original_bytes`) by the Drive mirror, downloads, attachments and picture descriptions, so all of them work with encrypted files.
- Tests: `test_library_inbox.py`, `test_library_outputs.py`, `test_library_encrypt.py`, `library-drive-inbox.test.mjs`, `library-outputs.test.mjs`, and dashboard cases. New owner actions `library_inbox`, `library_encrypt`; new model tool `library_save_output` (connector `library` 0.3.0; the policy files are regenerated).
- Not verified against a live box: the exact `gog drive ls --parent` output (the parser accepts the usual shapes and falls back to `drive search`); run `/library drive inbox set` and `/library drive inbox pull` once and check `status`.

## 0.33.2 — 2026-11-09 — pictures you can search, a Drive copy, email attachments (library, part 2)

- **Pictures are described so you can find them.** A picture you send (JPEG, PNG, GIF, WebP) is described once by the vision model in about 80 words, with any visible text transcribed, and becomes searchable like a document ("the whiteboard from Tuesday", "the receipt with the 42 USD total"). The description is scrubbed of card, key, password and Social Security numbers, is checked for health values like any text, and never says who a person is. The original is stored unchanged. Limit: 100 pictures and $0.50 a day; over the limit a picture keeps its name and date and is described the next day; a failed try is repeated later (three tries). `/library caption on|off`, also on the dashboard.
- **Optional copy in your Google Drive.** `/library drive on [ACCOUNT]` copies each original into a "PROCURATOR Library" folder in your own Drive, one subfolder per collection, using the Google sign-in you already connected (the narrow `drive.file` scope: PROCURATOR sees only what it created, so files you drag in by hand are not visible to it). The server stays the source of truth. An upload that may have reached Google without an answer is checked by the file's hash before any retry, so there is never a second copy; failures back off (1 min, 5, 30, 2 h) and give up after six tries with at most one Telegram line a day; a Google sign-in that needs renewing pauses the mirror and keeps the queue. Deleting a library item moves its Drive copy to the Drive trash (never a permanent delete); changing its collection moves it. Health-labeled files stay on the server unless you say `/library drive health on`; camera and presence files never leave. `/library drive status|sync|pause|resume|off` (turning it off leaves existing Drive copies alone). The Library tab shows the state, a Drive status per file, and "Copy existing files now".
- **Email attachments the assistant opens can be kept too.** `/library save attachments on` (off by default): an attachment opened with `gmail_attachment_read` is also saved to the library, collection `email`, source Email, without a Telegram line; the assistant is told it was saved so it can say so. Files that cannot be read as text are kept as originals.
- Tests: `test_library_captions.py`, `test_drive_mirror.py` (fake Google Drive), more broker, dashboard and plugin tests.
- The `/meter` page does not show caption cost yet; the Library tab and `/library` show today's caption count and spend.

## 0.33.0 — 2026-11-09 — the library saves what you send

- **Every file you send the assistant in Telegram is saved to your library automatically**, the way ChatGPT keeps uploads. Documents, saved emails (.eml, with their attachments as parts), PDFs, text, CSV and chat exports are indexed and searchable; pictures, spreadsheets and other binaries are kept as originals without text (`kept without text`); voice notes and video are not saved. One copy per file: sending it again only notes that it arrived again. A locked email (rights-protected or S/MIME) is kept and says so.
- **One Telegram line per message** says what was saved (`📚 Saved to your library: …`, `· 1 already there`, `· locked, kept without text`) and any file that could not be saved, with the reason (too large, not enough disk, unsupported type). `/library quiet on` hides the saved line; refusals always show.
- **Owner controls.** `/library auto on|off`, `/library recent [N]`, `/library quiet on|off`, `/library collection NAME` (where autosaved files go; default `uploads`). The dashboard Library tab shows the same switches, filters by source (Telegram, Dashboard, Drive, Email), shows the status of each file and how often it was sent again, downloads the original, and deletes or moves several files at once.
- **The assistant can find and reuse what you sent.** New read tools `library_recent` ("the file I sent earlier") and richer `library_list` filters (source, kind, since, paging). New draft tool `library_attach` copies a saved picture, MP4/MOV or PDF into the media store and returns a media ref for `mail_create_draft` attachments or `social_post_draft`; you approve the exact file by its hash as before. Other file types and health-labeled files cannot be attached from chat. The assistant cannot save, change or delete library items.
- **Safety.** `library_capture` and the settings and bulk actions exist only on the owner socket; the model socket refuses them. The inbox copy is always deleted. Only files the gateway saved for the owner's own chat are read (media folder only, no links, 25 MB, ten per message); missions, web tasks and other sessions never trigger a save. A disk guard stops saves when the volume is nearly full.
- Corrected the capability card and support text, which still said attachments in sent email were not available (mail drafts have taken media refs since 0.27.0).

## 0.32.4 — 2026-11-09 — sign-in links that work, readable send receipts

- **Dashboard sign-in links survive previews.** Opening `/login/<token>` used to spend the link, so Telegram's link preview, in-app browser prefetch or Safari preloading could use it before the owner tapped ("expired or was already used" on a fresh link). Opening it now shows a Sign in button; only that same-site POST spends the link and sets the cookie.
- **Private site sign-in links always drive a cloud browser.** After `/weblane SITE cloud`, the browser still open for the site could be the PC's; the sign-in link reused it and the page showed "no web live view". Sign-in links now skip a PC browser and start a fresh cloud sign-in (`site_connect` opens with `browser: cloud`), and the owner's `/weblane SITE cloud` rule now wins over an earlier sign-in at the PC when a saved login opens.
- **`/mailsend` confirmation is written for a person.** It used to paste the raw receipt (the iCloud relay's JSON, Gmail's message id) into Telegram. It now lists the subject, recipients, your own copy, any refused addresses and the time the server accepted it, with the draft id as a reference.

## 0.32.3 — 2026-11-09 — files sent in Telegram are read in full

- **Documents the owner sends in Telegram are read whole.** The gateway only showed the model a preview of a sent file (a saved email came through as raw encoded MIME) and the messaging tool profile has no file tools, so the assistant could not open three emails sent as .eml files. New read-only tools: `owner_file_read` reads a sent file by its path or by part of its name, with the same extraction as Drive and Gmail (saved emails decoded with their forwarded messages, Word and text attachments, PDF including scans by OCR, Word, text/CSV), in pages with a sha256; `owner_files_recent` lists the files on the server, so the assistant checks before saying a file did not arrive. A hook steers messages that carry or mention files to the tool.
- **Saved emails:** PDFs attached to an .eml are read inline (text layer); Microsoft rights-protected (message.rpmsg / Office 365 encrypted) and S/MIME or PGP emails now say plainly that the content is locked to the recipient and what the owner can send instead; an old-format .doc/.xls/.ppt gets its own note.

## 0.32.2 — 2026-11-09 — ChatGPT chats read whole, in order

- **Chats are read once, whole, and paged from that copy.** `read_chat` used to reopen the chat for every page; ChatGPT loads long chats lazily, so each page came from a different rendering and the agent saw overlapping or missing turns ("the reader returned overlapping portions"). The reader now takes the conversation from the same data the ChatGPT page loads for itself (no extra requests, nothing typed), keeps every turn of the current branch in order with its date, and the server keeps that copy for an hour: every page has the same sha256 and follows on exactly. `refresh: true` re-reads a chat the owner has added to. When the conversation data is unavailable, the page is scrolled until the turn count stops changing, and an incomplete read is flagged instead of presented as whole.
- **Transcripts start with a header**: title, started, last activity, number of turns, and the **files attached in the chat** (by name; their contents are not in the transcript, so the agent looks for them in project files, email or Drive instead of guessing).

## 0.32.1 — 2026-11-09 — saved emails are readable

- **Saved emails (.eml) in Drive or attachments are decoded.** They were read as plain text, so a base64 or quoted-printable body came through unreadable. The document reader now parses them: headers, the body (plain text, or HTML converted), forwarded/attached emails in full, Word and text attachments inline, other attachments listed. Outlook `.msg` files get a clear note (forward the email or save it as .eml).

## 0.32.0 — 2026-11-09 — verified pull requests, the spec interview, long-horizon builds (PROCURATOR-X)

- **Every PR arrives verified.** The coding agent writes one executable check per acceptance item (`.procurator/checks/NN-*.sh`); the builder runs them and the repo's tests, then a **second agent reviews the diff read-only** (`review: auto` = the other installed agent; `claude`, `codex` or `off`; `review_model`) and answers approve / request changes with issues. Anything that fails goes back to the implementer (`verify_rounds`, default 2) before the pull request opens. The PR body carries a Verification section: acceptance table, tests, the review and, when the repo has a `preview` command configured on the builder, **screenshots** of the changed app captured with headless Chrome into `.procurator/evidence/`. BUILD READY, `build_status` and the dashboard show the same.
- **The spec interview.** Coding packets in the Packet Composer follow a five-question interview (repo and change; paths and what not to touch; checkable acceptance items; model, reviewer and time limit; what the agent must know) and render a **BUILD.md**; vague acceptance items are flagged. Saving writes the file to the build store and `/buildfrom SLUG` sends the BUILD REVIEW. Template: `config/BUILD.example.md`.
- **Long-horizon builds.** Builders poll the pull requests they opened (`gh pr view`, every 5 minutes for three weeks) and report merges; a packet step can wait with `awaiting merge:<build id>` and becomes eligible when the owner merges, so a feature can be delivered as a chain of reviewed PRs over days. Telegram says when a build's PR was merged or closed.
- Builder worker 1.5.0 (`checks`, `review`, `verify_rounds`, `check_timeout_s`, `tools.chrome`, per-repo `preview`), relay 1.5.0 (`verification`, `pr_state`, `merged_at`, builder `models`/`live`).

## 0.31.0 — 2026-11-09 — live builds (PROCURATOR-X)

- **BUILD.md packets.** `build_prepare` accepts the owner's Markdown packet (`markdown=`): front matter for repo, base, agent, model, builder, paths and time limit; `# title`, `## Goal`, `## Acceptance` bullets. Template in `config/BUILD.example.md`; guide in `docs/builds.md`.
- **Model choice.** A packet names the model; the builder passes it to `claude --model` or `codex -m`, and can restrict and default it (`models`, `default_models` in its config).
- **Follow it live.** The builder streams what the agent says, edits and runs (Claude Code stream-json; Codex `--json`); the relay keeps `progress/<id>.jsonl`; Telegram gets a digest every two minutes, `/buildlog ID` the last twenty entries, the dashboard build page a live log.
- **Steer and answer.** `/buildnote ID text` reaches the agent within seconds as "OWNER: …". When the agent needs a decision it replies `QUESTION: …`, the build goes to *waiting_owner*, the owner gets a **BUILD QUESTION** message at once, and their note resumes it; waiting time does not count against the limit; after the builder's `wait_minutes` the agent is told to use its judgement and finish.
- Builder worker 1.4.0, relay 1.4.0 (`notes/`, `progress/`, status `waiting_owner`, status-change timeline). Standard edition unchanged.

## 0.30.0 — 2026-11-08 — first public source

- **Editions.** PROCURATOR (standard) and PROCURATOR-X (adds the coding orchestrator) from one tree: `"edition": "x"` on connector manifests, `install.sh --edition`, `PROCURATOR_EDITION` honoured by the brokers and the plugin gate; x-only tools refuse on a standard box and are absent from its capability card.
- **De-personalized runtime.** Owner id from `PROCURATOR_OWNER_ID` / `config/owner.json` (no literals), mail accounts from the Accounts store, public base URL from `PROCURATOR_PUBLIC_BASE`, host from `PROCURATOR_HOST`; service, socket and state names `procurator-*`; install dir `/opt/procurator`.
- Repository files: LICENSE (Apache-2.0), NOTICE, SECURITY, CONTRIBUTING, CODE_OF_CONDUCT, RELEASE.json, config examples, CI (tests, derived files, hygiene), website (`site/`).
- **Lay-person install (Tier 1).** The installer adds HTTPS (Caddy; a free `<ip>.sslip.io` name when there is no domain) and prints a one-time **browser setup link**: model key, Telegram bot, and tap-to-pair (`t.me/<bot>?start=<one-time code>`; whoever presses Start becomes the owner — `config/owner.json`, `PROCURATOR_OWNER_ID` and a Telegram allow-list are written, no pairing code). Privileged steps run in a root one-shot unit (`procurator-setup.path`) so the web broker stays sandboxed. `connect-accounts.py` does the same in the terminal. New **Setup** tab; numbered app-password walk-throughs and clearer errors on **Accounts**; Apple app passwords accepted with or without dashes.
- **Welcome interview.** After setup, the bot asks what to call the owner, their pronouns (he/him, she/her, they/them), city, work, what they want help with and their main email; every turn then carries the owner's name and pronouns. Built-in prompts now say "the owner"/"their". `/welcome` redoes it.
- **Gateway configuration on fresh installs** (`bin/configure-gateway.py`): plugins loaded with hooks allowed, every declared tool allow-listed (experimental modules off), agent defaults, DuckDuckGo search, daily reset, unused bundled skills off. Telegram setup also sets owner-only commands, no link previews and table-friendly formatting.
- Export tooling: `bin/export_release.py` (allow-list, renames, reviewed rewrites, overlay, denylist gate).

## 0.29.0 — 2026-11-08 — Apple and Google accounts
- Dashboard **Accounts** tab: one email + app password per account, verified live (IMAP, SMTP, CalDAV, CardDAV); secrets 0600; service chips.
- `icloud_dav.py` (stdlib CalDAV/CardDAV); tools `accounts_list`, `calendar_apple_events`, `contacts_apple_search`, `calendar_apple_create_event`.
- Google OAuth provider with sensitive scopes only; `bin/set-oauth-client.sh`; `bin/install.sh` box bootstrap.

## 0.28.0 — contracts library live · 0.27.0 — public posts and contracts · 0.26.0 — wellness coach · 0.25.0 — connector gate and health module
- Deny-by-default connector manifests (risk classes, policy file, plugin gate), hard-block policy file, health grants and taint checks, coach and nutrition estimates (pending clinician review), public posting with audiences, contracts library.

## 0.24.x — Packet Composer · 0.23.0 — health module · 0.22.0 — health portal and mock EHR
- Composer: guided chat that writes task packets; per-step approvals; Composer bench.
- Health logistics: visits, refills, portal paperwork under explicit grants; synthetic EHR and pharmacy for tests.

## 0.20.x – 0.21.x — browsing beyond the plan
- Task-level approvals for web errands (`/webtask`), no-double-submit guard, live frames and takeover, compat battery, home-PC browser lane, whole-document reading, support and memory tools.

## 0.16 – 0.19 — browsing build plan phases
- Cloud browser lane, site rules, saved logins the owner performs, form filling, booking limits, page-vision checks, bench and regression suites.

## 0.9 – 0.15 — foundations
- Telegram owner channel, mail broker (Gmail, iCloud), voice (Twilio + realtime), task packets (missions), dashboard and orchestrator, approvals bound to content hashes, activity ledger, usage meter and model switching.
