#!/usr/bin/env bash
# Stage 4 live pilot (web 0.52.1): copy a pilot run's evidence from the server to this Mac, for grading.
#   bash bin/pilot-fetch.sh           every pilot run kept on the server
#   bash bin/pilot-fetch.sh RUN       one run (the id in the "Live pilot RUN started" message)
#   bash bin/pilot-fetch.sh --list    what is on the server, with sizes; copies nothing
# The server keeps, per case, pictures of the page (after the open, each step and each approval card) and case.json (the answer,
# the steps, the recorded cards, the pages read, the measures and the judge's verdict). They land in
# "Claude outputs/pilot-evidence/RUN/CASE-LANE/" in this folder, which git ignores. Nothing on the server is changed or deleted.
# To free the server's space after grading:  ssh "$HOST" rm -r /var/lib/procurator-web/bench-pilot/RUN   (yours to run).
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/host.sh"
cd "$(dirname "$0")/.."
REMOTE=/var/lib/procurator-web/bench-pilot
OUT="Claude outputs/pilot-evidence"
if [[ "${1:-}" == "--list" ]]; then
  ssh "$HOST" "test -d $REMOTE && du -sh $REMOTE/* 2>/dev/null || echo 'No pilot evidence on the server yet.'"; exit 0
fi
RUN="${1:-}"
if [[ -n "$RUN" && ! "$RUN" =~ ^[a-f0-9]{8}$ ]]; then echo "A run id is eight letters and digits, e.g. 3f9a1c2e."; exit 2; fi
if ! ssh "$HOST" "test -d $REMOTE${RUN:+/$RUN}"; then echo "No pilot evidence on the server${RUN:+ for run $RUN} yet. Send /webbench pilot P01 first."; exit 1; fi
mkdir -p "$OUT"
rsync -az "$HOST:$REMOTE/${RUN:+$RUN/}" "$OUT/${RUN:+$RUN/}"
echo "Copied to: $(pwd)/$OUT"
for d in "$OUT"/*/; do
  [[ -d "$d" ]] || continue
  echo "  run $(basename "$d"): $(find "$d" -name case.json | wc -l | tr -d ' ') cases, $(find "$d" -name '*.jpg' -o -name '*.png' | wc -l | tr -d ' ') pictures, $(du -sh "$d" | cut -f1)"
done
echo "Tell Claude the run id; the grading sheet is built from these files."
