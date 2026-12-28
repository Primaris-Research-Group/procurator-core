---
title: iCloud on the owner's computers
product: core
release: 0.59.16
status: tested
audience: engineer
---
# iCloud on the owner's computers

The `icloud-assets` connector: iCloud Drive files and picked photos from a Windows PC, Apple Notes and iCloud Reminders from a Mac, a read-only look into Apple Contacts, and the steps for Find My. It ships **switched off**. PROCURATOR never signs in to iCloud, never opens icloud.com and has no other source to fall back to.

**What is proven: nothing on a real device.** The tests run Core's own code against made-up computers. See the matrix below before you call any part working.

## The way of a request

| Step | Where | What it decides |
|---|---|---|
| 1. Tool | `integrations/web-plugin/icloud-assets.mjs` | The ten tools exist only in the owner's own chat. The plugin says which session asks; the model cannot |
| 2. Action gate | `connectors/icloud-assets.json`, `connector-policy.json` | Only the ten declared actions pass on the tools socket |
| 3. Door | `integrations/web/icloud_connector.py` | The owner's chat, the owner's switch for this part, a paired computer. Fences names, titles and text |
| 4. Rules | `integrations/web/icloud_assets/` | Scope, revision, account and model against the owner's pin, before and after |
| 5. Transport | `lanes.py`, the relay (unchanged), `browser_worker.py`, `icloud_assets_bridge.py` | One bounded frame per job on the computer's existing pull lane |
| 6. Native | `integrations/icloud-assets/windows`, `integrations/icloud-assets/macos` | The folder, photos, notes folders or lists picked at that computer |

`broker.py` knows only `icloud_connector.py`. Nothing in the `icloud_assets` package is an action by itself, and a test keeps it so.

## The ten tools

| Tool | Risk | Does |
|---|---|---|
| `icloud_status` | read | What is on, which computers are paired and online. From the server's own files |
| `icloud_files` | read | Finds Drive files by name; lists the picked photos |
| `icloud_import_preview` | draft | Stages one original privately and sends the owner a review |
| `icloud_image_analyze` | read | One question about one JPEG or PNG: text recognition and the chat's selected model |
| `icloud_notes_read` | read | Folders, search, one note |
| `icloud_notes_preview` | draft | Review for a new note, or text added to one |
| `icloud_reminders_read` | read | Lists, one list with filters, one reminder |
| `icloud_reminders_preview` | draft | Review for create, edit, reschedule, complete, reopen |
| `icloud_contacts_view` | read | The fields asked for, through the existing CardDAV connection |
| `icloud_find_my` | draft | Sends the owner Apple's link and the steps |

There is no tool that imports, writes or approves. The commit runs only for `/icloudapprove ID CODE` on the approval socket, through the one gate in [Approvals](08-approvals-and-risk-classes.md). `/icloudcancel` and `/icloudcheck` use the same socket.

## Switches and pairing

- `state/icloud-assets/switches.json` (mode 600) holds six switches: `files`, `images`, `notes`, `reminders`, `contacts`, `find_my`. Missing or unreadable means off. A picture from the PC needs `images` and `files`.
- Dashboard, Accounts, "iCloud on your computers" (`dashboard_icloud.py`): `GET icloud`, `POST icloud/switch`, `icloud/pair`, `icloud/unpair`. Switching on and pairing need a passkey session; switching off and removing do not. None of these is a broker action, so neither socket reaches them.
- To pair, the owner types the code shown at that computer. The server asks the computer again and stores the binding only when the code of what it offers now is the same and its model is the chat's model.
- Off or removed counts at once: for the next call, for a read in progress, and in the last moment before an approved write.

## What was read stays in the owner's chat (0.59.16)

The later releases gave a reply's content new ways out of the chat. Each of them asks first:

| Way out | Guard |
|---|---|
| "Assign an agent" after a reply over budget (0.59.11) | `assign.mjs` asks `usedIcloud()`: nothing is saved for an agent |
| Takeover by a second request (0.59.10, off by default) | `takeover.mjs`: the reply is left to finish |
| A reply past the chat's time limit moves to background work | `deepwork.mjs`: it does not |
| Chat memory and its nightly summary (another model may write it) | `recall.mjs`: the reply is not recorded, whatever `/healthpolicy recall` says |
| A Library file as reference for a code build (0.59.8) | `Library.reference()` refuses an import |
| A Library file into the chat (0.59.13) | `library_reader()`: found and sent only when the owner's own chat asks, on the granted model |

`usedIcloud()` (`icloud-assets.mjs`) knows a reply by the tool's name and by the mark `icloud_private` in a result. The broker sets the mark on `library_search` and `library_read` when they show an import.

## Proof matrix

| Part | Unit tests on Linux | Built and started on the device | With a real Apple account | Unattended |
|---|---|---|---|---|
| Broker, gate, approvals, Library import | Pass, with made-up data | Untested on a live server | Untested | Untested |
| Plugin: ten tools, three commands | Pass: the real `index.mjs`, a stub SDK, stand-in sockets | Untested in a live gateway | n/a | Untested |
| Dashboard card, English and Spanish | Pass over HTTP; passkey simulated | Untested in a browser | n/a | n/a |
| Windows: iCloud Drive, photos | Rules and protocol pass with a stand-in helper. The C# compiled once with Mono on Linux and its made-up checks passed there | GitHub's Windows Server 2022 and 2025: builds with Windows' own compiler, its made-up checks pass, `install.ps1` parses. Pairing on a person's PC: untested | Untested | Untested |
| Mac: Apple Notes | Real companion and `notes.js` pass against a stand-in for Notes | GitHub's Macs: made-up checks pass, installs and uninstalls. The Notes app was not opened | Untested | Untested |
| Mac: iCloud Reminders | Real companion passes against a stand-in for the app | GitHub's Macs: the app compiles, is signed, installs, passes its made-up checks and uninstalls. EventKit was not asked | Untested | Untested |
| Apple Contacts | Pass against a made-up CardDAV server | n/a | Untested | Untested |
| Find My card | Pass: text, link, claims | Untested in Telegram | Steps not checked against Apple's page | n/a |
| Picture questions | Pass with a stand-in for the model and text recognition | Untested | Untested | Untested |
| Isolated browser flows (`tests/icloud_lab/ui.test.cjs`) | All twelve pass in a sandboxed Chrome 159 with Playwright 1.64.1 on the workbench. Without a browser ten of them skip, and CI does not run the file | n/a | Never: synthetic pages only | n/a |

## Run the tests

```bash
PROCURATOR_NO_KEYS=1 python3 -m unittest discover -s tests -p "test_icloud_assets*.py"
cd integrations/web && PROCURATOR_NO_KEYS=1 python3 -m unittest test_icloud_approvals_broker test_dashboard_icloud test_connectors
node --test integrations/web-plugin/icloud-assets.test.mjs
PROCURATOR_TEST_CHROME=/path/to/chrome PROCURATOR_PLAYWRIGHT_PATH=/path/to/playwright-core node --test tests/icloud_lab/ui.test.cjs
```

The last one passes with ten tests skipped when Chrome is missing. That is not evidence for the browser flows.

## Compile before merge

The workflow `icloud-assets-native.yml` does this on GitHub's Macs and Windows machines whenever these files change. To do it on a computer of your own: these commands pair nothing, install nothing and open no iCloud data. They use the installers' own compiler options; a test compares them.

**On a Mac** (macOS 14 or later, Apple's command line tools), in `integrations/icloud-assets/macos`:

```bash
out=$(mktemp -d)
xcrun swiftc -swift-version 5 -O -module-name ProcuratorReminders -target "$(uname -m)-apple-macos14.0" -o "$out/check" Reminders.swift && "$out/check" check
python3 -I -B reminders.py diagnose
python3 -I -B companion.py diagnose
```

**On a Windows PC**, in a normal PowerShell window, in `integrations\icloud-assets\windows`:

```powershell
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$out = "$env:TEMP\procurator-icloud-assets-check.exe"
& $csc /nologo /codepage:65001 /langversion:5 /optimize+ /target:exe "/out:$out" /r:System.Security.dll /r:System.Web.Extensions.dll /r:System.Windows.Forms.dll Engine.cs WindowsStore.cs Program.cs
if ($LASTEXITCODE -eq 0) { & $out diagnose }
```

It counts only when the compiler reports no error and every check line says PASS. Record the commit, the system and compiler versions and the output in the pull request, then change the matrix above and the Status part of that guide. A build proves the build: access to Reminders, Notes, iCloud for Windows and a real account stays untested until "Accept it on a device" is done.

## Say this in the pull request

The description must carry this text until a line of it is no longer true. Passing goal checks do not replace it: they run on Linux against stand-ins.

> **Built on GitHub's Macs and Windows machines, not used on a person's device.**
> - `Reminders.swift` compiles on GitHub's Macs and both Mac installers run there. Nobody has given it access to Reminders.
> - The Windows helper builds and passes its made-up checks on GitHub's Windows machines. `install.ps1` was only parsed there: it has not run to its end, and nothing was paired with iCloud for Windows.
> - The Apple Notes companion passed its made-up checks on a Mac. It has not opened Notes.
> - So the Windows source (g1), Apple Notes (g4) and iCloud Reminders (g5) are shown only against stand-ins. No real Apple account, live server or unattended run was used for any part.
> - Every part is off until the owner switches it on. Before merge: see that the workflow `icloud-assets-native.yml` passed on the last commit, and accept the gaps above knowingly.

## Review it in parts

The change is too large to read at once. It divides into ten parts, each on top of the one before; the last equals the whole. Nothing new reaches the owner's chat before part 9: no tool, command or dashboard card exists until then. Parts A, 2 and 3 do change code that already runs, so read those first and closest.

| Part | What to read | Look for |
|---|---|---|
| A. Contacts search, alone on `main` | `accounts_tools.py`, its test, the capability texts | Digits of two numbers never join into one match |
| 1. Windows source | `icloud_assets/windows.py`, `policy.py`, `icloud_assets_bridge.py`, `icloud-assets/windows/` | Scope and revision before and after; bounded frames |
| 2. Library import | `library.py`, `broker.py`, `imports.py`, `staging.py`, `extract.py`, `drive_mirror.py` | Who can read a private original: chat, packets, mirror, captions, index |
| 3. Picture questions | `analysis.py`, `pictures.py`, `look.py` | No metadata leaves; no second model |
| 4. Apple Notes | `companion.py`, `mac.py`, `icloud-assets/macos/companion.py`, `notes.js` | Locked, shared and stale notes refused |
| 5. Reminders | `reminders.py`, `rules.py`, `Reminders.swift` | Dates across clock changes; recurrence untouched |
| 6. Contacts view, Find My card | `contacts.py`, `find_my.py` | Bounded fields; no claim that anything was done |
| 7. Approvals | `once.py`, `approvals.py`, `lanes.py` | One decision, one effect; an unknown end is never repeated |
| 8. Browser lab | `tests/icloud_lab/ui.cjs`, `ui.test.cjs`, `test_icloud_assets_workflow.py` | Test pages only |
| 9. Connector | `icloud_connector.py`, manifest and policies, plugin, dashboard, guides | Off by default; the commit is not on the tools socket |

Approvals come after the sources because `approvals.py` calls the import and both Mac adapters. The installers in `browser-worker/dist` are generated: parts 1, 4 and 5 each rebuild them, and nobody needs to read those lines.

## Accept it on a device

Use test data only, with the owner present. Record the commit, the system version and each result.

1. **Before:** back up `state/`. Check that `icloud_status` shows every part off.
2. **Windows:** follow [the PC's guide](../../integrations/icloud-assets/windows/README.md): `install.ps1`, `diagnose`, pair a folder with made-up files. Switch on `files`, type the code. Find a file, import it, compare its SHA-256. Refuse a second one. Ask for a shared file and a file only in the cloud.
3. **Mac, Notes:** follow [its guide](../../integrations/icloud-assets/macos/README.md), with every formatting check in it, on a new folder.
4. **Mac, Reminders:** follow [its guide](../../integrations/icloud-assets/macos/README-reminders.md), with `disposable_list_test.py` on a list made for this.
5. **Pair again while an end is unknown:** every further change on that Mac is held until `/icloudcheck ID done` or `not_done`. A new pairing gives each note and reminder a new reference, so nobody can tell which one it was.
6. **Both:** pull the network cable after an approval. Expect "not known whether this happened", no second write, and an answer from `/icloudcheck`.
7. **Contacts and Find My:** look up one made-up contact. Open the card's link by hand and compare the steps with what Apple shows, in both languages.
8. **Take it away:** remove each computer, then ask again. Expect a refusal or a handoff.

## Roll back

1. **At once, no release:** dashboard, Accounts, switch every part off. Open reviews can no longer run.
2. **Remove access:** remove each computer there. At the computer: `revoke`, then the uninstall line of its guide. On a Mac, take away the Automation and Reminders permissions.
3. **Remove the code:** go back to the release before. The earlier broker does not know the ten actions and refuses them. `state/icloud-assets/` is then unused: keep `approvals.sqlite3` while any action has an unknown end, because it is what stops a repeat.
4. **What stays:** files already imported stay in the Library, and a release before 0.59.16 does not know that they are private: it shows them to tasks and helpers like any upload. Delete them in the Library before going back. Notes and reminders already written stay in iCloud; nothing here undoes them.

## Known limits

- A file of up to 25 MB can take longer than the plugin waits (170 seconds). The review still arrives in the chat, or nothing happens.
- Which computer a tool uses is chosen among paired ones only; there is one folder and one photo set per PC.
- The chat model is part of the pairing. Changing it (`/ai`) ends access until the computer is paired again.
- What was read stays in the conversation. After `/ai` the next model gets the same conversation; `/new` starts one without it.
- Whether a reply used iCloud is judged for the current reply only. Words the assistant wrote in an earlier reply are ordinary conversation.
