#!/usr/bin/env bash
# connector-policy.json is what connectors.py generates now, the same in the three plugins, and lists slack_read.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.." || exit 1
tmp=$(mktemp) || exit 1
trap 'rm -f "$tmp"' EXIT
env -u PROCURATOR_CONNECTOR_GATE python3 integrations/web/connectors.py policy "$tmp" || { echo "FAIL: the policy could not be generated"; exit 1; }
for p in web mail voice; do
  cmp -s "$tmp" "integrations/$p-plugin/connector-policy.json" || { echo "FAIL: integrations/$p-plugin/connector-policy.json is stale"; exit 1; }
done
grep -q '"slack_read"' "$tmp" || { echo "FAIL: slack_read is not in the policy"; exit 1; }
echo "OK: connector-policy.json is freshly generated and identical in the web, mail and voice plugins"
