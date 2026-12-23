---
title: Code map
product: core
release: 0.58.8
status: reference
audience: engineer
---
# Code map

| Path | What it owns |
|---|---|
| `integrations/web/` | The web broker: browsing and tasks, the dashboard (`dashboard*.py`), the vault's server side (`signin_vault.py`, `signin_vault_import.py`), agents (`agent_*.py`, `agents/builtin/`), memory and library, health, connectors (`connectors/*.json`), add-ons (`addons.py`), the work engine |
| `integrations/web/setup_*.py`, `machine_join.py`, `api_keys.py`, `phone_setup.py` | Setup without a terminal: the first-run setup page (`setup_wizard.py`), the Setup guide's fifteen parts and live checks (`setup_guide.py`), the root applier that makes the few changes needing root (`setup_core.py`), join codes, the API keys page, the Phone page |
| `integrations/web/i18n.py`, `page_i18n.py`, `page_lang.py`, `lang_rest.py`, `i18n/` | The owner's language: messages, web pages, approval rules on pages in Spanish, and the catalogues ([Languages](21-languages.md)). `i18n.mjs` is the same engine for the plugins |
| `integrations/web/signin_words.json`, `signin_words.py`, `integrations/browser-worker/signin_words.cjs` | Sign-in pages in Spanish: one table of phrases, read by the server's sign-in rules and by the vault's driver on the computer |
| `integrations/web-plugin/` | The gateway plugin for the web broker: tools, owner commands, the browser driver (`runner.cjs`), the manual (`manual/`) |
| `integrations/browser-worker/` | The worker for your Mac or PC, the vault's machine side and password import (`vault_machine.py`, `vault_import.py`), the installers (`dist/`), `bundle.py`, the Mac package (`macpkg/`) and the Windows installer's source (`winpkg/`) |
| `integrations/mail/`, `integrations/mail-plugin/` | Gmail and iCloud: the mail broker and its plugin |
| `integrations/voice/`, `integrations/voice-http/`, `integrations/voice-plugin/` | Phone calls: the gateway's voice settings, the HTTP side, the plugin |
| `integrations/builder/` | The relay that lets your computers pull work (`build-relay.py`) |
| `integrations/icloud-relay/` | An optional relay for sending iCloud mail |
| `integrations/oauth-relay/` | An optional relay that lets a group of servers share one Google sign-in client; it forwards the browser back and never sees a token |
| `integrations/apple-health/`, `integrations/google-output/` | Optional companions |
| `bin/` | The installer (`install.sh`, which also installs the `procurator` command), the terminal route for accounts and keys (`connect-*.py`, `set-*.sh`), registration (`machine.py`, `setup-builder.sh`), the fresh-install gate (`install-gate.sh`), release and guide tools |
| `docs/` | Install and setup guides, the engineering guide, the user guide's index, specs |
| `docs/site/` | The developer site and the landing page: `build.py`, the few site-only pages (`content/`), the landing page (`landing/`) |
| `.github/workflows/` | `tests`, `hygiene` (secrets and literals), `install-gate` (a fresh install on every push), `docs` (the site), `release` (the Mac package, installers and checksums on a tag) |
| `tests/` | Repository-level checks: release, export, installers, configuration |
| `compose*.yaml` | The gateway container: OpenClaw's own file (pinned) and local overrides |

Files owned by an add-on are listed in its manifest and are not in core.
