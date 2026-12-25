---
id: admin
title: For the administrator: parts, install, deploy, settings, logs
audience: both
status: proven
keywords: [administrator, admin, install, deploy, update, upgrade, release, server, droplet, gateway, service, restart, logs, instance.env, settings file, peer check, worker installer, backup, rollback]
commands: [/webstats, /manual]
tools: [procurator_manual]
since: 0.30.0
---
The person who runs the server (the **administrator**, often the owner) does installs and deploys. The assistant never deploys, restarts or changes the server by itself.

## The parts
| Part | Where | What it does |
|---|---|---|
| Gateway (OpenClaw, pinned version) | Docker on the server | Telegram, the AI models, sessions, the plugins |
| procurator-web plugin and broker | Gateway + `procurator-web` service | Browser, tasks, missions, memory, dashboard, this manual |
| procurator-mail | Plugin + `procurator-mail` service | Gmail, iCloud, calendar, tasks, contacts, text messages |
| Voice plugin | Gateway | Phone calls |
| Browser workers | Your Mac and PC | Chrome with your sign-ins |
| Cloud browser | Outside service | Fallback for non-sensitive pages |

## Deploying a release
A server set up with the installer is updated by running the installer again and restarting the assistant: `/manual updating`. The steps below are for a server that is deployed from a release package.
1. Back up the deploy folder before replacing it.
2. Unpack the release package into the deploy folder.
3. Run, in order: `bash bin/deploy-procurator-web.sh`, `bash bin/deploy-procurator-mail.sh`, `bash bin/deploy-procurator-voice.sh`. Each runs its tests first and installs **nothing** if a test fails ("Send this output…").
4. Update each worker with its installer (Mac: `install-procurator-browser-mac.sh`; PC in Ubuntu: `install-procurator-browser-wsl.sh`).
5. Run `bash bin/test-deployment.sh` on the server; every line must pass.
6. In Telegram: `/webstats` answers (the owner-socket check), `/manual status` shows the new version.
A release is **deployed** only after step 5 passes, not when files are copied.

0.56.3 adds one step for a box set up before it: `sudo python3 bin/agent-models-config-update.py` (adds Claude Opus and Sonnet to the gateway's model list, so background-task verifiers can run on them; it never removes or changes a model; when the chat's model and its fallbacks are all on one provider and the box already uses a model of another, it adds that model as the last fallback), then restart the gateway. Check A03e reports it. A fresh install or a re-run of the installer does this by itself.

## Server commands (0.57.0)
On the server's console, as root. `sudo procurator help` lists them.

| Command | What it does |
|---|---|
| `sudo procurator passkey-link` | A one-time link (10 minutes) and its QR code, to add a dashboard passkey. Open it on the phone that will hold the passkey. A new link retires an unused earlier one |
| `sudo procurator setup-link` | A new one-time setup link (`--reconfigure` on a box that already has an owner) |
| `sudo procurator setup` | Every part of this server (keys, Telegram, passkey, computers, vault, email, phone…) and the next step for each; the same list as Dashboard › Setup and `/setup` (`/manual setup`) |
| `sudo procurator doctor` | The same with a live check of each part (HTTPS, the AI key, Telegram, mail) and the fix for a failure |
| `sudo procurator admin-key add 'KEY label'` | On a household server: the admin's login key; `admin-key list`, `admin-key remove LABEL` |
| `sudo procurator machine add NAME 'KEY'` | Registers a Mac or PC browser with the line its installer printed; `machine list`, `machine remove NAME` |
| `sudo procurator machine add NAME 'KEY' --builder` | Registers a PROCURATOR-X builder (the workbench box) with the line its installer printed, since 0.58.6; `machine remove NAME --builder` |
| `sudo procurator status` | The gateway container; also `start`, `stop`, `version` |

Never paste a setup link or a passkey link into a chat: whoever opens it first holds what it gives.

## Server settings (`/etc/procurator/instance.env`)
| Setting | Meaning | New installs |
|---|---|---|
| `PROCURATOR_RELAXED_DEFAULT=on\|off` | Open browser on by default | off |
| `PROCURATOR_TEST_SERVICES=on\|off` | Synthetic lab services (mock pharmacy and patient records) | off |
| `PROCURATOR_OWNER_PEER_CHECK=log` | Emergency only: logs instead of refusing when the owner-socket check misreads the gateway | absent |
After changing the file: `sudo systemctl restart procurator-web procurator-mail`.

## Logs
- `sudo journalctl -u procurator-web -n 200` and `sudo journalctl -u procurator-mail -n 200`.
- A worker: `python3 ~/Procurator/browser/browser_worker.py check` on that machine.

## Status
Proven: the deploy scripts and their test gate (every release since November). Tested: the owner-socket check and the two server settings (0.55.1). Not proven: a fresh install on a second server.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| Deploy says "Nothing was installed" | A test failed before install | Send the output to the developer; the box is unchanged |
| Every approval refused after a deploy, "owner check" in the log | The owner-socket check does not recognise the gateway (0.55.1 did this on a server whose gateway runs under two init processes; fixed in 0.55.2) | Add `PROCURATOR_OWNER_PEER_CHECK=log`, restart both services, report it |
| `/webstats` does not answer | The web service is down | `sudo systemctl status procurator-web`; read its log |
| Workers say "older driver" | Workers not updated | Run each machine's installer |
