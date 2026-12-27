# iCloud Drive and Photos from a Windows PC

A small helper for **one Windows user**. It lets your PROCURATOR server search one iCloud Drive folder you choose, see the photos you pick by hand, and read one item at a time. It never signs in to iCloud and never opens icloud.com: it reads the files that iCloud for Windows already keeps on the PC.

## Install (at the PC, as the Windows user who uses iCloud)

You need iCloud for Windows with iCloud Drive or Photos on, and the [browser worker](../../../docs/setup/add-a-windows-pc.md) on the same Windows account.

1. In a normal PowerShell window (not "as administrator"), in this folder:
   `powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1`
   Windows' own compiler builds the helper into `%LOCALAPPDATA%\PROCURATOR\icloud-assets`, and it runs its synthetic checks. If one fails, nothing is installed.
2. Pair it, with the PC's name on your server and the one model that may read these files:
   `& "$env:LOCALAPPDATA\PROCURATOR\icloud-assets\procurator-icloud-assets.exe" pair --pc pc --model MODEL --drive --photos`
   Choose one folder, pick up to 200 photos, and confirm that nothing in them is shared. It prints a code.
3. In Ubuntu: `python3 ~/Procurator/browser/browser_worker.py icloud-assets enable`, then `... icloud-assets diagnose`.
4. On the dashboard, under Accounts, "iCloud on your computers" (passkey sign-in): switch the part on, choose this PC, type the code it shows and press Pair. Until then every request is refused.

## Turn it off

| What | Command | Effect |
|---|---|---|
| Disable | `procurator-icloud-assets.exe disable` (`enable` turns it on again) | Every request is refused at once, also a transfer in progress |
| Cut the pipe | `browser_worker.py icloud-assets disable` in Ubuntu | The worker no longer starts the helper |
| Revoke | `procurator-icloud-assets.exe revoke` | The folder, the picks and every reference are forgotten; pairing again gives new ones |
| Remove | `install.ps1 -Uninstall` | Revokes and deletes the helper |
| Look | `procurator-icloud-assets.exe status` | What is paired, and whether it still holds |
| Test | `procurator-icloud-assets.exe diagnose` | Synthetic items and two temporary files of its own; your iCloud files are not opened |

Your iCloud files are never changed or deleted. What was already imported on your server stays there until you delete it there.

## What is bound

The PC's name, this Windows user on this PC, the iCloud registration Windows holds for the chosen folders, the scope's version, the chosen folder or photo set, and the model. If one of them changes, every request is refused until you pair again. There is no second source: when this one refuses or is offline, the answer is a refusal.

## What it refuses

- Anything outside the folder or the picks, and any reference it did not give out itself. Requests carry no paths and no commands.
- Links, junctions and files with two names. iCloud's own placeholders are recognised by their tag and accepted.
- Items Windows calls shared, **or does not call anything**, and files another person on the PC may read.
- Items over 25 MB, and items that changed since they were listed.
- Items that are only in the cloud, unless that one item was asked for with a download. Windows then has 45 seconds; otherwise the answer is `not_local`. A downloaded file stays on the PC, as when you open it yourself.

## Limits to know

- iCloud for Windows does not document how it tells Windows that an item is shared. The helper trusts Windows' own "shared" properties and your confirmation when pairing. **Do not choose a folder you share with someone.**
- Any program you run as the same Windows user could also start the helper; it could already read the same files itself.
- While it downloads one item, browser tasks on that PC wait.

## Status

**Not proven.** The rules and the protocol are tested on synthetic items, and the source builds and passes its made-up checks on GitHub's Windows Server 2022 and 2025. It has not run on a person's PC or with iCloud for Windows. If `install.ps1` stops at the build, nothing is installed. On the first PC, check: `install.ps1` ends with every check passed; `pair` finds the iCloud folders; a private file is found and a shared one is not; a cloud-only file answers `not_local`, then downloads when asked; signing in to another iCloud account refuses everything.
