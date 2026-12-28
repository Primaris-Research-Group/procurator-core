#!/bin/bash
# PROCURATOR iCloud assets, Mac companion for iCloud Reminders: build, install or remove it for this Mac user only. No administrator
# rights, no service, nothing at login, no download. One small app is compiled here from Reminders.swift; it reads no reminder now.
#   bash install-reminders.sh
#   bash install-reminders.sh --uninstall
set -eu
umask 077
case "${PROCURATOR_LANG:-$(/usr/bin/defaults read -g AppleLanguages 2>/dev/null | tr -d '() \n"')}" in es*) ES=1 ;; *) ES= ;; esac
say() { if [ -n "$ES" ]; then echo "  $2"; else echo "  $1"; fi; }
stop() { say "STOPPED: $1" "DETENIDO: $2"; exit 1; }

[ "$(uname -s)" = Darwin ] || stop "This is for a Mac." "Esto es para una Mac."
[ "$(id -u)" != 0 ] || stop "Run it as your normal Mac user, not with sudo." "Ejecútelo con su usuario normal de la Mac, no con sudo."
HERE=$(cd "$(dirname "$0")" && pwd)
DIR="${HOME:?}/Library/Application Support/PROCURATOR/icloud-reminders"
FILES="companion.py reminders.py reminders_fixture.py"
NAME="PROCURATOR Reminders"

if [ "${1:-}" = --uninstall ]; then
  rm -f "${DIR:?}/pairing.json" "${DIR:?}"/pairing.json.*
  for f in $FILES; do rm -f "${DIR:?}/${f:?}" "${DIR:?}/${f:?}.new"; done
  rm -rf "${DIR:?}/${NAME:?}.app" "${DIR:?}/${NAME:?}.app.new"
  rmdir "$DIR" 2>/dev/null || true
  say "Removed. Your reminders were not touched. Remove this Mac's Reminders source on your server too, and switch off PROCURATOR Reminders under System Settings > Privacy & Security > Reminders." \
      "Eliminado. Sus recordatorios no se tocaron. Quite también en su servidor el origen Recordatorios de esta Mac y desactive PROCURATOR Reminders en Ajustes del Sistema > Privacidad y seguridad > Recordatorios."
  exit 0
fi
[ $# = 0 ] || stop "Unknown option: $1" "Opción desconocida: $1"

[ "$(/usr/bin/sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || stop "macOS 14 or later is needed." "Se necesita macOS 14 o posterior."
/usr/bin/xcode-select -p >/dev/null 2>&1 || stop "Apple's command line tools are needed. Install them with: xcode-select --install" "Se necesitan las herramientas de línea de comandos de Apple. Instálelas con: xcode-select --install"
PY3=$(command -v python3 || true)
[ -n "$PY3" ] && "$PY3" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null || stop "Python 3.9 or later is needed." "Se necesita Python 3.9 o posterior."
for f in $FILES Reminders.swift Reminders-Info.plist; do [ -f "$HERE/$f" ] || stop "Missing file: $f" "Falta el archivo: $f"; done
"$PY3" -I -B "$HERE/reminders.py" diagnose || stop "The checks failed on this Mac, so nothing was installed." "Las comprobaciones fallaron en esta Mac, así que no se instaló nada."

BUILD=$(mktemp -d)
trap 'rm -rf "${BUILD:?}"' EXIT
APP="$BUILD/$NAME.app"
mkdir -p "$APP/Contents/MacOS"
cp "$HERE/Reminders-Info.plist" "$APP/Contents/Info.plist"
/usr/bin/xcrun swiftc -swift-version 5 -O -module-name ProcuratorReminders -target "$(uname -m)-apple-macos14.0" -o "$APP/Contents/MacOS/$NAME" "$HERE/Reminders.swift" ||
  stop "The app could not be built, so nothing was installed." "No se pudo compilar la aplicación, así que no se instaló nada."
/usr/bin/codesign --force --sign - "$APP" || stop "The app could not be signed for this Mac, so nothing was installed." "No se pudo firmar la aplicación para esta Mac, así que no se instaló nada."
"$APP/Contents/MacOS/$NAME" check || stop "The app's date checks failed, so nothing was installed." "Las comprobaciones de fechas de la aplicación fallaron, así que no se instaló nada."

mkdir -p "$DIR"
chmod 700 "$DIR"
for f in $FILES; do cp "$HERE/$f" "$DIR/$f.new"; chmod 600 "$DIR/$f.new"; done
rm -rf "${DIR:?}/${NAME:?}.app.new"
cp -R "$APP" "$DIR/$NAME.app.new"
rm -rf "${DIR:?}/${NAME:?}.app"
mv "$DIR/$NAME.app.new" "$DIR/$NAME.app"
for f in $FILES; do mv -f "$DIR/$f.new" "$DIR/$f"; done
say "Installed: $DIR/reminders.py" "Instalado: $DIR/reminders.py"
say "Next: pair it (see README-reminders.md, step 2)." "Siguiente: vincúlelo (vea README-reminders.md, paso 2)."
