---
title: Upgrade, back up, uninstall
product: core
release: 0.57.5
status: tested
audience: admin
---
# Upgrade, back up, uninstall

Upgrading is one command you already know: the installer, run again. Backing up is a plain copy. Single commands for these jobs (`procurator upgrade`, `backup`, `rollback`) and an **Update** button on the dashboard are **Not in this release**.

## Upgrade

**Installed with the installer:** run it again. It takes the newest release from the repository, keeps `.env`, `config/` and `state/`, regenerates what is derived, and restarts the services:

```bash
sudo bash /opt/procurator/bin/install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git
```

If a file you edited by hand is also changed by the update, the installer stops before changing anything, names the file and prints the commands to keep a copy and take the update.

From a release archive instead (a server without access to GitHub):

```bash
mkdir -p /root/procurator-core-new && tar xzf procurator-core-<release>.tar.gz -C /root/procurator-core-new
cd /root/procurator-core-new && sudo bash bin/install.sh --local
```

Then update each computer: download its installer again and run it ([Download the installers](downloads.md)). It keeps the computer's connection, its vault pairing and your sign-ins, and does not ask to join again. The dashboard's **Machines** page says *update needed* until you do. Finish with [Check your install](check-your-install.md).

**Deploying a release package by hand** (how the reference box is updated): back up the deploy folder, unpack the package over it, run the three deploy scripts in order, update the workers, and run `bin/test-deployment.sh`. Each deploy script runs its tests first and installs nothing if one fails. The full sequence is in [For the administrator](../../integrations/web-plugin/manual/admin.md).

> **What deployed means.** A release is deployed only after `bin/test-deployment.sh` passes on the server, not when the files are copied.

## Back up

Everything that is yours lives in these places on the server:

| Path | What | Notes |
|---|---|---|
| `/opt/procurator/.env` | Keys, the bot token, the gateway token | Mode 600 |
| `/opt/procurator/secrets/` | App passwords, OAuth tokens, the library key | Mode 600 files |
| `/opt/procurator/state/` and `/var/lib/procurator-*` | Memory, library, tasks, activity, the vault's sealed entries | The library can be encrypted at rest; see [Data](../engineering/11-data-and-retention.md) |
| `/etc/procurator/instance.env` | Domain, edition, time zone, owner settings | |

A plain copy while the services are stopped is a consistent backup:

```bash
sudo systemctl stop procurator-web procurator-mail
sudo tar czf /root/procurator-backup-$(date +%Y%m%d).tgz /opt/procurator/.env /opt/procurator/secrets /opt/procurator/state /var/lib/procurator-* /etc/procurator
sudo systemctl start procurator-web procurator-mail
```

Keep the archive somewhere other than the server. It holds credentials: treat it like a password. If library encryption is on, back up its key separately (`sudo python3 /opt/procurator/integrations/web/libcrypt.py export`).

The vault's passwords are not on the server in usable form: each is sealed for one paired computer. Losing a computer means saving those logins again from the dashboard.

## Uninstall

```bash
cd /opt/procurator && sudo docker compose down
sudo systemctl disable --now $(systemctl list-unit-files 'procurator-*' --no-legend | awk '{print $1}')
sudo rm -rf /opt/procurator /etc/procurator /var/lib/procurator-*
sudo apt-get remove -y caddy   # if the installer added it and nothing else uses it
```

Then revoke what you granted outside the server: the app passwords at Apple and Google, the Google OAuth grant, the Telegram bot (BotFather `/deletebot`), the model key, and any remote app connected to the MCP connector. On each computer, run its worker installer with `--remove`; on a Mac, `--purge` also deletes the profiles, the sign-ins and the computer's key.
