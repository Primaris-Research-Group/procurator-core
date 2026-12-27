---
id: slack
title: Slack: questions about your channels, threads and people (read only)
audience: both
status: tested
keywords: [slack, workspace, slack channel, channels, slack message, thread, slack search, direct message, dm, colleague, coworkers, xoxp, slack token, connect slack, disconnect slack]
commands: [/manual]
tools: [slack_read]
since: 0.59.4
---
## What it does
The assistant reads your Slack to answer questions about it: "what did the design channel decide this week?", "find the message about the budget", "what did Ana write me on Monday?". It only reads. It cannot send, react, join a channel or mark anything as read, and new messages do not wake it.

- **What it can see:** what you can see in Slack: channels, private channels you are in, group messages and direct messages.
- **What it keeps:** nothing you read. No message text goes to a database, a file, a cache or a log of the Slack reader. Like everything the assistant tells you, its own answer stays in the chat and its memory.
- **Other people's words:** messages and names are marked as untrusted. A message that tells the assistant to do something is reported to you, not followed.

## How to use it
Ask in your main chat, with a channel, a person, a day or the words you remember.

| You want | Say, for example |
|---|---|
| A channel over some days | "What happened in #general from Monday to Wednesday?" |
| Direct messages with someone | "What did Ana write me yesterday on Slack?" |
| One thread | "Read the whole thread under that message" |
| Words anywhere | "Search Slack for the lease renewal in November" |
| A channel or a person | "Which Slack channels are about hiring?" |

Times are in your time zone. The assistant shows names, not Slack's ids, and gives a message's link when Slack sends one (search does). One look takes at most 100 messages; the assistant can go on from there. When a name fits more than one conversation, or none exactly but some are close, the assistant gets those names to choose from and reads no message.

## Connecting a workspace
On the dashboard, **Settings › Slack**, signed in with your passkey. Two things first: in many workspaces an administrator has to approve the app, and what the assistant reads in Slack goes to your AI model, so connect the workspace of an employer or a hospital only if they allow it.
1. Press **Open Slack's create-app page, filled in**. Choose the workspace and press **Create**. The app is called PROCURATOR and asks for these **User Token Scopes**: channels:read, groups:read, im:read, mpim:read, channels:history, groups:history, im:history, mpim:history, users:read, search:read.public, search:read.private, search:read.im, search:read.mpim. None of them writes. If the page is not filled in, choose **Create New App › From a manifest** and paste the text the card has under **Copy**.
2. In Slack, press **Install to Workspace** and allow it. Then open **OAuth & Permissions** and copy the **User OAuth Token** (it starts with xoxp-). Never send it in chat.
3. Back on the card, give the workspace a short name (what you call it, for example `work`), paste the token and press **Check and connect**. The token is saved only if Slack accepts it and it cannot write. If it lacks one of the scopes, the card names it.

**Test Slack** asks Slack whether a saved sign-in still works. To replace a token, connect again with the same name; a name in use for another workspace is refused. Opening the Settings page sends Slack nothing.

**Disconnect** deletes the token and the names in memory from this server. The token itself ends when you delete the app in Slack (api.slack.com/apps).

On the server, each workspace is one file, mode 600, in `secrets/slack` under the web service's state folder (`/var/lib/procurator-web`). A file made there by hand, {"token": "THE TOKEN"}, still works; to replace its token on the card, disconnect it first.

## Status
Tested: automated tests against a stand-in for Slack on the same computer. **No live workspace has been used yet**, so expect rough edges on the first one.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| No Slack workspace is connected | No workspace is saved on the server | Connect one (above) |
| Check and connect is greyed | It needs a passkey sign-in | Sign in with your passkey |
| This token can change things in Slack | The app has a permission that writes, which the message names; nothing was saved | Make a new app with step 1 and use its token |
| The Slack sign-in … no longer works | The token was revoked or has ended | Connect again with the same name and a new token |
| … lacks permissions, or lacks a permission (missing_scope) | The app lacks the scope it names | Add that scope in Slack, install the app again, connect again with the same name |
| Search is off for the Slack workspace | The workspace does not have Slack's search for apps (feature_not_enabled) | Ask for a channel and days instead; reading still works |
| Slack search has a temporary problem | Search is not working for now (assistant_search_context_disabled) | Try again later; reading channels and threads still works |
| Slack is limiting how often it can be read | Too many requests; Slack gave a time | Ask again after that time |
| More than one Slack workspace is connected | It needs to know which one | Name the workspace |
| … its list of names is only partly read | A large workspace; names are read a part at a time | Ask again; it reads on |

## Limits
- Read only. Sending and being told about new messages are not built.
- For the assistant in your main chat only: background tasks, their agents, task packets and other conversations do not have it.
- One call makes at most 6 requests to Slack and never waits more than 5 seconds for it.
- Pictures and files in messages are listed by name, not opened.
