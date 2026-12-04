---
title: Upgrade, back up, uninstall
product: core
release: 0.56.1
status: tested
audience: admin
---
# Upgrade, back up, uninstall

What exists today is plain and manual. Single commands for these jobs (`procurator upgrade`, `backup`, `rollback`) are **Not in this release**.

## Upgrade

**Installed with the installer:** run it again with the new release. It keeps `.env`, `config/` and `state/`, regenerates what is derived, and restarts the services. While the repositories are private, unpack the new release archive as for the first install and run it from there:

```bash
mkdir -p /root/procurator-core-new && tar xzf procurator-core-<release>.tar.gz -C /root/procurator-core-new
cd /root/procurator-core-new && sudo bash bin/install.sh --local
```

Once the repository is public, `sudo bash /opt/procurator/bin/install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git` does the same from the repository.

Then run each computer's worker installer again (it keeps your pairing and sign-ins) and go through [Check your install](check-your-install.md).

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
