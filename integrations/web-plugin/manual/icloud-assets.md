---
id: icloud-assets
title: iCloud on your computers: files, photos, Notes, Reminders, Find My
audience: both
status: tested
keywords: [icloud drive, icloud photos, apple notes, icloud reminders, apple contacts, find my, lost iphone, play sound, import from icloud, paired computer, helper, companion]
commands: [/icloudapprove, /icloudcancel, /icloudcheck]
tools: [icloud_status, icloud_files, icloud_import_preview, icloud_image_analyze, icloud_notes_read, icloud_notes_preview, icloud_reminders_read, icloud_reminders_preview, icloud_contacts_view, icloud_find_my]
since: 0.59.16
---
## What it does
Everything here is **off until you switch it on**, part by part, on the dashboard: Accounts, "iCloud on your computers". PROCURATOR never signs in to iCloud and never opens icloud.com.
- **iCloud Drive and photos (Windows PC):** find a file by name in the one folder you chose, or list the photos you picked by hand. One original can be copied into your Library.
- **Questions about a picture:** one question about one JPEG or PNG from the PC or your Library. Nothing is kept.
- **Apple Notes and iCloud Reminders (Mac):** search and read in the folders and lists you picked. Make a note, add text to one, or create, rename, reschedule, complete and reopen a reminder.
- **Apple Contacts:** a look, never a change, through the Apple account on the Accounts page.
- **Find My:** you get the steps and Apple's own link. You do it yourself; PROCURATOR cannot open or see Find My.

## How to use it
1. Add the computer as a home browser first (`/manual machines`).
2. Install the helper there: `integrations/icloud-assets/windows/README.md` for a PC, `integrations/icloud-assets/macos/README.md` for Notes and `README-reminders.md` beside it for Reminders. Pair it there with the model your chat uses. It shows a code.
3. Dashboard, Accounts, signed in with your passkey: **Switch on** the part, choose the computer, type the code, **Pair**.
4. Ask: "Find my lease in iCloud Drive", "Add milk to my shopping note", "Remind me in iCloud on Friday to call the bank".

**An import or a change always asks you first.** The review shows the whole content. Send its `/icloudapprove ID CODE` line within 10 minutes and it runs once. `/icloudcancel ID` drops it. Two new reminders are two reviews, each with its own line. A newer review for the same existing item replaces the older one and says so.

**Turn it off:** **Switch off** a part or **Remove** a computer. It counts at once, also for a review that still waits. What is already in your Library stays there.

## What the answers mean
- **Read back on your Mac:** the change is on that Mac. Whether iCloud has synced it is not known.
- **Not known whether this happened:** it is never repeated. Look yourself, then send `/icloudcheck ID`. Add the word done or not_done to say what you saw.

## Status
Tested with made-up files, notes and reminders only. **Not proven:** it has not run with a real iCloud account, on an owner's own PC or Mac, or unattended. The two programs built during installation (Windows helper, Reminders app) build on GitHub's Windows machines and Macs. If that step fails on yours, nothing is installed.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| "The code does not match what that computer offers now" | A typing error, or the choice on that computer changed | Look at the code there again |
| "That computer was set up for another model" | It is paired for one chat model only | Pair it there again with the model shown |
| "other chat model: pair again" | You changed the chat model since | Pair again, or change the model back |
| "This review is no longer valid" | 10 minutes passed, or the server restarted | Ask again |
| "an earlier action on the same item or place has no known end" | An earlier change was not confirmed | `/icloudcheck ID` for that one first |
| The assistant says the file is only in the cloud | Windows has not downloaded it | Say that it may download that one file |

## Limits
- Your own chat only: no packets, background tasks, groups or phone. A reply that used iCloud is not handed to an agent, not used in a build and not kept in chat memory. An imported file can be sent into this chat when you ask.
- Files up to 25 MB; pictures as JPEG or PNG. No shared items, no locked notes, nothing deleted or moved, no repeating reminders changed.
- When a computer is off or refuses, nothing else is tried in its place.
