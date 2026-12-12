# PROCURATOR for Mac: the installer package (0.57.4, plan B2/B5)

One `.pkg` for new users. It brings Node.js, Python, the Python `cryptography` package and the browser-driver libraries
(playwright-core, pdfjs-dist), so nothing has to be installed first: no Homebrew, and no Command Line Tools prompt. Google
Chrome is the one thing the user installs.

## What the package does on a user's Mac
1. Puts everything in `/Library/Application Support/PROCURATOR/`, owned by root and read-only for everyone else. Only the
   runtime for that Mac's processor is kept (Apple silicon or Intel).
2. Opens a Terminal window, **Set Up PROCURATOR**, as the signed-in user. It runs the same setup as the shell installer, using
   the package's own Node and Python:
   - the worker goes in `~/Procurator/browser`;
   - the LaunchAgent starts at login;
   - the user pastes the dashboard's join line and approves the Mac once on the phone.
3. Running the package again updates it and keeps the Mac's connection and sign-ins; it does not ask for a join line again.

## Build (on a Mac, as yourself)
Needs Apple's command-line tools (`xcode-select --install`) and, for a signed package, both certificates in your login
keychain: **Developer ID Application** and **Developer ID Installer**. For notarizing, it also needs the keychain profile
`procurator-notary` (`xcrun notarytool store-credentials`).

```
bash integrations/browser-worker/macpkg/build-mac-pkg.sh               # sign, notarize, staple
bash integrations/browser-worker/macpkg/build-mac-pkg.sh --no-notarize # sign only
bash integrations/browser-worker/macpkg/build-mac-pkg.sh --unsigned    # no certificates; to test the build
```
The result is `macpkg/out/PROCURATOR-for-Mac-<version>.pkg` plus `.sha256`.

## Checks
- **Node.js:** each download is checked against nodejs.org's checksum. The program's Apple signature must be valid, from the
  Node.js/OpenJS Foundation and built with the hardened runtime.
- **Python:** each download is checked against the Astral release's checksum.
- **The lock file:** the first build writes `mac-pkg.lock` with versions, checksums and the Node signer's team. Keep it: every
  later build must match it, and a change stops the build. To move to newer versions on purpose, delete the lines you want
  renewed.
- **Signing:** every Python program and library is re-signed with your Developer ID (hardened runtime, timestamp). Python
  gets only the entitlement for writable-executable memory (ctypes/cffi), and library validation stays on.
- **Node:** keeps the Foundation's signature. If Apple's notary service refuses that, run the build again with
  `RESIGN_NODE=1`.

## Publisher
The Apple account is an individual enrollment, so the signature shows the developer's own name. Showing
"Primaris Research Group" needs an organization enrollment (D-U-N-S number).
