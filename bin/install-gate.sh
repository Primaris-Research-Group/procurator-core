#!/usr/bin/env bash
# The fresh-install gate (0.57.0): run the installer the way a new user does, on a machine nobody has prepared, and check
# that it ends in a working setup link with no command typed by hand.
#
# Why: the first member install (Dec 3) hit three faults that only show on a server that has never run PROCURATOR: a setting
# the gateway required before it can exist, a piped installer that stopped without a word, and no way to make the first
# passkey. The maintainers' own boxes are never installed from scratch, so nothing before this gate could have caught them.
#
#   bash bin/install-gate.sh --here  [--repo URL] [--branch NAME]
#       Runs on THIS machine, which must be throwaway: it installs PROCURATOR for real (Docker, services, /opt/procurator).
#       It refuses unless CI=true (a CI runner) or PROCURATOR_GATE_THROWAWAY=1 is set, and refuses on a machine that already
#       has PROCURATOR. This is what .github/workflows/install-gate.yml runs on every push.
#
#   bash bin/install-gate.sh --ssh root@NEW_SERVER  [--repo URL] [--branch NAME]
#       Runs the same thing on a new server over SSH (a fresh Ubuntu 24.04 droplet you will destroy afterwards). This is the
#       run that also meets the provider's own quirks. Nothing is installed on the computer you run it from.
#
# What it checks, in order:
#    1. the installer, PIPED into bash as the one-line install does, exits 0 and reaches its last line;
#    2. the gateway accepted its configuration (no "refused the batch"), with no owner on the box yet;
#    3. it printed a setup link for this server's address, and the setup page answers for that link and for no other;
#    4. the gateway container reports healthy;
#    5. `procurator version`, `procurator passkey-link` (a link to this server, whose page opens), and
#       `procurator machine add | list | remove` all work on the server's own console;
#       (0.58.6) and `procurator machine add … --builder`, `list` and `remove … --builder` for a PROCURATOR-X builder;
#   5b. (0.57.4) `procurator setup` and `procurator doctor` answer, the mail probe wrote SMTP_OUT, and the start page's claim
#       route works once;
#   5c. (0.59.3) the phone service: not started while calls are off; with its settings there it starts as its own user and answers;
#    6. a second piped run (an upgrade in place) exits 0;
#    7. (0.58.8) a run with --lang es speaks Spanish to its last line, and the setup and passkey pages open in Spanish;
#       `procurator language en` puts the pages back.
# Exit code 0 only when every check passed. The log of both installer runs is kept in /var/tmp/procurator-gate/.
set -uo pipefail

MODE=""; TARGET=""; REPO="https://github.com/Primaris-Research-Group/procurator-core.git"; BRANCH="main"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --here) MODE=here; shift;;
    --ssh) MODE=ssh; TARGET="${2:-}"; shift 2;;
    --repo) REPO="$2"; shift 2;;
    --branch) BRANCH="$2"; shift 2;;
    -h|--help) sed -n '2,29p' "$0"; exit 0;;
    *) echo "Unknown option: $1"; exit 2;;
  esac
done
[[ -n "$MODE" ]] || { sed -n '2,29p' "$0"; exit 2; }

if [[ "$MODE" == ssh ]]; then
  [[ "$TARGET" =~ ^[a-z_][a-z0-9_-]*@[A-Za-z0-9.-]+$ ]] || { echo "Usage: bash bin/install-gate.sh --ssh root@NEW_SERVER"; exit 2; }
  echo "Running the fresh-install gate on $TARGET ($REPO, branch $BRANCH)."
  # The installer under test is the one in THIS checkout, sent along with the gate; the server clones --repo/--branch.
  HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  ssh -o ConnectTimeout=20 "$TARGET" 'mkdir -p /var/tmp/procurator-gate' || { echo "GATE FAILED: cannot reach $TARGET over SSH."; exit 1; }
  scp -q "$HERE/install.sh" "$HERE/install-gate.sh" "$TARGET:/var/tmp/procurator-gate/" || { echo "GATE FAILED: could not copy the installer."; exit 1; }
  ssh "$TARGET" "PROCURATOR_GATE_THROWAWAY=1 PROCURATOR_GATE_INSTALLER=/var/tmp/procurator-gate/install.sh bash /var/tmp/procurator-gate/install-gate.sh --here --repo '$REPO' --branch '$BRANCH'"
  exit $?
fi

# ---------------------------------------------------------------- on the machine under test
[[ "${CI:-}" == true || "${PROCURATOR_GATE_THROWAWAY:-}" == 1 ]] || {
  echo "This installs PROCURATOR on this machine for real. Run it only on a throwaway machine:"
  echo "  PROCURATOR_GATE_THROWAWAY=1 bash bin/install-gate.sh --here      (or use --ssh root@NEW_SERVER from your own computer)"
  exit 2; }
[[ ! -e /etc/procurator/instance.env ]] || { echo "GATE REFUSED: PROCURATOR is already installed here; the gate needs a machine that has never had it."; exit 2; }
SUDO=""; [[ $EUID -eq 0 ]] || SUDO="sudo"
INSTALLER="${PROCURATOR_GATE_INSTALLER:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/install.sh}"
[[ -f "$INSTALLER" ]] || { echo "GATE FAILED: no installer at $INSTALLER"; exit 1; }
LOGS=/var/tmp/procurator-gate; $SUDO mkdir -p "$LOGS"; $SUDO chmod 777 "$LOGS"
FAILS=0; N=0
ok()  { N=$((N+1)); printf '  ok    %2d  %s\n' "$N" "$1"; }
bad() { N=$((N+1)); FAILS=$((FAILS+1)); printf '  FAIL  %2d  %s\n' "$N" "$1"; [[ -z "${2:-}" ]] || printf '            %s\n' "$2"; }
check() { if eval "$2"; then ok "$1"; else bad "$1" "${3:-}"; fi; }
web() { curl -s -o "$LOGS/page.html" -w '%{http_code}' --max-time 15 "http://127.0.0.1:3343$1" 2>/dev/null || echo 000; }

echo "== 1. the installer, piped (first install)"
cat "$INSTALLER" | $SUDO bash -s -- --repo "$REPO" --branch "$BRANCH" > "$LOGS/install-1.log" 2>&1
RC=$?
check "the piped installer exits 0" "[[ $RC -eq 0 ]]" "exit code $RC; last lines: $(tail -n 3 "$LOGS/install-1.log" | tr '\n' ' ' | cut -c1-300)"
check "it reaches its last line (nothing read the rest of the script)" "grep -q '^Server commands: sudo procurator help' '$LOGS/install-1.log'" "last line: $(tail -n 1 "$LOGS/install-1.log" | cut -c1-200)"

echo "== 2. the gateway's configuration on a box with no owner"
check "the gateway was configured" "grep -q '^Gateway configured: ' '$LOGS/install-1.log'"
check "no setting was refused for a missing value" "! grep -Eq 'refused the batch|is missing a value|could not be registered' '$LOGS/install-1.log'" "$(grep -E 'refused the batch|is missing a value|could not be registered' "$LOGS/install-1.log" | head -n 2 | tr '\n' ' ' | cut -c1-300)"

echo "== 3. the setup link"
DOMAIN=$($SUDO grep '^DOMAIN=' /etc/procurator/instance.env 2>/dev/null | cut -d= -f2-)
DEST=$($SUDO grep '^INSTALL_DIR=' /etc/procurator/instance.env 2>/dev/null | cut -d= -f2-)
check "the server has an address and an install folder" "[[ -n '$DOMAIN' && -d '$DEST' ]]" "DOMAIN='$DOMAIN' INSTALL_DIR='$DEST'"
LINK=$(grep -Eo "https://${DOMAIN//./\\.}/assistant/dashboard/setup/[A-Za-z0-9_-]{40,64}" "$LOGS/install-1.log" | tail -n 1)
check "a setup link for this server was printed" "[[ -n '$LINK' ]]"
TOKEN="${LINK##*/}"
for i in $(seq 1 20); do [[ "$(web "/assistant/dashboard/setup/$TOKEN")" == 200 ]] && break; sleep 3; done
check "the setup page opens for that link" "[[ \"\$(web '/assistant/dashboard/setup/$TOKEN')\" == 200 ]] && grep -q 'Your passkey' '$LOGS/page.html'"
check "and for no other" "[[ \"\$(web '/assistant/dashboard/setup/$(printf 'Q%.0s' $(seq 1 43))')\" == 410 ]]"

echo "== 4. the gateway container"
HEALTHY=0
for i in $(seq 1 60); do
  if $SUDO docker ps --filter name=openclaw-gateway --format '{{.Status}}' 2>/dev/null | grep -q '(healthy)'; then HEALTHY=1; break; fi
  sleep 5
done
check "the gateway reports healthy within five minutes" "[[ $HEALTHY -eq 1 ]]" "$($SUDO docker ps -a --filter name=openclaw-gateway --format '{{.Names}}: {{.Status}}' 2>/dev/null | head -n 2 | tr '\n' ' ')"
check "the PROCURATOR plugins loaded" "! $SUDO docker logs --tail 400 \$($SUDO docker ps -aq --filter name=openclaw-gateway | head -n 1) 2>&1 | grep -Eq 'unsafe plugin manifest path|plugin not found: (owner|procurator)-'"

echo "== 5. the server's own commands"
check "procurator version" "$SUDO procurator version 2>/dev/null | grep -Eq '^PROCURATOR [0-9]+\\.[0-9]+\\.[0-9]+'"
$SUDO procurator passkey-link --no-qr > "$LOGS/passkey.txt" 2>&1
PK=$(grep -Eo "https://${DOMAIN//./\\.}/assistant/dashboard/passkey/enroll/[A-Za-z0-9_-]{40,64}" "$LOGS/passkey.txt" | head -n 1)
check "procurator passkey-link prints a link to this server (never the example address)" "[[ -n '$PK' ]] && ! grep -q 'assistant.example.com' '$LOGS/passkey.txt'" "$(head -n 3 "$LOGS/passkey.txt" | tr '\n' ' ' | cut -c1-240)"
check "the passkey page opens for it" "[[ -n '$PK' ]] && [[ \"\$(web '${PK#https://$DOMAIN}')\" == 200 ]] && grep -q 'Create passkey on this device' '$LOGS/page.html'"
check "a second passkey link retires the first" "$SUDO procurator passkey-link --no-qr >/dev/null 2>&1 && [[ \"\$(web '${PK#https://$DOMAIN}')\" == 410 ]]"
rm -f "$LOGS/gate-key" "$LOGS/gate-key.pub"; ssh-keygen -q -t ed25519 -N '' -C gate -f "$LOGS/gate-key"
$SUDO timeout 200 procurator machine add gate "$(cat "$LOGS/gate-key.pub")" > "$LOGS/machine.txt" 2>&1
check "procurator machine add registers a computer's key" "grep -q 'Registered \"gate\"' '$LOGS/machine.txt' && $SUDO grep -q 'procurator-browser-gate\$' /root/.ssh/authorized_keys" "$(head -n 3 "$LOGS/machine.txt" | tr '\n' ' ' | cut -c1-240)"
check "that key can reach the relay and nothing else" "echo '{}' | $SUDO env SSH_ORIGINAL_COMMAND=bhello python3 '$DEST/bin/build-relay.py' --browser gate | grep -q '\"ok\"' && ! $SUDO env SSH_ORIGINAL_COMMAND=id python3 '$DEST/bin/build-relay.py' --browser gate </dev/null >/dev/null 2>&1"
check "procurator machine list shows it, and remove takes it away" "$SUDO procurator machine list | grep -q '^gate ' && $SUDO procurator machine remove gate | grep -q 'Removed' && ! $SUDO grep -q 'procurator-browser-gate\$' /root/.ssh/authorized_keys"

# 0.58.6: a PROCURATOR-X builder registered from the console (installer plan I2). A few seconds after the command starts, the
# relay is run as the builder's key would run it, so the check-in the command waits for arrives; nothing here is a real builder.
( sleep 4; echo '{"repos":["gate/fixture"],"label":"Gate builder","version":"gate"}' | $SUDO env SSH_ORIGINAL_COMMAND=hello python3 "$DEST/bin/build-relay.py" --builder gatebuild >/dev/null 2>&1 ) &
$SUDO timeout 200 procurator machine add gatebuild "$(cat "$LOGS/gate-key.pub")" --builder > "$LOGS/builder.txt" 2>&1
wait
check "procurator machine add --builder registers a builder's key" "grep -q 'Registered builder \"gatebuild\"' '$LOGS/builder.txt' && $SUDO grep -q 'build-relay.py --builder gatebuild\" ssh-ed25519 [^ ]* procurator-builder-gatebuild\$' /root/.ssh/authorized_keys && grep -q 'Gate builder checked in' '$LOGS/builder.txt'" "$(head -n 4 "$LOGS/builder.txt" | tr '\n' ' ' | cut -c1-240)"
check "the build folder is there for the gateway, owned like its other state folders" "$SUDO test -d '$DEST/state/procurator-build/queue' && $SUDO test -d '$DEST/state/procurator-build/builders' && [[ \"\$($SUDO stat -c %u '$DEST/state/procurator-build/queue')\" == \"\$($SUDO stat -c %u '$DEST/state/procurator-voice' 2>/dev/null || $SUDO stat -c %u '$DEST/state')\" ]]"
check "a builder's key reaches the relay in builder mode and nothing else" "echo '{\"repos\":[]}' | $SUDO env SSH_ORIGINAL_COMMAND=hello python3 '$DEST/bin/build-relay.py' --builder gatebuild | grep -q '\"ok\":true' && ! $SUDO env SSH_ORIGINAL_COMMAND=id python3 '$DEST/bin/build-relay.py' --builder gatebuild </dev/null >/dev/null 2>&1 && ! echo '{}' | $SUDO env SSH_ORIGINAL_COMMAND=bhello python3 '$DEST/bin/build-relay.py' --builder gatebuild >/dev/null 2>&1"
check "machine list shows the builder, and remove --builder takes it away" "$SUDO procurator machine list | grep -q '^gatebuild .*builder' && $SUDO procurator machine remove gatebuild --builder | grep -q 'Removed builder' && ! $SUDO grep -q 'procurator-builder-gatebuild\$' /root/.ssh/authorized_keys"

echo "== 5b. the Install Manager (0.57.4)"
$SUDO procurator setup > "$LOGS/setup.txt" 2>&1
check "procurator setup lists the parts and names the next one" "grep -q '^PROCURATOR setup: ' '$LOGS/setup.txt' && grep -q 'Server' '$LOGS/setup.txt' && grep -q 'next: ' '$LOGS/setup.txt'" "$(head -n 4 "$LOGS/setup.txt" | tr '\n' ' ' | cut -c1-240)"
$SUDO procurator doctor > "$LOGS/doctor.txt" 2>&1
# 0.57.5: a CI runner (--here) takes no connections from outside, so no certificate can be issued there: the doctor's live
# checks must run, and HTTPS must pass only on a real new server (--ssh).
if [[ "$MODE" == ssh ]]; then
  check "procurator doctor runs the live checks (HTTPS passes on a new server)" "grep -q 'check: ok HTTPS on' '$LOGS/doctor.txt'" "$(grep -m2 'check:' "$LOGS/doctor.txt" | tr '\n' ' ' | cut -c1-240)"
else
  check "procurator doctor runs the live checks (HTTPS is checked on a real server: --ssh)" "grep -q 'check: ' '$LOGS/doctor.txt'" "$(head -n 3 "$LOGS/doctor.txt" | tr '\n' ' ' | cut -c1-240)"
fi
check "the outgoing-mail probe wrote its answer" "$SUDO grep -Eq '^SMTP_OUT=(open|blocked)$' /etc/procurator/instance.env"

# 0.59.3: the phone service. The first new server that turned calls on failed here twice over: the service could not read its own
# program, and it had been failing every three seconds since the install. No Twilio and no call: it only has to start and answer.
echo "== 5c. the phone service (0.59.3)"
BRIDGE=procurator-voice-http.service; BSTATE=/var/lib/procurator-voice-http
check "with calls off it is not started, and not failing over and over" "[[ \"\$($SUDO systemctl is-active $BRIDGE)\" == inactive && \"\$($SUDO systemctl show -p NRestarts --value $BRIDGE)\" == 0 ]]" "$($SUDO systemctl show -p ActiveState,Result,NRestarts $BRIDGE | tr '\n' ' ')"
$SUDO install -d -m 750 -o root -g procurator-voice-http "$BSTATE"
$SUDO install -d -m 700 -o procurator-voice-http -g procurator-voice-http "$BSTATE/admissions"
echo '{"testNumber":"+16145550123","fromNumber":"+16145550101","receptionEnabled":true,"language":"en"}' | $SUDO tee "$BSTATE/settings.json" >/dev/null
$SUDO chgrp procurator-voice-http "$BSTATE/settings.json"; $SUDO chmod 640 "$BSTATE/settings.json"
$SUDO cp -p /etc/procurator/instance.env "$LOGS/instance.env.keep"
echo 'PROCURATOR_VOICE_LINE=+16145550101' | $SUDO tee -a /etc/procurator/instance.env >/dev/null
$SUDO systemctl restart "$BRIDGE"
CODE=000; for i in $(seq 1 10); do CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -X POST -d 'CallSid=CA0' http://127.0.0.1:3335/assistant/voice/webhook); [[ "$CODE" == 000 ]] || break; sleep 1; done
check "with calls on it starts as its own user and answers (it refuses this unsigned request)" "[[ '$CODE' =~ ^[45][0-9][0-9]$ && \"\$(ps -o user= -p \$($SUDO systemctl show -p MainPID --value $BRIDGE) | cut -c1-12)\" == procurator* ]]" "answered $CODE; $($SUDO journalctl -u $BRIDGE -n 4 --no-pager -o cat | tr '\n' ' ' | cut -c1-300)"
check "its folder still shows the install folder to nobody else" "! $SUDO runuser -u procurator-voice-http -- cat '$DEST/.env' >/dev/null 2>&1"
$SUDO systemctl stop "$BRIDGE"; $SUDO rm -rf "$BSTATE/settings.json" "$BSTATE/admissions"
$SUDO cp -p "$LOGS/instance.env.keep" /etc/procurator/instance.env; $SUDO rm -f "$LOGS/instance.env.keep"
CLAIM=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n' | cut -c1-43)
CLAIM_HASH=$(printf '%s' "$CLAIM" | sha256sum | cut -c1-64)
$SUDO python3 "$DEST/integrations/web/setup_wizard.py" claim-register --hash "$CLAIM_HASH" >/dev/null 2>&1
# 0.57.5: asked of the dashboard on this machine (as the setup page above), so the gate also runs where no connection from
# outside can come in (a CI runner).
check "the start page's ping says a claim is waiting" "[[ \"\$(web '/assistant/dashboard/setup/ping')\" == 200 ]] && grep -q '\"waiting\"' '$LOGS/page.html'"
check "the claim link goes once to a fresh setup link" "[[ \"\$(web '/assistant/dashboard/setup/claim?t=$CLAIM')\" == 302 ]] && [[ \"\$(web '/assistant/dashboard/setup/claim?t=$CLAIM')\" == 410 ]]"

echo "== 6. the installer again, piped (an upgrade in place)"
# 0.59.23: a server whose computers joined on an older release has an older copy of the relay; the update must renew it.
echo '# the relay of an older release' | $SUDO tee "$DEST/bin/build-relay.py" >/dev/null
cat "$INSTALLER" | $SUDO bash -s -- --repo "$REPO" --branch "$BRANCH" > "$LOGS/install-2.log" 2>&1
RC=$?
check "the second run exits 0" "[[ $RC -eq 0 ]]" "exit code $RC; last lines: $(tail -n 3 "$LOGS/install-2.log" | tr '\n' ' ' | cut -c1-300)"
check "and reaches its last line" "grep -q '^Server commands: sudo procurator help' '$LOGS/install-2.log'"
check "the relay the computers use is this release's again" "$SUDO cmp -s '$DEST/integrations/builder/build-relay.py' '$DEST/bin/build-relay.py' && [[ \"\$($SUDO stat -c %a '$DEST/bin/build-relay.py')\" == 755 ]]"
check "the setup page still answers" "[[ \"\$(web '/assistant/dashboard/setup/$(printf 'Q%.0s' $(seq 1 43))')\" == 410 ]]"

echo "== 7. the installer in Spanish (0.58.8)"
cat "$INSTALLER" | $SUDO bash -s -- --repo "$REPO" --branch "$BRANCH" --lang es > "$LOGS/install-3.log" 2>&1
RC=$?
check "a run with --lang es exits 0" "[[ $RC -eq 0 ]]" "exit code $RC; last lines: $(tail -n 3 "$LOGS/install-3.log" | tr '\n' ' ' | cut -c1-300)"
check "it speaks Spanish from the first step to the last line" "grep -q 'Instalando paquetes' '$LOGS/install-3.log' && grep -q '^Comandos del servidor: sudo procurator help' '$LOGS/install-3.log' && ! grep -Eq '==>.* (Installing|Waiting for|Keeping the|Pulling|Configuring)' '$LOGS/install-3.log'" "$(grep -E '==>.* (Installing|Waiting for|Keeping the|Pulling|Configuring)' "$LOGS/install-3.log" | head -n 1 | cut -c1-160)"
check "the server keeps the language" "$SUDO grep -q '^PROCURATOR_LANGUAGE=es$' /etc/procurator/instance.env"
LINK=$(grep -Eo "https://${DOMAIN//./\\.}/assistant/dashboard/setup/[A-Za-z0-9_-]{40,64}" "$LOGS/install-3.log" | tail -n 1)
TOKEN="${LINK##*/}"
for i in $(seq 1 20); do [[ "$(web "/assistant/dashboard/setup/$TOKEN")" == 200 ]] && break; sleep 3; done
check "the setup page opens in Spanish" "[[ \"\$(web '/assistant/dashboard/setup/$TOKEN')\" == 200 ]] && grep -q '<html lang=\"es\"' '$LOGS/page.html' && grep -q 'Cuatro pasos y listo' '$LOGS/page.html'"
$SUDO procurator passkey-link --no-qr > "$LOGS/passkey.txt" 2>&1
PK=$(grep -Eo "https://${DOMAIN//./\\.}/assistant/dashboard/passkey/enroll/[A-Za-z0-9_-]{40,64}" "$LOGS/passkey.txt" | head -n 1)
check "the passkey page opens in Spanish" "[[ \"\$(web '${PK#https://$DOMAIN}')\" == 200 ]] && grep -q 'Crear llave de acceso en este dispositivo' '$LOGS/page.html'"
check "procurator language en puts the pages back" "$SUDO procurator language en | grep -q 'English' && [[ \"\$(web '/assistant/dashboard/setup/$TOKEN')\" == 200 ]] && grep -q '<html lang=\"en\"' '$LOGS/page.html'"

echo
if [[ $FAILS -eq 0 ]]; then echo "FRESH-INSTALL GATE PASSED: $N checks. Logs: $LOGS/"; exit 0; fi
echo "FRESH-INSTALL GATE FAILED: $FAILS of $N checks. Logs: $LOGS/install-1.log, install-2.log, install-3.log"
echo "--- the first run's last 40 lines"; tail -n 40 "$LOGS/install-1.log"
exit 1
