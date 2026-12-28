---
title: Connect accounts, keys and your passkey
product: core
release: 0.57.5
status: partly proven
audience: owner
---
# Connect accounts, keys and your passkey

After the setup link: open the dashboard, connect mail and Google, add the keys for the optional services, and look after your passkey. All of it happens on the dashboard; nothing here needs a terminal except the one administrator step for Google. Then add your computers ([Download the installers](downloads.md)) and [check your install](check-your-install.md). Each part says how well it is proven.

## Open the dashboard

Send `/panel` to your bot. It answers with a sign-in link to `https://<your-domain>/assistant/dashboard/` (30 days). The dashboard's **Setup** page shows what is done and the one next step for anything missing. A tour of every page is in [The dashboard](../../integrations/web-plugin/manual/dashboard.md).

## Connect email

On the dashboard, **Accounts**. Each provider takes one address and one app password; the server checks it against the real provider while you wait, and a wrong password saves nothing. Each connected mailbox has a **Test read** and a **Test send** button, and you choose which one is the **default for sending**.

| Provider | Make this password | What it turns on | Status |
|---|---|---|---|
| Apple (iCloud) | An **app-specific password**: account.apple.com › Sign-In and Security › App-Specific Passwords | Mail, Calendar, Contacts | Proven |
| Gmail | An **app password**: myaccount.google.com/apppasswords (2-Step Verification must be on; some work and school accounts cannot make one: [another way](#a-school-or-work-gmail-not-proven)) | Reading, drafting and sending | Proven |
| Yahoo, AOL | An **app password** from the account's security page | Reading, drafting and sending (sending since 0.58.6; not run live yet) | Tested |

The password is kept only in a mode-600 file on the server. It never appears in chat, logs or the model's context. Providers revoke app passwords when you change your account password; the account then shows **reconnect**.

**Apple Contacts** are only read: the assistant searches by name, email or part of a number (four digits or more), and asks you which person you mean when several match. It cannot add or change a contact, and a call or an email to someone it found still needs your approval. If you revoke the app-specific password at Apple, press **Check again** or **Disconnect** here too; until then a copy of the address book can answer for up to ten minutes.

**If Test send says the server cannot reach the outgoing mail server:** many cloud providers block the mail port (587) on new servers. Sign in with Google (next section) and Gmail is sent through Google's own interface instead, still only after you approve the exact message.

## Google Calendar, Contacts and Tasks

One Google sign-in turns on Calendar, Tasks, Contacts (search), Drive (find and read files), Docs (make documents and correct them) and sending from Gmail. All of it is on one card: dashboard › **Settings › Connections › Google**.

1. **This server's Google client, once per server.** The card has the steps and the links:
    1. In Google Cloud, make a project and switch on six services: Google Calendar API, Google Tasks API, People API, Gmail API, Google Drive API and Google Docs API.
    2. In Google Auth Platform, fill in the app name, choose the audience **External**, then **Publish app**. If that button is grey, Google wants more on its **Branding** page first (a link to a privacy policy, for example). You can go on without it: under **Audience › Test users** add every Gmail that will sign in. In testing mode Google ends the connection after 7 days, and you connect again.
    3. Make a client of the type **Web application** and paste the card's address under **Authorized redirect URIs** (not under *Authorized JavaScript origins*, which looks the same and refuses it): `https://<your-domain>/assistant/dashboard/oauth/callback`.
    4. Paste the client ID and the client secret into the card. Do not photograph or share the Google page that shows them: whoever has the secret can pose as your app. In the console: `sudo procurator google-client`.
2. **Connect Google.** Google may say it has not verified the app. It is your own: press **Advanced**, then **Go to …**. Leave every box ticked. A box left out is named on the card, and the rest works.
3. **Test Google** checks each part and says what is missing, for example a service that is still switched off, with its link.

One Google Cloud project can serve several servers: add each server's address to the same client. A group of servers can also share one client through a small relay that only forwards the sign-in back to the server that started it and never sees a token (`integrations/oauth-relay`); that shared client does not ask for Drive.

**What it may do.** Your own events and tasks change at once. Invitations, changes that notify guests, deletions and every email wait for your approval in Telegram. New documents go to a folder named PROCURATOR in your Drive. It never deletes or shares a Drive file, and it does not read Gmail: reading uses the app password above, or the separate sign-in below.

**Several Gmail accounts.** Calendar, Tasks, Contacts, Drive, Docs and sending use the account you connected here. A draft names that account as its sender, and if another one is connected before you approve it, nothing is sent. Other Gmail accounts can be read (an app password, or the separate sign-in below).

**Status: tested with a real account (December 23, 2026).** The six parts passed the card's own test, and a calendar was read and an event added from Telegram. Contacts, Drive, Docs and sending passed only that test and the tests against a stand-in.

## A school or work Gmail (Not proven)

Try the app password first: some schools allow it. If Google's page says the setting is not available, turn on 2-Step Verification, wait a few minutes and open it again. If it still says so, the school or company that runs the account has switched app passwords off.

Then use **Read a Gmail with Google sign-in**, on the same Google card (it needs step 1 above, this server's own Google client):

1. Press **Connect a Gmail for reading** and choose the school or work account on Google's page.
2. Google asks for one permission: to read that account's mail. Your own Google account stays as it is.
3. The assistant lists it with your other mailboxes. It can search and read it, attachments included. It cannot send from it, and it changes, moves or deletes nothing.

**If Google says the app is blocked, or that an administrator must allow it,** only the school or company can change that. Two ways are left: ask its administrator to allow the app (they need the client ID from step 1), or open that Gmail's **Settings › Forwarding** and send a copy to your own Gmail, if the school allows it. Check the school's rules about this either way.

## Outlook (Proven for reading)

There is nothing to connect on the server. Outlook, Hotmail and Live mail are read in the browser on your Mac or PC where you are signed in to them. PROCURATOR lists, searches and opens messages there, and writes drafts, replies and forwards that you approve; attachments and forwarded originals are not read yet (Limit).

- **Outlook in Spanish (Tested):** the reader knows Outlook's English and Spanish pages. In another language it reads what it can and says which language to set.
- **Two Outlook mailboxes (Tested):** give each its own saved login (`/homesignin hotmail https://outlook.live.com/mail/ mac`, `/homesignin school https://outlook.office.com/mail/ mac`). Every answer says which mailbox it is about, and with both open the assistant asks which one you mean. If a login ever shows another mailbox than before, nothing is read until you say which is right.
- **Two personal accounts (two Hotmail, for example)** need separate Chrome profiles, because Outlook opens the first one for both. One message at a time: `/homeprofile separate`, `/homesignin second https://outlook.live.com/mail/ mac`, sign in, `/homeready second mac`, `/homeprofile shared`.

**Sign-in codes.** When the assistant lists emails it hides sign-in codes that are in a subject, so they do not stay in the chat. Ask for the code and it gives it. See [Email](../../integrations/web-plugin/manual/email.md).

## Keys for optional services (Tested)

**Settings › API keys**, after a passkey sign-in. Paste a key; the page checks it with the provider where that is free, saves it where the part that uses it reads it, and never shows it again.

| Key | What it turns on |
|---|---|
| OpenAI | The voice for phone calls; GPT models as a second provider and as the checker for background tasks |
| Gemini | Google Search with sources; the last fallback when other providers are out of credit |
| Browserbase | The cloud browser, for pages that are not sensitive when your computers are off |
| Google Places, Duffel, Travelpayouts | Places, flights and travel lookups |
| Finnhub, SimpleFIN, YouTube, CourtListener | Market data, your own account balances (read only), video lookups, case law by citation |

A model key takes effect when the assistant restarts; the page offers **Restart the assistant** (refused during a phone call).

**Settings › Your details for forms** holds what forms keep asking for: your phone, address, date of birth and insurance IDs. The assistant knows only that these exist, by name. The values are filled in on the server when a form you approved needs them, and are never shown to the model or in chat.

## Enroll a passkey

A passkey on your phone or computer is what approves vault sign-ins on the dashboard, and what a remote app's connection is approved with.

**Create it on the phone you will sign in with.** A passkey lives on the device, and in the password manager, where it was made. One made in a computer's browser is not offered on your phone, and the phone then shows a QR code or "no passkeys available", which reads like a passkey that does not exist.

1. **During setup:** step 4 of the setup page, **Your passkey**, makes the one-time link (10 minutes, single use) and shows it as a button and as a code to scan. On a computer, scan the code with your phone and create the passkey there.
2. **Later, or for a replacement:** signed in with a passkey, **Settings › Sign-in and passkeys › Add a passkey**. With no passkey left, on the server's console, `sudo procurator passkey-link` prints a new link with its code. It also names the passkeys already on file; the new one is added beside them (up to five). A new link retires an unused earlier one.
3. Open the link in **Chrome or Safari**, not inside Telegram or another app, and follow the prompt.
4. Keep the recovery codes the page shows you: **Download as a file**, and store it where only you can open it. Not a screenshot, not a chat. A recovery code gives a 15-minute session that can only add a passkey.

Do not paste a passkey link or a setup link into a chat: anyone who opens it first becomes the owner of that passkey.

### When the phone does not offer the passkey

The sign-in page names the passkey on file ("Passkey on file: **My phone**, added Dec 3, 2026"). If your phone's password manager lists a different one, or the prompt shows only a QR code:

| What you see | Why | What to do |
|---|---|---|
| iPhone or iPad; the passkey is in Chrome (Google Password Manager) | iOS looks only in the password managers turned on in its settings, even inside Chrome | Settings › General › AutoFill & Passwords: turn on **Chrome** (iOS 17 or later). Google may ask once for your Google Password Manager PIN |
| The passkey was made on a Mac or PC | It is in that computer's keychain or browser | Sign in there, **Settings › Sign-in and passkeys › Add a passkey**, choose "a different phone or tablet", scan the code with the phone |
| The page opened inside Telegram | An app's built-in browser cannot use passkeys | Open the page in Chrome or Safari |
| "That passkey is not enrolled here" | The device kept a passkey the server never accepted (the link ran out during creation) | Delete that passkey in your password manager, then make a new link |
| None of these | | A recovery code (**Lost your passkey?** on the sign-in page), or `sudo procurator passkey-link` |

After you add or replace a passkey, pair each home computer again: on the dashboard's **Vault** page press **Pair** beside the computer (or run `python3 ~/Procurator/browser/browser_worker.py vault-pair` on it). A computer accepts, for vault sign-ins, only the passkeys it knew when it was paired. Revoke a passkey you no longer use, and make new recovery codes if the old ones were ever shown to anyone, in **Settings › Sign-in and passkeys**.

Then bring your logins into the vault: save one on **Dashboard › Vault**, or press **Import on …** to bring them all from Chrome, Apple Passwords or your password manager ([Download the installers](downloads.md#after-that)). The whole flow, with Face ID per sign-in and one-time codes, is in [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md).
