---
id: email
title: Email, calendar, contacts and text messages
audience: both
status: proven
keywords: [email, mail, gmail, icloud, yahoo, aol, app password, test send, outlook, send, draft, reply, attachment, trash, sender name, cc, calendar, event, reminder, tasks, contacts, sms, text message, mailsend, mailtrash, mailname]
commands: [/mailsend, /mailreview, /mailcancel, /mailtrash, /mailname, /mailautocc, /assistantemail, /calapprove, /smssend, /emailsite]
tools: [mail_accounts, mail_create_draft, mail_request_review, mail_request_trash, mail_icloud_search, mail_icloud_read, mail_icloud_attachments, gmail_attachment_read, mail_imap_recent, mail_imap_search, mail_imap_read, mail_imap_attachment_read, outlook_mail, outlook_compose, calendar_events, calendar_create_event, calendar_update_event, calendar_add_reminder, tasks_add, contacts_search, sms_draft, sms_review]
since: 0.1.0
---
## Email
- **Gmail and iCloud:** read, search, summarize, open attachments (PDFs and images), draft replies and new mail. Ask: "What did the clinic send me this week?", "Draft a reply saying I can come Thursday".
- **Gmail, Yahoo and AOL by app password (0.57.4):** a mailbox connected on the dashboard's Accounts tab (email address and app password, **Test read**, **Test send**) is read with `mail_imap_recent`, `mail_imap_search` and `mail_imap_read`, attachments with `mail_imap_attachment_read`. Read only: nothing is marked read or moved. `mail_accounts` lists these mailboxes and the account you marked **default for sending**.
- **Sending from Gmail on a new server (0.57.4):** most new cloud servers cannot send mail by password (port 587 is blocked). Sign in with Google (Settings › Connections › Google) and Gmail is sent through Google's own interface, still only after `/mailsend`.
- **Sending:** a draft becomes a review card; it is sent only after `/mailsend ID CODE` (30 minutes). If you did not give a subject, the assistant writes one and you see it in the card (say "no subject" if you want none).
- **Drafts in Apple Mail (0.56.3):** after saving a draft the assistant shows its To, Cc and Bcc addresses and subject. A new version of a draft replaces the earlier one: the earlier draft is cancelled and its copy moves from Drafts to Trash, unless you edited that copy in Mail (then both stay, and it names them). A draft holds only what you asked for; its own ideas come below it.
- **Reviews:** `/mailreview ID` shows one again, `/mailcancel ID` drops it. Long emails (up to 12,000 characters) come in numbered parts; the code covers every part.
- **Trash:** moving mail to Trash needs `/mailtrash`. Nothing is deleted for good.
- **Sender name:** `/mailname Your Name` sets the name shown with your address (`/mailname off` for the address only).
- **A copy to you:** `/mailautocc bcc|cc|off`, and `/mailautocc to gmail|icloud`.
- **An address for the assistant:** `/assistantemail ADDRESS` (add `sendas` for a Gmail "Send mail as" address).
- **Reply, reply all, forward (mail release):** the assistant answers a message in its own thread (Gmail, iCloud, and your Gmail, Yahoo and AOL mailboxes). A reply quotes the original; a forward carries its attachments. The review shows what is answered, the quoted text and every file, and nothing goes until `/mailsend`.
- **Up to 30 recipients** (20 each in To, Cc, Bcc). A failed send says **NOT sent** and why; nothing is sent twice.
- **iCloud:** it can flag, archive and move messages by itself.
- **Attachments:** Office files, text, CSV, calendar files, saved emails, ZIP, pictures, video and PDF. A file from a received email can go into a new one.
- **Your Gmail, Yahoo and AOL mailboxes** can send too, with the app password you connected; Yahoo and AOL keep a copy in Sent.
- **Outlook, Hotmail:** read through `outlook_mail` in the browser signed in on your Mac or PC (English or Spanish pages): list, search, open (never a browser task). If no Outlook browser is open, it opens the saved Outlook login first.
- **Two Outlook mailboxes (0.59.2):** each answer names its mailbox; with both open, name one ("in my school Outlook") or it asks. A login that shows another mailbox than before is not read until you say which is right. Two personal accounts need separate Chrome profiles: `/manual machines`.
- **A school or work Gmail without app passwords (0.59.2):** Google card › **Read a Gmail with Google sign-in**. It only reads. If the school blocks the app, only its administrator can allow it.
- **Sign-in codes (0.59.2):** lists of emails hide a code that is in a subject. Ask for the code and you get it.
- **Writing in Outlook:** say "make a draft in Outlook", "reply to Ana's last email with this" or "forward it to …" and give the text. One card (`outlook_compose`) carries the whole text as a file; after your approval it is typed and Outlook keeps it as a draft. A reply or a forward opens under the message it answers. Recipients go on the same card as email addresses; a name alone is looked up first, or you are asked. "Change the To line of the open draft" works the same way. Sending is always its own card. A signature Outlook adds by itself is replaced by your text.
- The mailbox you name is the one read; if it cannot be reached, it says why and stops (it never swaps in another mailbox).
- Marking read or unread and moving to Junk it does by itself.
- `/emailsite SENDER SITE` says which website links in mail from SENDER belong to.

## Calendar, tasks, contacts
- Google Calendar: list, find free time, create and update your own events and reminders by itself. A change that notifies other people, and any deletion, comes as a card: `/calapprove`. "Remind me" sets a calendar pop-up plus an assistant reminder.
- Google on a new server: one card, Settings › Connections › Google (client, **Connect Google**, **Test Google**).
- Google Tasks: list, add, complete. Google Contacts and the iPhone contacts: search only; asks if several match.

## Text messages
Drafted like email; sent only after `/smssend`.

## Status
- Proven: Gmail and iCloud reading and drafting; sending after `/mailsend`; the Outlook reader in chat (Mac and PC); reading Gmail by app password on a new server (Dec 22).
- Not proven: Yahoo and AOL; Gmail sending with Google sign-in; a school Gmail by Google sign-in; Spanish Outlook pages and two Outlook mailboxes in 0.59.2 (tested on stand-in pages).
- Partly proven: Outlook inside background tasks; iCloud sending through relay 4, replies included (owner's server, Dec 23).
- Tested: long emails in parts (mail 0.9.8); trash; calendar changes.
- Tested, not yet run live: writing in Outlook in one step (`outlook_compose`: new, reply, reply all, forward, the open form; 0.58.5 hotfixes 10 and 11).
- Not proven: text messages; Outlook attachments.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "approval code does not match" | The draft changed or the line was cut | `/mailreview ID` and copy again |
| "expired" | More than 30 minutes passed | Ask for a fresh review |
| iCloud mail sends without the name or attachment | The relay is not connected | Ask the administrator to run the relay check |
| Outlook asks you to sign in | The browser profile is signed out | Sign in on that machine (`/homesignin outlook.office.com`) |
| "No Gmail account" | The Google connection lapsed | Ask the administrator to reconnect Google |
| Test send says the server cannot reach the outgoing mail server | Port 587 is blocked on this server | Gmail: sign in with Google (Settings › Connections). iCloud: the iCloud relay on your Mac |
| "That mailbox is not connected" | The mailbox id is wrong or it was disconnected | Accounts tab: connect it again; `mail_accounts` lists the ids |

## Limits
Outlook: reading, and drafts, replies and forwards of text (no attachments added, no sending without its own card); never sends without your code.
