---
title: "Runbooks for the administrator"
level: reference
sources: ["integrations/web-plugin/manual/admin.md", "integrations/web-plugin/manual/machines.md", "bin/install.sh"]
---
# Runbooks for the administrator

Step-by-step fixes for problems on the server or a computer. Run the commands on the server unless a step says otherwise; `/opt/procurator` is where the installer puts the code. **First rule:** if something may already have happened (a press, a send, a call), check before you try again. PROCURATOR never repeats an outward action by itself.

## Start here: `sudo procurator doctor`

On a server set up with the installer, one command checks every part live (HTTPS, the AI key, Telegram, mail, each computer) and prints the fix for whatever fails. The dashboard's **Setup › Check everything** and `/setup check` in chat run the same tests. Use the runbooks below when the doctor points at one of them, or when the server itself is unwell.

## Every approval is refused after an update

**You see:** approval lines refused, and "owner check" in the web service's log.

The approval socket admits only the gateway process. Release 0.55.1 misread a gateway that runs under two stacked init processes; 0.55.2 fixed it. If it happens again on your box:

1. Unblock: add `PROCURATOR_OWNER_PEER_CHECK=log` to `/etc/procurator/instance.env`.
2. `sudo systemctl restart procurator-web procurator-mail`.
3. Check with `/webstats` in chat.
4. Report it with `sudo journalctl -u procurator-web -n 200 | grep -i owner`, then **remove the line**: it logs instead of refusing, which weakens the check.

## The gateway ignores a settings change

**You see:** a change to the gateway's configuration has no effect, and its log says it **auto-restored from last-known-good**.

The gateway validates its configuration at start and keeps the previous one when the new one fails. The log line `Rejected validation details` names the key it refused.

```bash
cd /opt/procurator && sudo docker compose logs --since 10m openclaw-gateway | grep -E 'last-known-good|Rejected validation'
```

Undo the edit, or run the deploy script again (it writes the settings PROCURATOR needs), then `bash bin/test-deployment.sh`.

## The gateway did not load the PROCURATOR plugins

**You see:** the installer warns "the gateway did not load the PROCURATOR plugins"; the assistant has none of its tools.

```bash
cd /opt/procurator && sudo docker compose logs --tail 300 openclaw-gateway | grep -E 'unsafe plugin manifest path|plugin not found'
```

The gateway runs as a non-root user and refuses plugin folders it considers unsafe. Plugin and broker code must be root-owned and world-readable. Running the installer again applies the same permissions the deploy scripts do.

## The assistant says it has no such tool

**You see:** a tool that exists in [Tools](../reference/tools.md) is never used, or the assistant says it cannot do something its guide describes.

The gateway offers the model only the tools on its allow-list. A tool missing there is invisible to the model even though the plugin registered it. `bin/test-deployment.sh` warns about missing ones; the deploy scripts add every PROCURATOR tool. Run the web deploy script again, then the deploy test. The allow-list is still maintained by hand in the deploy script; generating it is planned.

## A computer is offline or asleep

**You see:** "not reachable", or tasks move to the other computer or the cloud browser.

1. Wake the computer. A closed Mac lid takes it offline; the worker keeps a Mac awake only while it is on power.
2. On that computer: `python3 ~/Procurator/browser/browser_worker.py check`. It must end with `READY`.
3. If it says the driver is older than the server expects, run its installer again (it keeps pairing and sign-ins).
4. On a Mac, the worker's log is `~/Procurator/browser/logs/worker.log`; each job writes one line (what, which browser, how it ended, how long; never page text).
5. In chat, `/homepause mac` sets a computer aside until you bring it back with `/homepause mac off`.

## The dashboard says a computer needs the installer

The worker on that computer does not carry the driver the server expects (@DRIVER@ for this release, worker @WORKER@). Run the computer's installer. Dashboard › Machines changes to "up to date".

## A page is busy or was stopped

**You see:** "the page is busy", then "I stopped the … page in the PROCURATOR browser".

The page watch stopped a page process that used 150% of a processor for a minute, held 2 GB of memory twice in a row, or answered nothing for a minute while working flat out. It loaded the page again in the same tab. Ask the assistant to carry on; a step that was running did not finish and is not repeated by itself. `tail -5 ~/Procurator/browser/logs/worker.log` on the computer shows the `watch:` line. If the watch itself misbehaves, add `"watch": {"off": true}` to `~/Procurator/browser/config.json` and restart the worker; everything else works without it.

## A press is "unconfirmed" and the browser is held

**You see:** "SECOND PRESS NOT OFFERED", "unconfirmed".

The button may already have been pressed. Read the "WHAT THE PAGE SHOWS" message (it comes within 45 seconds) or look with `/webshot`. Then `/webresolve` releases the browser. To have it pressed again, ask, and approve the PRESS AGAIN card.

## A reader fault

**You see:** "PROCURATOR's own page reader failed on this page" (`reader_fault`).

A fault in PROCURATOR's page reader, not a slow website: the same page fails the same way. Do not retry. `/webshot` still works. Report the "reader line" number from the message; the computer's worker log has the same line.

## A deploy says "Nothing was installed"

A test failed before anything was copied; the box is unchanged. Keep the output and report it. Each deploy script prints its undo line at the end of a successful run.

## Logs

| What | Command |
|---|---|
| Web broker (browser, tasks, dashboard) | `sudo journalctl -u procurator-web -n 200` |
| Mail broker | `sudo journalctl -u procurator-mail -n 200` |
| Gateway | `cd /opt/procurator && sudo docker compose logs --tail 200 openclaw-gateway` |
| A computer's worker | `python3 ~/Procurator/browser/browser_worker.py check`, and its `logs/worker.log` |
| Every part, with fixes | `sudo procurator doctor` |
| The maintainers' deploy battery | `cd /opt/procurator && bash bin/test-deployment.sh` (written for the deploy-script route, not for a box set up with `install.sh`) |
