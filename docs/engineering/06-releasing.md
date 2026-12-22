---
title: Releasing
product: core
release: 0.57.5
status: tested
audience: engineer
---
# Releasing

## Two repositories
| Repository | Holds | Tag |
|---|---|---|
| `procurator-core` | The assistant: brokers, plugins, dashboard, workers, installer, guides | `vX.Y.Z` |
| `procurator-x` | The PROCURATOR-X add-on: its files, `install-x.sh`, its tests | `vX.Y.Z`, with the core range it works with |

## Versions
The product version is the web plugin's. `bin/release.py write` writes `RELEASE.json` from the tree (plugin versions, worker and driver constants, the layer interface); `bin/release.py check` fails when `RELEASE.json` disagrees with the tree. Nothing in it is typed by hand except the channel and the date.

## The gates a release passes
1. **Every suite** (chapter 5), on the tree that is released.
2. **No owner values:** the maintainers keep a private list of their own names, addresses, hosts and accounts; the release tree must contain none of them.
3. **No personal literals:** `python3 bin/release.py literals` finds public IP addresses outside the documentation ranges, consumer mailboxes outside example domains, home-folder paths and chat ids in runtime code.
4. **No secrets:** gitleaks over the whole history, with `.gitleaks.toml` allowing only the obviously fake keys in tests and published sample data.
5. **Fresh derived files:** the connector policy, the installers and `RELEASE.json`.
6. **A fresh install (0.57.0).** `bin/install-gate.sh` pipes the installer into `bash` on a machine that has never run PROCURATOR and checks that it ends in a working setup link, a healthy gateway, and working `procurator passkey-link` and `procurator machine add`, then runs the installer a second time as an upgrade and a third time in Spanish. The `install-gate` workflow does this on a hosted Ubuntu 24.04 runner on every push. Before a release, also run it once on a new server at your provider, which is where provider quirks show: `bash bin/install-gate.sh --ssh root@NEW_SERVER --branch THE_RELEASE_BRANCH`, then destroy the server. A release is not published with either run failing. The maintainers' own boxes are never installed from scratch, so this gate is the only thing that exercises the first-install path; it exists because the first member install found three faults there in one evening.

CI runs 1, 3, 4, 5 and the hosted half of 6 on every push.

## What a tag publishes
`.github/workflows/release.yml` runs when a `vX.Y.Z` tag is pushed or a release is published (and by hand for an existing tag). It builds `PROCURATOR-for-Mac.pkg` on a macOS runner (`integrations/browser-worker/macpkg/build-mac-pkg.sh --unsigned`, which checks the Node.js and Python it bundles), then attaches to the GitHub release: the Mac package, `PROCURATOR-for-Windows.cmd`, the two shell installers and `SHA256SUMS.txt`, with the release's `CHANGELOG.md` entry as its notes. The download links on the site point at `releases/latest/download/…`, so they always give the newest release.

`main` only ever holds releases, so `install.sh --repo …` always installs the newest one. The installers are **unsigned previews**: signing and notarizing them is the next step, and until then each release's checksums are the way to check a download.

## How the first releases were made
The first commits of both repositories were exported from the maintainers' working tree behind those gates (`bin/export_release.py`: an allow-list of paths, reviewed rewrites of owner values, the denylist as the last gate, one edition at a time). The source clean-up continues behind it; when it is done, releases are cut from the repositories directly and the export step is retired.

## The guides
`python3 bin/build_guides.py` builds the user, setup and engineering guides as branded HTML and, where Chrome is installed, PDF, from the manual and `docs/`. `--check` fails on a page without a title, product or status, a broken link or a missing image.

## The developer site
`docs.primaris-research.org/procurator/` is built from the same files by `docs/site/build.py`: the user guide from the manual, the setup and engineering guides from `docs/`, a few site pages from `docs/site/content/`, and reference pages (commands, tools, connectors, agents, versions, messages) generated from the release tree. The build fails on a broken link or anchor, a page without a proof level, a command or tool a topic names that is not registered, a tool no connector declares, anything loaded from another host, a real-looking e-mail address, phone number or IP address, and (with `--denylist`) an owner value. `.github/workflows/docs.yml` builds it on every pull request that touches the docs or the manual, and deploys it to GitHub Pages on every push to `main` that touches them (`main` only ever holds releases); a deploy can also be started by hand.

## The product home
`procurator.primaris-research.org` is the landing page on a host of its own. `docs/site/build.py --landing-only` builds that one page with its own fonts, logo, clips and screenshots and with absolute links into the documentation; the `procurator-site` repository runs it from this repository's `main` and deploys it to GitHub Pages. `docs/site/landing/home.json` names the home; with `"live": true` the root of the documentation site forwards there and keeps the `#anchor`, and every deeper page stays where it is.

## Not in this release
Signed and notarized installers, signed release archives, and `procurator upgrade`.
