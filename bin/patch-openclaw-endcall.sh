#!/usr/bin/env bash
# PROCURATOR voice 0.8.11 (Dec 4 2026): apply the end-call playout fix to the running OpenClaw voice-call plugin.
# Without it, the realtime voice is cut off mid-sentence whenever it ends a call (see bin/patch-openclaw-endcall.mjs).
#
# Finds the voice-call realtime handler in the gateway (plugin folder in the OpenClaw state volume, or inside the
# pinned image), patches a copy, and:
#   - state volume: replaces the file in place (the original is kept as <file>.orig-0.8.11)
#   - image:        writes the patched file to $PATCH_DIR and mounts it read-only over the image's copy
#                   (compose.voice-endcall.yaml), so the pinned image itself is unchanged
# Then recreates the gateway and checks the patch is live. Refuses, changing nothing, if the code is not recognised.
# Usage: sudo bash bin/patch-openclaw-endcall.sh [--check]
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
MODE=${1:-apply}
PATCHER="$ROOT/bin/patch-openclaw-endcall.mjs"
PATCH_DIR=/var/lib/procurator-voice/openclaw-patch
OVERLAY="$ROOT/compose.voice-endcall.yaml"
SVC=openclaw-gateway
say(){ echo "[endcall-patch] $*"; }
COMPOSE_FILES=(-f compose.yaml)
for f in compose.private.yaml compose.web.yaml compose.mail.yaml compose.voice.yaml compose.google.yaml compose.voice-endcall.yaml; do
  [[ -f "$f" ]] && COMPOSE_FILES+=(-f "$f")
done
dc(){ docker compose "${COMPOSE_FILES[@]}" "$@"; }
[[ -f compose.voice.yaml ]] || { say "phone calls are not set up on this box; nothing to do"; exit 0; }
command -v node >/dev/null || { say "node is required on the host"; exit 1; }

# A call in progress would drop when the gateway restarts.
JOURNAL="$ROOT/state/procurator-voice/tests.json"
if [[ "$MODE" != "--check" && -f "$JOURNAL" ]] && python3 -c 'import json,sys
j=json.load(open(sys.argv[1]))
sys.exit(1 if any(r.get("status") in ("attempting","uncertain","initiated","hangup_requested") for r in j.get("records",[])) else 0)' "$JOURNAL"; then :; elif [[ "$MODE" != "--check" && -f "$JOURNAL" ]]; then
  say "a call may be in progress (check /callstatus); try again when it has ended. Nothing changed."; exit 1
fi

# 1. Where does the gateway load voice-call's realtime handler from?
HITS=$(dc exec -T "$SVC" sh -c 'grep -rl --include="realtime-handler-*.mjs" "async executeEndCallTool(params)" /home/node/.openclaw/extensions /app /usr/local/lib/node_modules /home/node/.npm-global 2>/dev/null | grep -v "\.orig-" | sort -u' || true)
N=$(printf '%s\n' "$HITS" | grep -c . || true)
if [[ "$N" -ne 1 ]]; then
  say "expected exactly one voice-call realtime handler in the gateway, found $N:"; printf '  %s\n' $HITS; say "nothing changed"; exit 2
fi
TARGET=$HITS; say "voice-call realtime handler: $TARGET"

WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
dc cp "$SVC:$TARGET" "$WORK/handler.mjs" >/dev/null
set +e; node "$PATCHER" --check "$WORK/handler.mjs"; STATE=$?; set -e
if [[ "$MODE" == "--check" ]]; then exit $STATE; fi
case $STATE in
  0) say "already patched; nothing to do"; exit 0 ;;
  3) ;;
  *) say "unrecognised OpenClaw code (new version?); nothing changed. Ask Claude to re-check the fix."; exit 2 ;;
esac
cp "$WORK/handler.mjs" "$WORK/handler.orig.mjs"
node "$PATCHER" --apply "$WORK/handler.mjs" >/dev/null
node --check "$WORK/handler.mjs"

# 2. Install it.
if [[ "$TARGET" == /home/node/.openclaw/* ]]; then
  HOSTDIR=$(dc config --format json | python3 -c 'import json,sys;c=json.load(sys.stdin)["services"]["openclaw-gateway"]
for v in c.get("volumes",[]):
  if v.get("target")=="/home/node/.openclaw": print(v["source"])')
  [[ -n "$HOSTDIR" ]] || { say "could not find the state volume on the host; nothing changed"; exit 2; }
  HOSTFILE="$HOSTDIR${TARGET#/home/node/.openclaw}"
  [[ -f "$HOSTFILE" ]] || { say "$HOSTFILE missing on the host; nothing changed"; exit 2; }
  cp -p "$HOSTFILE" "$HOSTFILE.orig-0.8.11"
  cat "$WORK/handler.mjs" > "$HOSTFILE"
  say "patched in place: $HOSTFILE (original kept as .orig-0.8.11)"
else
  install -d -m 0755 "$PATCH_DIR"
  NAME=$(basename "$TARGET")
  install -m 0644 "$WORK/handler.mjs" "$PATCH_DIR/$NAME"
  install -m 0644 "$WORK/handler.orig.mjs" "$PATCH_DIR/$NAME.orig"
  IMAGE=$(grep '^OPENCLAW_IMAGE=' .env | cut -d= -f2-)
  cat > "$OVERLAY" <<YAML
# Written by bin/patch-openclaw-endcall.sh (PROCURATOR voice 0.8.11) for $IMAGE.
# Mounts the end-call playout fix over the image's voice-call realtime handler. Delete this file to undo.
services:
  openclaw-gateway:
    volumes:
      - $PATCH_DIR/$NAME:$TARGET:ro
YAML
  COMPOSE_FILES+=(-f compose.voice-endcall.yaml)
  say "overlay written: $OVERLAY"
fi

# 3. Restart the gateway and confirm the running copy is patched.
say "recreating the gateway (calls in progress would drop; none should be running)"
dc up -d --no-build "$SVC" >/dev/null
for i in $(seq 1 30); do dc exec -T "$SVC" true >/dev/null 2>&1 && break; sleep 2; done
if dc exec -T "$SVC" grep -q "PROCURATOR-PATCH endcall-playout v1" "$TARGET"; then
  say "OK: the gateway now waits for the voice's last words before hanging up"
else
  say "FAILED: the running gateway does not show the patch"; exit 1
fi
