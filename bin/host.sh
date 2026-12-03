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
