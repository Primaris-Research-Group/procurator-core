# iCloud Reminders from a Mac

A small companion for **one Mac user**. It lets your PROCURATOR server show the reminders of the lists you pick and, if you allow it, make a reminder, change a title or a date, complete one and reopen one, each after you approve that exact change. It uses EventKit, Apple's own way to Reminders, on this Mac. It never signs in to iCloud and never opens icloud.com.

It is separate from the home browser and from [Apple Notes](README.md): its own install, pairing, switch and macOS permission. Without it, PROCURATOR gives you the title and date to enter in Reminders yourself and says that nothing was done. It never uses its own tasks, a calendar or CalDAV in place of Reminders.

## Install (at the Mac, as the user who uses Reminders)

You need macOS 14 or later, Reminders with your iCloud account, Python 3.9 or later, Apple's command line tools (`xcode-select --install`) and the PROCURATOR home browser worker for the same Mac user.

1. In Terminal, in this folder: `bash install-reminders.sh` (no `sudo`). It checks the companion on made-up reminders, builds the small app "PROCURATOR Reminders" from `Reminders.swift` on this Mac, runs the app's date checks, and copies both to `~/Library/Application Support/PROCURATOR/icloud-reminders`. If anything fails, nothing is installed.
2. Pair it, with the Mac's name on your server and the one model that may read these reminders:
   `python3 "$HOME/Library/Application Support/PROCURATOR/icloud-reminders/reminders.py" pair --mac mac --model MODEL`
   Add `--write` to allow changes. macOS asks whether "PROCURATOR Reminders" may use your reminders: allow full access. Choose up to 10 lists and confirm that they are yours alone. It prints a code.
3. `python3 ~/Procurator/browser/browser_worker.py icloud-assets reminders enable`, then `... icloud-assets reminders diagnose`.
4. On the dashboard, under Accounts, "iCloud on your computers" (passkey sign-in): switch the part on, choose this Mac, type the code it shows and press Pair. Until then nothing is read.

### The macOS permission

It belongs to the app "PROCURATOR Reminders", not to Python or Terminal, and covers all your reminders: macOS has no permission for one list. The limit to your lists is the companion's. **Any program you run as this Mac user could start the app and use its permission** for what the app can do (read, create and change; it cannot delete). Building it again may make macOS ask again. To look or change: System Settings > Privacy & Security > Reminders.

## Turn it off

In place of `reminders.py`, use the full path from step 2.

| What | Command | Effect |
|---|---|---|
| Disable | `reminders.py disable` (`enable` turns it on again) | Every new request is refused at once |
| Cut the pipe | `browser_worker.py icloud-assets reminders disable` | The worker no longer starts the companion |
| Revoke | `reminders.py revoke` | The lists and every reference are forgotten; pairing again gives new ones |
| Remove | `bash install-reminders.sh --uninstall` | Revokes and deletes the companion and its app; then switch off the macOS permission |
| Look | `reminders.py status` | What is paired, and whether it still holds |
| Test | `reminders.py diagnose` | Made-up reminders only |

Your reminders are not changed by any of these.

## What it does

| Request | Result |
|---|---|
| Lists | The names of the lists you picked |
| List | Up to 50 reminders of one list: open, completed or all; by words in the title, by kind of due date, by days |
| Read | One reminder, with its notes, by the reference a list gave |
| Create | A title and, if wanted, a due date, in one picked list |
| Edit, reschedule | A new title, or a new due date |
| Complete, reopen | One reminder |

A due date is **none**, **a day** (`2027-01-11`), or **a time** to the minute with its zone and offset (`2027-01-11T09:00:00-05:00`, `America/New_York`). Nothing is guessed:

- An offset that is not the zone's own at that moment, and a time that the clocks skip in spring, are refused.
- Of the hour that comes twice in autumn, only the first can be used. Reminders keeps the clock time and the zone, not the offset, so the second would come back as the first.
- A reminder made elsewhere may have a time without a zone. It is shown as `floating`.

Every change names the reminder by its reference **and** the revision that was read. It is checked before you are asked, after you approved, and by the app that writes; if the reminder changed in between, the answer is `stale` and nothing is written. Then it is read again: `verified` means that this Mac shows exactly what you approved, and that notes, alerts, priority, links and dates that were not part of the change are as they were. **It does not say that iCloud has synced it**; EventKit does not tell. If the end of a write was not seen, the answer is `unknown`: look in Reminders before asking again.

## What it refuses

- Shared lists, and any list that does not plainly say it is not shared.
- Every change to a repeating reminder (`unsafe`). It is shown, marked as repeating.
- Deleting, moving, taking a due date away, changing notes, alerts, priority, repetition or lists. There is no such request.
- Lists you did not pick, accounts that are not your one iCloud account on this Mac, and another Mac, Mac user, iCloud account or model than the paired one.

## Limits to know

- **Apple does not document how a program can tell a shared list.** The app asks EventKit for an undocumented value (`sharingStatus`). Where macOS does not have it, pairing stops and nothing can be used. Where macOS has it but gives a wrong answer, only your own confirmation at pairing protects a shared list. Do check 4 below.
- Alerts stay as they are, also when the date moves: an alert at a fixed time keeps the old time. A new reminder gets no alert of its own; whether Reminders notifies you at its due time is up to Reminders.
- EventKit does not show tags, flags, subtasks, pictures or sections, so the companion cannot see whether a change left them alone. Check 3 below looks at that.
- The account has to be called "iCloud" on this Mac, as macOS names it. If you renamed it, pairing finds none.
- For the seconds one request takes, its request and answer (titles and notes included) are two files in a private temporary folder of your Mac user. They are deleted at once; after a crash macOS clears them.
- `pairing.json` can be read by any program you run as this Mac user. It holds no reminder and no password.

## Status

**Not proven.** The rules, the protocol and the companion are tested on Linux with made-up reminders and a stand-in for the app. On GitHub's Macs the app compiles, `install-reminders.sh` runs to its end and the made-up checks pass. Nothing here has run with EventKit or with iCloud. If the build stops on your Mac, nothing is installed.

On the first Mac, before pairing with lists you care about:

1. `install-reminders.sh` builds the app and every check passes.
2. Make an empty iCloud list called `PROCURATOR TEST`, then run `python3 disposable_list_test.py` in this folder. It writes only into that list, only after you type TEST, and asks you to add two reminders by hand. Every line must say PASS.
3. Look at the reminders it made, also on another device: right dates and times, and the one it renamed still has its note, flag, tag, alert and subtask. Then delete the list yourself.
4. **Sharing:** share a list with somebody, then run `pair`. The shared list must not be offered. Pair with a private list, share it afterwards: every request for it must answer `denied`. If either fails, revoke and report it.
5. Refuse or take away the macOS permission: `permission`. Sign in to another iCloud account: `mismatch`.
