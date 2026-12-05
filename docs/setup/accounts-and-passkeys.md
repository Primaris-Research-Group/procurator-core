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

1. On the server's console (as root), with the server's settings loaded: `set -a; . /etc/procurator/instance.env; set +a; python3 /opt/procurator/integrations/web/passkeys.py link` prints a one-time enrollment link (10 minutes, single use). The dashboard has no button for the first passkey in 0.56.1 or 0.56.2; 0.56.3 adds it to the setup page.
2. Open it on the device that holds the passkey (an iPhone with Face ID, a Mac with Touch ID) and follow the prompt.
3. Keep the recovery codes the dashboard shows you somewhere safe and offline, not in a screenshot or a chat. A recovery code gives a 15-minute session that can only add a passkey.

Then save a login in **Dashboard › Vault** and pair your computer to it. The whole flow, with Face ID per sign-in and one-time codes, is in [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md).
