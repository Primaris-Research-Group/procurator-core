#!/usr/bin/env bash
# PROCURATOR browser battery (web 0.55.1): the machine-side browser checks before shipping, in one command, with a report.
# Runs on the Mac (or any machine with Chrome, Node and the worker's playwright-core). Needs no droplet, account or key.
#   bash bin/browser-battery.sh --label codex-1                      phases 1, 2, 4 and 7; report in battery-results/<date>-codex-1/
#   bash bin/browser-battery.sh --label codex-2 --baseline battery-results/<date>-codex-1/result.json
#   bash bin/browser-battery.sh --label quick --no-live              without the live sites (phases 1, 2 and 4)
# Phases: 1 contract checks · 2 every unit suite, including the real-Chrome driver tests · 4 the lab pages in driver mode against
# tests/browser_battery/lab_baseline.json · 7 twelve public sites, read only (tests/browser_battery/live_sites.json).
# Plan and the human checks that follow: project doc claude/PROCURATOR_SHIP_TEST_STRATEGY_AND_BROWSER_BATTERY_2026-12-01.md.
set -euo pipefail
cd "$(dirname "$0")/.."
LABEL=run; BASE=""; LIVE=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --label) LABEL="$2"; shift 2;;
    --baseline) BASE="$2"; shift 2;;
    --no-live) LIVE=0; shift;;
    *) echo "unknown option: $1"; exit 2;;
  esac
done
OUT="battery-results/$(date +%Y%m%d-%H%M)-${LABEL//[^A-Za-z0-9_-]/}"
mkdir -p "$OUT"
export BATTERY_OUT="$PWD/$OUT"
PHASES=(--phase 1 --phase 2 --phase 4); [[ $LIVE == 1 ]] && PHASES+=(--phase 7)
echo "Browser battery → $OUT"
set +e
bash bin/test-machine.sh "${PHASES[@]}" --strict --json "$OUT/result.json" 2>&1 | tee "$OUT/log.txt"
CODE=${PIPESTATUS[0]}
set -e
python3 bin/battery-report.py "$OUT" ${BASE:+--baseline "$BASE"} || true
echo "Report: $OUT/report.md"
# 0.55.1 (Codex pass 1, HAR-05): any FAIL fails the battery, not only a release blocker.
FAILS=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['counts'].get('FAIL',0))" "$OUT/result.json" 2>/dev/null || echo 1)
if [[ "$FAILS" != "0" && "$CODE" == "0" ]]; then CODE=1; fi
exit "$CODE"
