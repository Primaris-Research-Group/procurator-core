---
title: Connect accounts and enroll a passkey
product: core
release: 0.56.1
status: partly proven
audience: owner
---
# Connect accounts and enroll a passkey

After the setup link: open the dashboard, connect mail and Google, enroll a passkey. Then add your computers ([Add a Mac](add-a-mac.md), [Add a Windows PC](add-a-windows-pc.md)) and [check your install](check-your-install.md). Each part says how well it is proven.

## Open the dashboard

Send `/panel` to your bot. It answers with a sign-in link to `https://<your-domain>/assistant/dashboard/` (30 days). The dashboard's **Setup** page shows what is done and the one next step for anything missing. A tour of every page is in [The dashboard](../../integrations/web-plugin/manual/dashboard.md).

## Connect email: Apple and Google (Proven)

On the dashboard, **Accounts**. Each provider takes one address and one app password; the server checks it against the real provider while you wait, and a wrong password saves nothing.

| Provider | Make this password | What it turns on |
|---|---|---|
| Apple (iCloud) | An **app-specific password**: account.apple.com › Sign-In and Security › App-Specific Passwords | Mail, Calendar, Contacts |
| Gmail | An **app password**: myaccount.google.com/apppasswords (2-Step Verification must be on; work and school accounts cannot make one) | Mail and sending |

The password is kept only in a mode-600 file on the server. It never appears in chat, logs or the model's context. Apple and Google revoke app passwords when you change your account password; the account then shows **reconnect**.

## Google Calendar, Contacts and Tasks

These need a Google sign-in, through an OAuth client that belongs to your server.

1. **Once per server (administrator).** In Google Cloud, create an OAuth client of type *Web application* with the redirect URI `https://<your-domain>/assistant/dashboard/oauth/callback`, publish its consent screen to *production* (in testing mode Google expires the tokens after 7 days), then run `bash bin/set-oauth-client.sh google` on the server. Until Google verifies the client, its consent screen shows an "unverified app" warning.
2. **You.** Dashboard › Settings › Connections › Google › Connect, sign in, approve.

The client asks only for calendar, contacts (read), tasks, sending mail and files it creates in Drive. Gmail itself is read with the app password above, so no restricted Gmail scope is ever requested.

## Outlook (work mail) (Proven), read only

There is nothing to connect on the server. Outlook is read in the browser on your Mac or PC where you are signed in to it. PROCURATOR lists, searches and opens messages there; it does not send Outlook mail, and attachments and forwarded originals are not read yet (Limit). See [Email](../../integrations/web-plugin/manual/email.md).

## Enroll a passkey

A passkey on your phone or computer is what approves vault sign-ins on the dashboard, and what a remote app's connection is approved with.

**Create it on the phone you will sign in with.** A passkey lives on the device, and in the password manager, where it was made. One made in a computer's browser is not offered on your phone, and the phone then shows a QR code or "no passkeys available", which reads like a passkey that does not exist.

1. **During setup:** step 4 of the setup page, **Your passkey**, makes the one-time link (10 minutes, single use) and shows it as a button and as a code to scan. On a computer, scan the code with your phone and create the passkey there.
2. **Later, or for a replacement:** on the server's console, `sudo procurator passkey-link` prints a new link with its code. It also names the passkeys already on file; the new one is added beside them (up to five). A new link retires an unused earlier one. (0.56.1 and 0.56.2 have neither: there, as root, `set -a; . /etc/procurator/instance.env; set +a; python3 /opt/procurator/integrations/web/passkeys.py link`.)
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

After you add or replace a passkey, pair each home computer again (`python3 ~/Procurator/browser/browser_worker.py vault-pair`): a computer accepts, for vault sign-ins, only the passkeys it knew when it was paired. Revoke a passkey you no longer use, and make new recovery codes if the old ones were ever shown to anyone, in **Settings › Sign-in and passkeys**.

Then save a login in **Dashboard › Vault** and pair your computer to it. The whole flow, with Face ID per sign-in and one-time codes, is in [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md).
