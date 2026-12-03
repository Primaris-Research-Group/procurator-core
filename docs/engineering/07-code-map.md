---
title: Code map
product: core
release: 0.56.1
status: reference
audience: engineer
---
# Code map

| Path | What it owns |
|---|---|
| `integrations/web/` | The web broker: browsing and tasks, the dashboard (`dashboard*.py`), the vault's server side (`signin_vault.py`), agents (`agent_*.py`, `agents/builtin/`), memory and library, health, connectors (`connectors/*.json`), add-ons (`addons.py`), the work engine |
| `integrations/web-plugin/` | The gateway plugin for the web broker: tools, owner commands, the browser driver (`runner.cjs`), the manual (`manual/`) |
| `integrations/browser-worker/` | The worker for your Mac or PC, the vault's machine side, the installers (`dist/`) and `bundle.py` |
| `integrations/mail/`, `integrations/mail-plugin/` | Gmail and iCloud: the mail broker and its plugin |
| `integrations/voice/`, `integrations/voice-http/`, `integrations/voice-plugin/` | Phone calls: the gateway's voice settings, the HTTP side, the plugin |
| `integrations/builder/` | The relay that lets your computers pull work (`build-relay.py`) |
| `integrations/icloud-relay/` | An optional relay for sending iCloud mail |
| `integrations/apple-health/`, `integrations/google-output/` | Optional companions |
| `bin/` | The installer (`install.sh`), account and key setup (`connect-*.py`, `set-*.sh`), registration (`setup-builder.sh`), release and guide tools |
| `docs/` | Install and setup guides, the engineering guide, the user guide's index, specs |
| `tests/` | Repository-level checks: release, export, installers, configuration |
| `compose*.yaml` | The gateway container: OpenClaw's own file (pinned) and local overrides |

Files owned by an add-on are listed in its manifest and are not in core.
