#!/usr/bin/env bash
# PROCURATOR voice 0.8.11 (Dec 4 2026): apply the end-call playout fix to the running OpenClaw voice-call plugin.
# Without it, the realtime voice is cut off mid-sentence whenever it ends a call (see bin/patch-openclaw-endcall.mjs).
#
# Finds the voice-call realtime handler in the gateway (plugin folder in the OpenClaw state volume, or inside the
# pinned image), patches a copy, and:
#   - state volume: replaces the file in place (the original is kept as <file>.orig-0.8.11)
#   - image:        writes the patched file to $PATCH_DIR and mounts it read-only over the image's copy
#                   (compose.voice-endcall.yaml), so the pinned image itself is unchanged
# 0.59.1: the same step also adds the owner's own line (orders by phone), on servers that have the first fix too.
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
# 0.59.1: a server set up by the installer has no Node of its own; the gateway's is used then. The program and the file go in on
# standard input and the answer comes out on standard output, so nothing is written inside the container.
host_node(){ command -v node >/dev/null; }
RUNNER='
import fs from "node:fs";
const {patcher, src} = JSON.parse(fs.readFileSync(0, "utf8")), mode = process.argv.at(-1);
const m = await import("data:text/javascript;base64," + Buffer.from(patcher).toString("base64"));
const st = m.inspect(src), out = {state: st.state, code: 0};
if (mode === "--check") out.code = st.state === "patched" ? 0 : st.state === "patchable" ? 3 : 2;
else if (st.state !== "patched") try { out.text = m.patch(src); } catch { out.code = 2; }
process.stdout.write(JSON.stringify(out));'
PACK='import json, sys; print(json.dumps({"patcher": open(sys.argv[1]).read(), "src": open(sys.argv[2]).read()}))'
UNPACK='import json, sys
r = json.load(open(sys.argv[1]))
if r.get("text"): open(sys.argv[2], "w").write(r["text"])
print(r["state"]); sys.exit(r["code"])'
patcher(){ # --check|--apply FILE: the same words and exit codes as bin/patch-openclaw-endcall.mjs
  if host_node; then node "$PATCHER" "$1" "$2"; return; fi
  python3 -c "$PACK" "$PATCHER" "$2" | dc exec -T "$SVC" node --input-type=module -e "$RUNNER" -- "$1" > "$2.json" || return 2
  python3 -c "$UNPACK" "$2.json" "$2"
}

# A call in progress would drop when the gateway restarts.
JOURNAL="$ROOT/state/procurator-voice/tests.json"
if [[ "$MODE" != "--check" && -f "$JOURNAL" ]] && python3 -c 'import json,sys
j=json.load(open(sys.argv[1]))
sys.exit(1 if any(r.get("status") in ("attempting","uncertain","initiated","hangup_requested") for r in j.get("records",[])) else 0)' "$JOURNAL"; then :; elif [[ "$MODE" != "--check" && -f "$JOURNAL" ]]; then
  say "a call may be in progress (check /callstatus); try again when it has ended. Nothing changed."; exit 1
fi
# 0.59.1: nor while the owner is on the line giving orders.
if [[ "$MODE" != "--check" ]] && ! python3 -c 'import json,sys,time
try: calls=json.load(open(sys.argv[1])).get("calls") or []
except (OSError,ValueError): calls=[]
sys.exit(1 if any(c.get("status") in ("starting","active") and time.time()-c.get("at",0)/1000<1800 for c in calls) else 0)' "$ROOT/state/procurator-voice/owner-calls.json"; then
  say "you are on a call with your assistant; try again when it has ended. Nothing changed."; exit 1
fi

# 1. Where does the gateway load voice-call's realtime handler from?
HITS=$(dc exec -T "$SVC" sh -c 'grep -rl --include="realtime-handler-*.mjs" "async executeEndCallTool(params)" /home/node/.openclaw/extensions /app /usr/local/lib/node_modules /home/node/.npm-global 2>/dev/null | grep -v "\.orig-" | sort -u' || true)
if [[ -z "$HITS" ]]; then   # 0.59.1: where `plugins install` puts it on a new server; asked only when the older places have none
  HITS=$(dc exec -T "$SVC" sh -c 'grep -rl --include="realtime-handler-*.mjs" "async executeEndCallTool(params)" /home/node/.openclaw/npm/projects 2>/dev/null | grep -v "\.orig-\|\.openclaw-install-stage" | sort -u' || true)
fi
N=$(printf '%s\n' "$HITS" | grep -c . || true)
if [[ "$N" -eq 0 ]] && ! grep -q '"voice-call"' "$ROOT/state/openclaw.json" 2>/dev/null; then
  say "phone calls are not turned on here yet; nothing to do (Turn on calls applies this fix)"; exit 0
fi
if [[ "$N" -ne 1 ]]; then
  say "expected exactly one voice-call realtime handler in the gateway, found $N:"; printf '  %s\n' $HITS; say "nothing changed"; exit 2
fi
TARGET=$HITS; say "voice-call realtime handler: $TARGET"

WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
dc cp "$SVC:$TARGET" "$WORK/handler.mjs" >/dev/null
set +e; patcher --check "$WORK/handler.mjs"; STATE=$?; set -e
if [[ "$MODE" == "--check" ]]; then exit $STATE; fi
case $STATE in
  0) say "already patched; nothing to do"; exit 0 ;;
  3) ;;
  *) say "unrecognised OpenClaw code (new version?); nothing changed. Ask Claude to re-check the fix."; exit 2 ;;
esac
cp "$WORK/handler.mjs" "$WORK/handler.orig.mjs"
patcher --apply "$WORK/handler.mjs" >/dev/null
if host_node; then node --check "$WORK/handler.mjs"; fi
grep -q "PROCURATOR-PATCH endcall-playout v1" "$WORK/handler.mjs" || { say "the fix did not apply; nothing changed"; exit 2; }

# 2. Install it.
if [[ "$TARGET" == /home/node/.openclaw/* ]]; then
  HOSTDIR=$(dc config --format json | python3 -c 'import json,sys;c=json.load(sys.stdin)["services"]["openclaw-gateway"]
for v in c.get("volumes",[]):
  if v.get("target")=="/home/node/.openclaw": print(v["source"])')
  [[ -n "$HOSTDIR" ]] || { say "could not find the state volume on the host; nothing changed"; exit 2; }
  HOSTFILE="$HOSTDIR${TARGET#/home/node/.openclaw}"
  [[ -f "$HOSTFILE" ]] || { say "$HOSTFILE missing on the host; nothing changed"; exit 2; }
  [[ -e "$HOSTFILE.orig-0.8.11" ]] || cp -p "$HOSTFILE" "$HOSTFILE.orig-0.8.11"   # the untouched file, kept from the first time
  cat "$WORK/handler.mjs" > "$HOSTFILE"
  say "patched in place: $HOSTFILE (original kept as .orig-0.8.11)"
else
  install -d -m 0755 "$PATCH_DIR"
  NAME=$(basename "$TARGET")
  install -m 0644 "$WORK/handler.mjs" "$PATCH_DIR/$NAME"
  [[ -e "$PATCH_DIR/$NAME.orig" ]] || install -m 0644 "$WORK/handler.orig.mjs" "$PATCH_DIR/$NAME.orig"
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
dc up -d --no-build --force-recreate "$SVC" >/dev/null   # 0.59.1: forced, or a server that already had the first fix keeps running the old file
for i in $(seq 1 30); do dc exec -T "$SVC" true >/dev/null 2>&1 && break; sleep 2; done
if dc exec -T "$SVC" grep -q "PROCURATOR-PATCH endcall-playout v1" "$TARGET"; then
  say "OK: the gateway now waits for the voice's last words before hanging up"
else
  say "FAILED: the running gateway does not show the patch"; exit 1
fi
