# PROCURATOR and the PROCURATOR-X add-on

Since 0.46.1, PROCURATOR-X is an add-on in its own repository (`procurator-x`), laid over a PROCURATOR install it fits. It is not
a switch inside one tree and not a second full copy.

| | PROCURATOR | + PROCURATOR-X |
|---|---|---|
| Everything in the README feature list | ✓ | ✓ |
| Coding orchestrator: `build_prepare` (BUILD.md, model), `build_status`, `build_cancel`, `/buildapprove`, `/buildnote`, `/buildlog`, the Builds tab with its live log, Composer "coding" packets | — | ✓ |
| Builder worker for your Mac, your Windows PC or a separate workbench server (Claude Code or Codex) | — | ✓ |
| English and Spanish | ✓ | ✓, in the language the server already has |
| Box size | 8 GB | 8 GB |

## Installing

1. Install PROCURATOR first (`bin/install.sh` from the `procurator-core` repository), and finish its setup page.
2. Check out a PROCURATOR-X release on the box, and run `sudo bash install-x.sh` from it. It first asks PROCURATOR whether it
   takes this add-on (`python3 integrations/web/addons.py accepts ...`): the add-on names the core releases it works with
   (for example `>=0.59.14 <0.60.0`, the range of 0.3.15) and the layer interface it was written for (`layer_api`, 1 today), and core says yes or
   no. It then saves the files it replaces, copies the add-on's files, and re-runs the PROCURATOR installer in place so
   services restart with the add-on loaded. `install-x.sh --undo` puts back what the last install changed; `--remove` takes
   the add-on off.

## How core stays free of X

- An add-on is a manifest, `integrations/web/addons/<id>.json`, plus the files it lists. Core reads the manifests present and
  nothing else (`integrations/web/addons.py`); it never imports an add-on module by name.
- Extension points, the only ways in: owner-socket broker actions, a dashboard views class with init, API, page and Overview
  hooks, a page script, menu sections, sign-in return paths, plugin modules (each exporting `addon` with `register`, card lines,
  boundary lines and manual sections) and connector manifests. The list is at the top of `addons.py`.
- `integrations/web-plugin/addons.mjs` is generated from the manifests present. Core ships it empty.
- The edition follows the files: `install.sh` finds `addons/x.json` and writes `EDITION=x`; the connector gate still refuses
  x tools unless that is set.
- Core's test suites pass with every X file absent, and a check fails when a core file imports a file an add-on owns.

## Upgrading a box with PROCURATOR-X

Upgrade PROCURATOR first, then PROCURATOR-X if the new core is outside its range. The PROCURATOR installer stops, before it
restarts anything, when the add-on on the box does not fit the new release (its range or its layer interface). One-step upgrades of both are planned (distribution step D4).

## Adding a PROCURATOR-X feature

1. Put its files in the add-on's `files` list and, where it touches core, use an extension point. If none fits, add one to
   `addons.py` in core first, as a generic hook with its own test.
2. Tests that exercise X and live in a core test file run only when the add-on is installed
   (`unittest.skipUnless(addons.has('x'), …)`).
