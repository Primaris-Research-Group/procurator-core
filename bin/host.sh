# Sourced by the bin/ scripts (0.47.7): the droplet they talk to, kept in ONE place instead of written in each script.
# PROCURATOR_HOST from the environment wins (PROCURATOR_HOST, the old name, still works this release); otherwise
# config/local.env in this folder (PROCURATOR_HOST=root@<droplet>; this Mac's own file, never exported or committed).
_procurator_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -z "${PROCURATOR_HOST:-}" && -n "${PROCURATOR_HOST:-}" ]]; then PROCURATOR_HOST="$PROCURATOR_HOST"; fi
if [[ -z "${PROCURATOR_HOST:-}" && -f "$_procurator_root/config/local.env" ]]; then
  PROCURATOR_HOST="$(sed -n 's/^PROCURATOR_HOST=//p' "$_procurator_root/config/local.env" | tail -1 | tr -d '"'"'"' ')"
fi
if [[ -z "${PROCURATOR_HOST:-}" ]]; then
  echo "Which droplet? Put PROCURATOR_HOST=root@<your droplet's address> in config/local.env (in $_procurator_root), or set PROCURATOR_HOST." >&2
  exit 2
fi
export PROCURATOR_HOST
HOST="$PROCURATOR_HOST"

# 0.56.5 (Dec 8): a dropped connection no longer stops a deploy or the test battery half way. Twice on Dec 8 the connection to
# the droplet dropped during the ten-minute server test run ("Timeout, server ... not responding"), once in a deploy and once in
# test-deployment.sh; the next script then read the failed connection as "the server still uses the procurator-* names".
#  - ssh and scp keep the connection alive (15 s), wait up to 2 minutes for a busy server, and try a refused connection 3 times;
#    scp copies again when a copy fails (copying the same file twice is harmless).
#  - procurator_remote_step runs a long server step detached on the server and follows its output. When the connection drops,
#    the step keeps running there and the Mac reconnects and goes on from the last byte it received; the step's exit code
#    decides as before. A step is started once only (a lock directory), and only after its script arrived whole (sha-256).
#  - procurator_names_check tells "cannot reach the server" apart from "the server still uses the old names".
#  - On a Mac, the script keeps the computer awake while it runs (caffeinate), so it does not sleep in the middle of a deploy.
PROCURATOR_SSH_OPTS=(-o ServerAliveInterval=15 -o ServerAliveCountMax=8 -o ConnectTimeout=30 -o ConnectionAttempts=3)
ssh() { command ssh "${PROCURATOR_SSH_OPTS[@]}" "$@"; }
scp() {
  local i rc=0
  for i in 1 2 3; do
    command scp "${PROCURATOR_SSH_OPTS[@]}" "$@" && return 0
    rc=$?
    if (( i < 3 )); then echo "Copying to the server failed (try $i of 3); trying again in 15 s." >&2; sleep "${PROCURATOR_RETRY_SLEEP:-15}"; fi
  done
  return $rc
}
if [[ "$(uname -s 2>/dev/null)" == Darwin ]] && command -v caffeinate >/dev/null 2>&1; then
  ( caffeinate -i -w $$ >/dev/null 2>&1 & )
fi

procurator_names_check() {
  local i rc
  for i in 1 2 3; do
    rc=0; command ssh "${PROCURATOR_SSH_OPTS[@]}" -o BatchMode=yes "$HOST" test -f /etc/procurator/names-0.47.7 || rc=$?
    case $rc in
      0) return 0 ;;
      1) echo "STOPPED: the server still uses the procurator-* names. Run this once first: bash bin/migrate-procurator-names.sh"
         echo "Nothing was changed."; return 1 ;;
    esac
    if (( i < 3 )); then echo "The server did not answer (try $i of 3); trying again in 20 s." >&2; sleep "${PROCURATOR_RETRY_SLEEP:-20}"; fi
  done
  echo "STOPPED: cannot reach the server ($HOST) over SSH. Nothing was changed."
  echo "Check this Mac's network, then the droplet in DigitalOcean (its graphs and console), and run this script again."
  return 1
}

# procurator_remote_step LABEL < script : runs the script on the server as root, detached, and prints its output here.
procurator_remote_step() {
  local label="$1" id dir src copy sha off rc state tries=0 max="${PROCURATOR_RECONNECT_TRIES:-40}" pause="${PROCURATOR_RETRY_SLEEP:-15}"
  id="$(date +%Y%m%d-%H%M%S)-$$-$RANDOM"; dir="/root/procurator-steps/$id"
  src=$(mktemp); copy=$(mktemp); cat > "$src"
  sha=$( (command -v sha256sum >/dev/null && sha256sum < "$src" || shasum -a 256 < "$src") | cut -c1-64)
  # 1. The script goes to the server whole, then starts once. Nothing has run on the server if this part fails.
  if ! command ssh "${PROCURATOR_SSH_OPTS[@]}" "$HOST" "mkdir -p -m 700 /root/procurator-steps && find /root/procurator-steps -mindepth 1 -maxdepth 1 -mtime +14 -exec rm -rf {} + 2>/dev/null; true" \
     || ! scp -q "$src" "$HOST:$dir.sh"; then
    rm -f "$src" "$copy"; echo "STOPPED before $label: cannot reach the server ($HOST). Nothing was run there."; return 255
  fi
  rm -f "$src"
  local start="D=$dir; [ \"\$(sha256sum < \$D.sh | cut -c1-64)\" = $sha ] || { echo 'the step script arrived damaged'; exit 3; }
mkdir -m 700 \$D 2>/dev/null || exit 0
: > \$D/log
setsid nohup bash -c 'echo \$\$ > \"\$0/pid\"; bash \"\$0.sh\" >> \"\$0/log\" 2>&1 < /dev/null; echo \$? > \"\$0/rc\"' \$D > /dev/null 2>&1 < /dev/null &
exit 0"
  for tries in 1 2 3; do
    rc=0; command ssh "${PROCURATOR_SSH_OPTS[@]}" "$HOST" "$start" || rc=$?
    [[ $rc == 0 ]] && break
    if [[ $rc == 3 || $tries == 3 ]]; then rm -f "$copy"; echo "STOPPED before $label: the step could not be started on the server (code $rc). Nothing was run there."; return 255; fi
    echo "Could not start $label on the server (try $tries of 3); trying again in ${pause} s." >&2; sleep "$pause"
  done
  trap 'echo; echo "Stopped watching. $label keeps running on the server; to follow it: ssh $HOST tail -f $dir/log"; rm -f "$copy"; trap - INT; exit 130' INT
  # 2. Follow its output until it ends. A dropped connection only interrupts the watching.
  tries=0
  while :; do
    off=$(wc -c < "$copy" | tr -d ' ')
    local ps=(1 1)
    { command ssh "${PROCURATOR_SSH_OPTS[@]}" "$HOST" "D=$dir; for i in \$(seq 100); do [ -s \$D/pid ] && break; sleep 0.2; done; tail -c +$((off + 1)) --pid=\$(cat \$D/pid) -f \$D/log" | tee -a "$copy"; ps=("${PIPESTATUS[@]}"); } || true
    if [[ ${ps[0]} == 0 ]]; then
      state=$(command ssh "${PROCURATOR_SSH_OPTS[@]}" "$HOST" "D=$dir; if [ -s \$D/rc ]; then echo rc=\$(cat \$D/rc); elif kill -0 \$(cat \$D/pid) 2>/dev/null; then echo running; else echo gone; fi" 2>/dev/null) || state=lost
      case $state in
        rc=*) rc=${state#rc=}; trap - INT; rm -f "$copy"; return "$rc" ;;
        gone) trap - INT; rm -f "$copy"; echo "$label stopped on the server without an exit code (was the server restarted?). Its output: ssh $HOST cat $dir/log"; return 1 ;;
        running) sleep 1; continue ;;
      esac
    fi
    tries=$((tries + 1))
    if (( tries > max )); then
      trap - INT; rm -f "$copy"
      echo "STOPPED watching: the server has not answered for about $(( max * (pause + 30) / 60 )) minutes. $label may still be running there."
      echo "When the server answers: ssh $HOST tail -n 40 $dir/log ; ssh $HOST cat $dir/rc (0 = it finished well)"
      return 255
    fi
    echo "Lost the connection to the server during $label; it keeps running there. Reconnecting in ${pause} s (try $tries of $max)." >&2
    sleep "$pause"
  done
}
