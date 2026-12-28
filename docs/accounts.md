# Accounts: Apple and Google (web 0.29.0)

The **Accounts** tab of the dashboard (`/dashboard` in Telegram → Accounts) connects the owner's Apple and Google accounts with one email
address and one app password each. The broker checks each service against the real provider while the owner waits, keeps the password
only in `secrets/accounts/<id>.json` (mode 0600, never in chat, logs, the model or Telegram) and shows which services are live.

## What one password unlocks

| Provider | Password to make | Live from the box | Needs the Mac companion | Needs Google sign-in |
|---|---|---|---|---|
| Apple (iCloud) | App-specific password: account.apple.com › Sign-In and Security › App-Specific Passwords | Mail (IMAP), Calendar (CalDAV), Contacts (CardDAV); Send when the host can reach port 587 | Reminders and Notes ([paired Mac](engineering/icloud-assets.md)), Send when the host blocks SMTP. iMessage: not available | — |
| Google (Gmail) | App password: myaccount.google.com/apppasswords (2-Step Verification on; some Workspace accounts cannot make one) | Mail (IMAP), Send (SMTP) | — | Calendar, Contacts, Tasks, Drive files |

Why two routes for Google: reading Gmail through the API needs **restricted** scopes (`gmail.readonly`, `gmail.modify`) which require Google's
CASA security audit for any shared client. IMAP with an app password reads the same mailbox with no scope at all, so the shared PROCURATOR
OAuth client asks only for **sensitive** scopes (calendar, contacts.readonly, tasks, gmail.send, drive.file) — verification without an audit.

The exception (0.59.2): a Gmail without app passwords, as many school and work accounts. With the server's **own** client, a separate button asks
for `gmail.readonly` and nothing else, for that one account (`accounts.GOOGLE_OAUTH['purposes']`). The web service holds the token and can only read
(`google_api.mail`); the mail service shows it as one more mailbox of the `mail_imap_*` tools (`integrations/mail/gmail_reader.py`).

## Google sign-in (Settings › Connections › Google)

1. Operator once per box: `bash bin/set-oauth-client.sh google` with a *Web application* OAuth client whose redirect URI is
   `https://<domain>/assistant/dashboard/oauth/callback`. Publish the consent screen to **production** (in Testing mode refresh tokens
   expire after 7 days). Until Google verifies the client the consent screen shows an "unverified app" warning (Advanced › continue) and the
   client is capped at 100 users — fine for pilots.
2. Owner: Settings › Connections › Google › Connect, sign in, approve. Tokens live in `secrets/oauth/google/<grant>.json`.

## Tools the model gets

| Tool | Risk | What |
|---|---|---|
| `accounts_list` | read | Which accounts and services are connected (never a password) |
| `calendar_apple_events` | read | iCloud events for a range (default next 7 days), optionally one calendar |
| `contacts_apple_search` | read | iCloud contacts by name, phone digits (4+, within one number) or email; accents do not matter. Cached 10 min, dropped on a reconnect, a disconnect or *Check again*. `cut`: a contact has more than four numbers or emails; `partial`: the address book was too long to read whole |
| `calendar_apple_create_event` | own_write | One event in the owner's own iCloud calendar, no attendees |

Mail tools are unchanged (mail plugin); the mail broker reads the iCloud credentials from `/var/lib/procurator-mail/icloud.json` when the
operator wrote it, otherwise from the Accounts tab's copy `secrets/accounts/icloud-mail.json`.

## Behaviour to know

- A wrong password fails the first check and **saves nothing**; the message names the provider, never the value.
- Apple and Google revoke every app password when the account password changes: the account shows **reconnect** after *Check again*, and the
  owner reconnects on the same tab.
- Disconnect deletes the secret file(s) and the row.
- Calendar titles, locations and contact names reach the model wrapped as untrusted text (someone else may have written them).
  A phone or email field that does not look like one is wrapped too.
- `icloud_assets.contacts(tools, query, fields)` is an internal, narrower view of `contacts_apple_search`: only the fields asked for (`name`, `org`,
  `phones`, `emails`), ten contacts at most, never which account, and separate answers for none, one, several, not connected and not readable. The
  tool `icloud_contacts_view` calls it.
- `icloud_assets.find_my(action, lang)` is internal too: steps in English or Spanish for `locate` and `play_sound`, with Apple's fixed address,
  `https://www.icloud.com/find`. `icloud_assets/find_my.py` also makes the owner's card, sends it through the broker's owner channel and words
  what the owner says afterwards (`pending`, `offline`, `cancelled`, `owner_reported`; `verified` is always false). The owner does everything in
  Find My by hand; PROCURATOR cannot open or see it, and its browser refuses to open an `icloud.com` address. The tool `icloud_find_my` sends the card.
- `icloud_assets.Approvals` is the owner's decision on one iCloud import or one Apple Notes or Reminders write. How it works, and what each answer
  means: [Approvals](engineering/08-approvals-and-risk-classes.md). `icloud_connector.py` ties it to the ten `icloud_*` tools and to `/icloudapprove`,
  `/icloudcancel` and `/icloudcheck`; every part is off until the owner switches it on: [iCloud on the owner's computers](engineering/icloud-assets.md).

## Files

`integrations/web/accounts.py` (store, probes, providers), `icloud_dav.py` (stdlib CalDAV/CardDAV), `accounts_tools.py` (model tools),
`connectors/core-accounts.json`, `integrations/web-plugin/accounts.mjs`, `bin/set-oauth-client.sh`, tests `test_accounts.py`,
`test_accounts_tools.py`, `accounts.test.mjs`.
