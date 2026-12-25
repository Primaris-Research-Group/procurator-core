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

**Installed with the installer:** run it again, then restart the assistant. On the server's console, as root, with no call, background task or build running:

1. **Take a snapshot** of the server at your provider. There is no one-command way back; the snapshot is it.
2. **Update.** The installer takes the newest release from the repository, keeps `.env`, `config/` and `state/`, keeps the server's language, regenerates what is derived, and restarts the services:

```bash
curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh && sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git && sudo procurator version
```

   It passes when the last line shows the new release. If a file you edited by hand is also changed by the update, the installer stops before changing anything (`STOP:`, or `ALTO:` in Spanish), names the file and prints the commands to keep a copy and take the update.

3. **Restart the assistant.** The update does not restart an assistant that is already running, and the assistant reads its programs only when it starts. Until this step it keeps running the release from before:

```bash
docker restart -t 60 procurator-openclaw-gateway-1
```

   After about a minute, `docker ps --filter name=openclaw-gateway` says `(healthy)`.

4. **Check in Telegram:** `/new`, then `/manual releases`. Its first line is the release the assistant itself runs. `sudo procurator version` only reads the files, so it cannot show a missed restart.

**With PROCURATOR-X:** update the server first (step 2), then the add-on from its own folder on the server, then restart once (step 3) for both, then update the builder on the workbench box. The add-on's own guide has its two lines. The add-on asks the server whether its release is one it works with, which is why the server goes first.

**If the update prints "a call may be in progress … Nothing changed":** it skipped only the end-of-call fix, because the call record shows a call that has not ended; everything else was updated. `/callstatus` in Telegram shows that call. When it has ended, run `cd /opt/procurator && sudo bash bin/patch-openclaw-endcall.sh` (it restarts the assistant). Until then a call may cut off the voice's last sentence.

The same steps are in the manual, so the assistant can give them: `/manual updating`.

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
