#!/bin/bash
# PROCURATOR for Mac (0.57.4): sets up this Mac's browser for your PROCURATOR server, as you (no administrator password).
# The installer package opens this once; open it again any time from /Library/Application Support/PROCURATOR.
# 0.58.8: in the language of this Mac (Spanish or English); one key switches it at the start.
R="/Library/Application Support/PROCURATOR"
export PROCURATOR_NODE="$R/runtime/current/node/bin/node"
export PROCURATOR_PY3="$R/runtime/current/python/bin/python3"
export PROCURATOR_NODE_MODULES="$R/node_modules"
# A new Mac has no server yet: the join line names it. A Mac that already joined keeps its connection.
export PROCURATOR_HOST="root@not-joined.invalid" PROCURATOR_KEEP_RELAY=1 PROCURATOR_WRAPPED=1
C="$HOME/Procurator/browser/config.json"
if [ -f "$C" ] && grep -q '"relay"' "$C" && ! grep -q 'not-joined.invalid' "$C"; then export PROCURATOR_SKIP_JOIN=1; fi
L="${PROCURATOR_LANG:-$(defaults read -g AppleLanguages 2>/dev/null | sed -n 's/^[^A-Za-z]*\([A-Za-z][A-Za-z]\).*/\1/p' | head -1)}"
case "$L" in es*) L=es;; *) L=en;; esac
p() { if [ "$L" = es ]; then printf '%s\n' "$2"; else printf '%s\n' "$1"; fi; }
# 0.58.9: the top of the window: the wordmark and, under it in amber, what this window does.
B=''; A=''; N=''; if [ -t 1 ]; then B=$(printf '\033[1m'); A=$(printf '\033[38;5;214m'); N=$(printf '\033[0m'); fi
clear
printf '\n  %sPROCURATOR%s\n' "$B" "$N"
printf '  %s%s%s\n\n' "$A" "$(p "Mac setup" "Configuración de la Mac")" "$N"
if [ -z "${PROCURATOR_LANG:-}" ] && [ -t 0 ]; then
  p "Español: pulse la tecla E. (In English in 6 seconds, or press Enter.)" "English: press the N key. (En español en 6 segundos, o pulse Enter.)"
  K=""; read -r -n 1 -t 6 K || true
  case "$K" in e|E) L=es;; n|N) L=en;; esac
  echo
fi
export PROCURATOR_LANG="$L"
V="$(cat "$R/VERSION" 2>/dev/null)"
p "PROCURATOR for Mac $V: setting up this Mac's browser" "PROCURATOR para Mac $V: configurando el navegador de esta Mac"
echo
bash "$R/worker/install-procurator-browser-mac.sh"
rc=$?
echo
if [ $rc -eq 0 ]; then p "Finished. You can close this window." "Listo. Puede cerrar esta ventana."
elif [ $rc -eq 3 ]; then p "Not finished: this Mac is not added yet (above). To try again, open \"Set Up PROCURATOR\" in $R." "Falta un paso: esta Mac no se añadió todavía (vea arriba). Para intentarlo otra vez, abra \"Set Up PROCURATOR\" en $R."
else p "Setup stopped (above). Fix that, then open \"Set Up PROCURATOR\" again in $R." "La configuración se detuvo (arriba). Resuélvalo y abra otra vez \"Set Up PROCURATOR\" en $R."; fi
read -r -p "$(p "Press Enter to close. " "Pulse Enter para cerrar. ")" _ || true
