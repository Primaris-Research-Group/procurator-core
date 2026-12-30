---
title: Add-ons and layers
product: core
release: 0.59.14
status: tested
audience: engineer
---
# Add-ons and layers

PROCURATOR core carries no add-on code. An add-on (PROCURATOR-X today, PROCURATOR-M later) is a manifest plus the files it lists, laid over an installed core.

## The manifest
`integrations/web/addons/<id>.json`:

| Field | Meaning |
|---|---|
| `id`, `title` | The add-on's name; `id` matches the file name |
| `requires` | `{"core": ">=0.59.14 <0.60.0", "layer_api": 1}`: the core releases it works with, and the layer interface it was written for. The older form, one release such as `"0.56.1"`, still means exactly that release |
| `files` | Every file the add-on owns, relative to the repository root |
| `connectors` | Connector manifests it ships (its tools, with their risk classes) |
| `plugin.modules` | Plugin modules, each exporting `addon` with `register`, card lines, boundary lines and manual sections |
| `broker.actions` | Owner-socket actions it handles (`"module:function"`) |
| `dashboard.*` | A views class, its hooks (init, API, pages, Overview items, attention items), a page script, menu tabs, sign-in return paths |

An add-on's own words in Spanish are two of its files, `i18n/es.<id>.json` and `i18n/pages_es.<id>.json`, read beside PROCURATOR's ([Languages](21-languages.md)).

Core reads the manifests present and nothing else; it never imports an add-on module by name. `integrations/web-plugin/addons.mjs` is generated from the manifests (`python3 integrations/web/addons.py generate`) and is empty in core.

## The layer interface
Core states `LAYER_API = 1` in `integrations/web/addons.py` and in `RELEASE.json` (`layer_api`). It goes up only when an extension point changes in a way an existing add-on would notice. Core decides whether it takes an add-on:

```bash
python3 integrations/web/addons.py accepts path/to/x.json
```

It answers `ok: …` (exit 0), or the reason it does not fit (exit 1): a release outside the range, or another layer interface.

## Installing an add-on
`install-x.sh` in the PROCURATOR-X repository, run on the box:
1. asks core (`accepts`) and stops before copying anything if core says no;
2. saves every file it will replace, and the list of files it adds, under `/var/lib/procurator/addon-backups/x-<time>/`;
3. copies the listed files;
4. re-runs core's installer in place, which finds the add-on, writes `EDITION=x`, regenerates the add-on list and the connector policy, checks them and restarts the services.

`install-x.sh --undo` puts back what the last install changed; `--remove` takes the add-on off. Tests: `tests/test_install_x.py` in PROCURATOR-X, run against a core checkout.

## Core without the add-on
Core's suites pass with every add-on file absent. Where a built-in agent would use an add-on's tools (Coding and PROCURATOR-X's builds), the agent lists them under `tools.layer_connectors`: present where the layer is installed, simply absent elsewhere. A check fails if a core file imports a file an add-on owns.

## Not in this release
- **Capabilities, context providers and conversation roles.** An add-on will name what it needs from core and is refused when it is missing, offer a view for a conversation to read, and say which tools each kind of conversation gets. They come with [two agents and shared context](22-two-agents-shared-context.md).
- **Add-on API v1:** more hooks, a fixture layer for tests, and signed add-on releases.
