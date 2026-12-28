# Apple Notes from a Mac

A small companion for **one Mac user**. It lets your PROCURATOR server search and read the notes in the folders you pick, and, if you allow it, make a new note or add plain text at the end of one after you approve that exact text. It uses the Notes app on this Mac; it never signs in to iCloud and never opens icloud.com.

iCloud Reminders have a companion of their own: [README-reminders.md](README-reminders.md).

It is optional and separate from the home browser. A Mac that is only a home browser is never asked for notes. Without a companion, PROCURATOR gives you the draft or the search words to use in Notes yourself, and says that nothing was done.

## Install (at the Mac, as the user who uses Notes)

You need Notes with your iCloud account, Python 3.8 or later, and the PROCURATOR home browser worker for the same Mac user.

1. In Terminal, in this folder: `bash install.sh` (no `sudo`). It looks up what this Mac's Notes can be asked, runs its checks on made-up notes, and copies three files to `~/Library/Application Support/PROCURATOR/icloud-assets`. If a check fails, nothing is installed.
2. Pair it, with the Mac's name on your server and the one model that may read these notes:
   `python3 "$HOME/Library/Application Support/PROCURATOR/icloud-assets/companion.py" pair --mac mac --model MODEL`
   Add `--write` to allow new notes and added text. Choose your iCloud account and up to 10 folders (folders inside them are not included), and confirm that they are yours alone. It prints a code.
3. `python3 ~/Procurator/browser/browser_worker.py icloud-assets enable`, then `... icloud-assets diagnose`.
4. On the dashboard, under Accounts, "iCloud on your computers" (passkey sign-in): switch the part on, choose this Mac, type the code it shows and press Pair. Until then nothing is read.

### The macOS permission

macOS asks whether a program may control Notes: once for Terminal when you pair, and once for the program that runs the browser worker (usually shown as Python) at the first request. Allow both, or requests answer `permission`. To look or change: System Settings > Privacy & Security > Automation.

macOS gives this permission to the program, not to this companion. **While it is on for Python, any Python program of yours on this Mac can control Notes, without the limits below.** Switch it off there when you stop using this.

## Turn it off

In place of `companion.py`, use the full path from step 2.

| What | Command | Effect |
|---|---|---|
| Disable | `companion.py disable` (`enable` turns it on again) | Every new request is refused at once |
| Cut the pipe | `browser_worker.py icloud-assets disable` | The worker no longer starts the companion |
| Revoke | `companion.py revoke` | The folders and every reference are forgotten; pairing again gives new ones |
| Remove | `bash install.sh --uninstall` | Revokes and deletes the companion; then switch off the macOS permission |
| Look | `companion.py status` | What is paired, and whether it still holds |
| Test | `companion.py diagnose` | Made-up notes only; Notes is not started |

Your notes are not changed by any of these.

## What it does

| Request | Result |
|---|---|
| Folders | The names of the folders you picked |
| Search | Up to 20 notes with the words in their title or text, with a few words around them. It looks at up to 500 notes for 25 seconds, then says the list is cut short |
| Read | One note's plain text, by the reference a search gave |
| Create | A new note of plain text in one picked folder |
| Append | Plain text on a new line at the end of one note, by its reference **and** the revision that was read |

There is no delete, move, rename, share or edit of existing text. A title never identifies a note.

A write is checked three times: before you are asked, after you approved, and by the script that writes. If the note changed in between, the answer is `stale` and nothing is written. Afterwards the note is read again; `verified` means that it reads on this Mac exactly as you approved. **It does not say that iCloud has synced it.** If the end of a write was not seen, the answer is `unknown`: look in Notes before asking again.

## What it refuses

- Locked and shared notes, notes in a shared folder or in a folder inside one, and anything whose state Notes does not say. Their text is not read.
- Notes outside the picked folders or account, and any reference it did not give out itself. Another Mac, Mac user, iCloud account or model than the paired one.
- Adding text to a note that is more than plain lines, headings, bold and italic (`unsafe`). Notes takes a changed note back as a whole, as simple HTML, so attachments, check lists, lists, tables, links, underlining and colours could be lost. Words that start with `#` or `@` stop it too, since they may be tags or mentions. Make a new note, or paste the text yourself.

## Limits to know

- Notes tells scripts only part of a note's formatting. If a kind of formatting is missing from what it tells, the companion cannot see that it would be lost. **Do the formatting check below before you use `--write` on notes you care about.**
- Between the last check and the write there is a short moment in which an edit from another device could be overwritten. Do not edit the same note elsewhere while you approve.
- The companion reads which iCloud account the Mac uses from a settings file that Apple does not document. If macOS does not keep it there, pairing stops with a message.
- `pairing.json` can be read by any program you run as this Mac user. It holds no note text and no password.
- While it answers, browser tasks on that Mac wait.

## Status

**Not proven.** The rules, the protocol and the Notes script are tested on Linux with made-up notes and a stand-in for the Notes app. On GitHub's Macs the made-up checks pass and `install.sh` runs to its end. Nothing here has run with Apple Notes.

On the first Mac, use a new folder with notes made for this, and check:

1. `install.sh` ends with every check passed, and `pair` lists the right account and folders.
2. A search finds a note by its text. A locked note, a shared note and one in another folder are not found.
3. With `--write`: a new note and an added line appear once, look right on another device, and answer `verified`.
4. **Formatting:** one note each with a photo, a check list, a table, a link, coloured text, a tag, a drawing and a scan. Adding text must answer `unsafe` and leave every one as it was. If one is changed, pair again without `--write` and report it.
5. Edit a note after it was read, then approve adding to it: `stale`, and the edit is still there.
6. Refuse the macOS permission: `permission`. Sign in to another iCloud account: `mismatch`.
