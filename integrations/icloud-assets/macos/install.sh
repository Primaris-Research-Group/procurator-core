#!/bin/bash
# PROCURATOR iCloud assets, Mac companion for Apple Notes: install or remove it for this Mac user only. No administrator rights, no
# service, nothing at login, no download: three files are copied and checked against made-up notes.
#   bash install.sh
#   bash install.sh --uninstall
set -eu
umask 077
case "${PROCURATOR_LANG:-$(/usr/bin/defaults read -g AppleLanguages 2>/dev/null | tr -d '() \n"')}" in es*) ES=1 ;; *) ES= ;; esac
say() { if [ -n "$ES" ]; then echo "  $2"; else echo "  $1"; fi; }
stop() { say "STOPPED: $1" "DETENIDO: $2"; exit 1; }

[ "$(uname -s)" = Darwin ] || stop "This is for a Mac." "Esto es para una Mac."
[ "$(id -u)" != 0 ] || stop "Run it as your normal Mac user, not with sudo." "Ejecútelo con su usuario normal de la Mac, no con sudo."
HERE=$(cd "$(dirname "$0")" && pwd)
DIR="$HOME/Library/Application Support/PROCURATOR/icloud-assets"
FILES="companion.py notes.js harness.js"

if [ "${1:-}" = --uninstall ]; then
  rm -f "$DIR/pairing.json" "$DIR"/pairing.json.*
  for f in $FILES; do rm -f "$DIR/$f" "$DIR/$f.new"; done
  rmdir "$DIR" 2>/dev/null || true
  say "Removed. Your notes were not touched. Remove this Mac's Notes source on your server too, and switch off Notes for the program under System Settings > Privacy & Security > Automation." \
      "Eliminado. Sus notas no se tocaron. Quite también en su servidor el origen Notas de esta Mac y desactive Notas para el programa en Ajustes del Sistema > Privacidad y seguridad > Automatización."
  exit 0
fi
[ $# = 0 ] || stop "Unknown option: $1" "Opción desconocida: $1"

PY3=$(command -v python3 || true)
[ -n "$PY3" ] && "$PY3" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null || stop "Python 3.8 or later is needed." "Se necesita Python 3.8 o posterior."
for f in $FILES; do [ -f "$HERE/$f" ] || stop "Missing file: $f" "Falta el archivo: $f"; done
"$PY3" -I -B "$HERE/companion.py" probe || stop "Nothing was installed." "No se instaló nada."
"$PY3" -I -B "$HERE/companion.py" diagnose || stop "The synthetic checks failed on this Mac, so nothing was installed." "Las comprobaciones de prueba fallaron en esta Mac, así que no se instaló nada."
mkdir -p "$DIR"
chmod 700 "$DIR"
for f in $FILES; do cp "$HERE/$f" "$DIR/$f.new"; chmod 600 "$DIR/$f.new"; done
for f in $FILES; do mv -f "$DIR/$f.new" "$DIR/$f"; done
say "Installed: $DIR/companion.py" "Instalado: $DIR/companion.py"
say "Next: pair it (see README.md, step 2)." "Siguiente: vincúlelo (vea README.md, paso 2)."
