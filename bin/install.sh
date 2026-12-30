#!/usr/bin/env bash
# PROCURATOR box installer: a fresh Ubuntu 24.04 server -> running gateway + brokers, in one command (distributable plan Phase 2, first cut).
#
#   curl -fsSL https://<release host>/install.sh | sudo bash -s -- --repo https://github.com/<org>/procurator.git [--domain box.example.com]
#   or, from a checkout:   sudo bash bin/install.sh --local
#
# What it does, idempotently (a second run upgrades):
#   1. checks the OS, memory and disk; installs Docker Engine + compose plugin, git, python3, curl (apt);
#   2. puts the code in /opt/procurator (clone or pull; --local uses the checkout it runs from);
#   3. runs bin/initialize.py (private .env, state dirs, gateway token) if there is no .env yet;
#   4. writes /etc/procurator/instance.env (DOMAIN, EDITION, TIMEZONE) for the brokers, the Setup pages and the TLS proxy;
#      the edition follows the files (0.46.1): EDITION=x when the PROCURATOR-X add-on is present (integrations/web/addons/x.json,
#      installed by its own repository's install-x.sh), else standard. --edition is still accepted and must agree;
#   5. installs the broker systemd units found under integrations/*/procurator-*.service and enables them;
#   6. pulls the pinned OpenClaw image and starts Docker Compose (upstream file + private overlays present in the repo);
#   7. puts a TLS proxy (Caddy, automatic HTTPS) in front of the dashboard — on your domain, or on a free
#      <your-ip>.sslip.io name when you have none — and waits for the gateway health check;
#   8. prints a ONE-TIME SETUP LINK. Open it in any browser: model key, Telegram bot, and one tap on your phone to pair.
#      (Prefer the terminal? Answer T when asked, or run: sudo python3 bin/connect-accounts.py)
#
#   sudo bash bin/install.sh --setup-link [--reconfigure]   print a fresh setup link (the old one stops working)
#
# 0.57.4 (Install Manager, plan Track A):
#   --claim-hash HEX      the no-terminal start: the start page put this hash in the droplet's user data (cloud-init); the person
#                         who holds the matching token opens /assistant/dashboard/setup/claim once and lands on the setup link
#   --household           a household box (a member's server that an admin made): shown in setup; admin keys are tracked
#   --admin-key 'KEY lbl' adds the household admin's login key (sudo procurator admin-key ... later)
#   --release URL         install a SIGNED release (RELEASE.json, its signature, MANIFEST.sha256, the archive) instead of a git
#                         checkout; refused until RELEASE_PUBKEY below is set (fresh servers only in 0.57.4)
#   --lang es | en        0.58.8: the language of this installer and of the setup page it opens (and of PROCURATOR). Without it a
#                         fresh install in a terminal asks once; an upgrade keeps the language the box has.
#   --no-firewall         leave the firewall alone (a fresh install otherwise allows only 22, 80 and 443)
#   A fresh install also turns on automatic security updates, and every run probes outgoing mail (port 587) and writes
#   SMTP_OUT=open|blocked to /etc/procurator/instance.env, so Setup can say when mail must be sent through Google sign-in.
#   At the end the setup link is also printed as a QR code. `sudo procurator setup` and `sudo procurator doctor` show the rest.
#
# 0.57.0: the whole installer runs inside main(), called on the last line. Started from a pipe (curl | sudo bash), bash has then
# read all of it before any step runs, so a program that reads its standard input (docker compose run did, on Dec 3) cannot
# swallow the rest of the script, and a download cut off half way runs nothing. Standard input is /dev/null for every step;
# the two questions at the end read the terminal itself.
#
# The installer never asks for or prints a secret. Keys and the bot token are typed into the setup page (or hidden, on this console)
# and go straight to .env (0600) on this box.
set -euo pipefail

# 0.58.8: every message is written twice, English then Spanish; pick prints the one for ILANG (en or es, set in main).
pick() { if [[ "${ILANG:-en}" == es && -n "${2:-}" ]]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }
tell() { printf '%s\n' "$(pick "$@")"; }
say()  { printf '\033[1;38;5;214m==>\033[0m %s\n' "$(pick "$@")"; }   # 0.56.2: the brand's amber (256-colour 214)
# 0.58.9: the top of a PROCURATOR window: the wordmark and, under it in amber, what this window does. Colour only in a terminal.
brand() {
  local b='' a='' r=''
  if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then b=$'\033[1m'; a=$'\033[38;5;214m'; r=$'\033[0m'; fi
  printf '\n  %sPROCURATOR%s\n  %s%s%s\n\n' "$b" "$r" "$a" "$(pick "$@")" "$r"
}
fail() { printf '\033[1;31m%s\033[0m %s\n' "$(pick STOP: ALTO:)" "$(pick "$@")" >&2; exit 1; }
lang_code() { case "$(printf '%s' "$1" | tr 'A-Z' 'a-z')" in es|es[-_.]*|esp|spa|spanish|espa*ol) echo es;; en|en[-_.]*|eng|english|ingl*s) echo en;; esac; }

# 0.57.0: an upgrade must not die on a file somebody edited by hand on the server (the Dec 3 install left a hand-edited
# compose.private.yaml on a member's box, and this release changes that file). Called before the pull, in $1 = the checkout,
# $2 = the branch already fetched. File modes are ignored (the installer itself changes them).
#   - compose.private.yaml whose only change is on the PROCURATOR_OWNER_ID / PROCURATOR_PUBLIC_BASE lines: that is the known
#     hand fix this release makes itself. The edited copy is kept beside it and the release's file is used.
#   - any other edited file the update also changes: stop, name it, and say how to keep a copy. Nothing is discarded silently.
#   - edited files the update does not touch: left alone, listed once.
# 0.59.2: an add-on (PROCURATOR-X) names the releases it works with. That was checked only after the new code was in place, so a
# server with an older X stopped halfway through an upgrade. Now it is read before anything changes. $1 the box's folder, $2 what
# is about to be installed (a git ref). Prints one line per add-on that does not fit: name, tab, its range, tab, the new release.
addons_that_do_not_fit() {
  compgen -G "$1/integrations/web/addons/*.json" >/dev/null || return 0
  git -C "$1" show "$2:RELEASE.json" 2>/dev/null | python3 -c 'if True:
    import glob, json, os, sys
    box = sys.argv[1] + "/integrations/web"
    os.environ["PROCURATOR_ADDONS_DIR"] = box + "/none"      # only its version rules are wanted, not the add-ons themselves
    sys.path.insert(0, box)
    import addons
    new = json.load(sys.stdin)["version"]
    for f in sorted(glob.glob(box + "/addons/*.json")):
        m = json.load(open(f)); r = m.get("requires"); spec = r.get("core") if isinstance(r, dict) else r
        if spec and not addons.satisfies(new, spec):
            print("%s\t%s\t%s" % (str(m.get("title") or m.get("id") or f).split(":")[0], spec, new))
  ' "$1" 2>/dev/null || true
}
regenerate_addons() {   # the add-on list, the plugin's declared tools and the connector policy, for exactly the add-ons present
  python3 integrations/web/addons.py generate >/dev/null
  python3 integrations/web/connectors.py policy integrations/web-plugin/connector-policy.json >/dev/null
  cp integrations/web-plugin/connector-policy.json integrations/mail-plugin/connector-policy.json
  cp integrations/web-plugin/connector-policy.json integrations/voice-plugin/connector-policy.json
}
settle_local_edits() {
  local dest="$1" branch="$2" f changed incoming clash="" kept="" stamp lines other
  git -C "$dest" config core.fileMode false
  changed=$(git -C "$dest" diff --name-only HEAD 2>/dev/null || true)
  [[ -n "$changed" ]] || return 0
  incoming=$(git -C "$dest" diff --name-only HEAD "origin/$branch" 2>/dev/null || true)
  stamp=$(date -u +%Y%m%d-%H%M%S)
  while IFS= read -r f; do
    [[ -n "$f" ]] || continue
    lines=$(git -C "$dest" diff -U0 HEAD -- "$f" | grep -E '^[+-][^+-]' || true)
    other=$(grep -Ev 'PROCURATOR_(OWNER_ID|PUBLIC_BASE)' <<<"$lines" || true)
    if [[ "$f" == compose.private.yaml && -n "$lines" && -z "$other" ]]; then
      cp -p "$dest/$f" "$dest/$f.edited-$stamp"
      git -C "$dest" checkout -q -- "$f"
      say "compose.private.yaml had the hand fix for the owner id that this release now includes: using the release's file (your copy: $f.edited-$stamp)" \
      "compose.private.yaml tenía el arreglo manual del id del propietario que esta versión ya incluye: se usa el archivo de la versión (su copia: $f.edited-$stamp)"
    elif grep -Fxq -- "$f" <<<"$incoming"; then
      clash+="    $f"$'\n'
    else
      kept+=" $f"
    fi
  done <<<"$changed"
  if [[ -n "$clash" ]]; then
    if [[ "${ILANG:-en}" == es ]]; then
      printf '\033[1;31mALTO:\033[0m Esta actualización cambia archivos que alguien editó a mano en este servidor:\n%s' "$clash" >&2
      printf '  Ver un cambio:           git -C %s diff ARCHIVO\n  Guardar una copia:       cp %s/ARCHIVO %s/ARCHIVO.mio\n  Aceptar la actualización: git -C %s checkout -- ARCHIVO     y vuelva a ejecutar el instalador.\n  No se cambió nada.\n' "$dest" "$dest" "$dest" "$dest" >&2
      return 1
    fi
    printf '\033[1;31mSTOP:\033[0m This update changes files that were edited by hand on this server:\n%s' "$clash" >&2
    printf '  See an edit:      git -C %s diff FILE\n  Keep a copy:      cp %s/FILE %s/FILE.mine\n  Take the update:  git -C %s checkout -- FILE     then run the installer again.\n  Nothing was changed.\n' "$dest" "$dest" "$dest" "$dest" >&2
    return 1
  fi
  [[ -z "$kept" ]] || say "Edited by hand on this server and not touched by this update (left as they are):$kept" \
      "Editados a mano en este servidor y no tocados por esta actualización (se dejan como están):$kept"
}

main() {
# Run on the wrong computer (Dec 21: pasted into a Mac's Terminal, it stopped with "bad substitution"). This comes before anything
# else and is written for the Mac's old bash 3.2. Nothing has been read, asked or changed yet.
case "$(uname -s)" in
  Linux) ;;
  *) case " $* " in *" -h "*|*" --help "*) ;; *)
    printf '%s\n' "" \
      "STOP: this installs PROCURATOR on your SERVER (Ubuntu), and this computer is not one. Nothing was changed here." \
      "  Open your server's console (DigitalOcean: your droplet > Console) and paste the same lines there." \
      "  To add this computer to PROCURATOR, use its own installer: PROCURATOR-for-Mac.pkg or PROCURATOR-for-Windows.cmd." "" \
      "ALTO: esto instala PROCURATOR en su SERVIDOR (Ubuntu), y esta computadora no lo es. Aquí no se cambió nada." \
      "  Abra la consola de su servidor (DigitalOcean: su droplet > Console) y pegue allí las mismas líneas." \
      "  Para añadir esta computadora a PROCURATOR, use su propio instalador: PROCURATOR-for-Mac.pkg o PROCURATOR-for-Windows.cmd." "" >&2
    exit 1;; esac;;
esac
# 0.57.4 (plan A5): the public half of the Primaris Research Group release key. Set when the first signed release is published
# (python3 bin/release_files.py keygen prints it). Empty: --release is refused and the git route is used.
RELEASE_PUBKEY=""
REPO=""; BRANCH="main"; DOMAIN=""; LOCAL=0; TZ_NAME="${TZ:-America/New_York}"; DEST=/opt/procurator; EDITION=""
LINK_ONLY=0; RECONFIGURE=0; NO_PROXY=0; WEB_STATE=/var/lib/procurator-web
CLAIM_HASH=""; HOUSEHOLD=0; ADMIN_KEY=""; FIREWALL=1; RELEASE_URL=""
BRANDED=0; ILANG=en; LANG_SET=0          # LANG_SET=1: somebody chose the language (--lang, or the question below), so it is kept for the box
while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) REPO="$2"; shift 2;;
    --branch) BRANCH="$2"; shift 2;;
    --domain) DOMAIN="$2"; shift 2;;
    --timezone) TZ_NAME="$2"; shift 2;;
    --edition) EDITION="$2"; shift 2;;
    --setup-link) LINK_ONLY=1; shift;;
    --reconfigure) RECONFIGURE=1; shift;;
    --no-proxy) NO_PROXY=1; shift;;
    --dest) DEST="$2"; shift 2;;
    --local) LOCAL=1; shift;;
    --claim-hash) CLAIM_HASH="${2,,}"; shift 2;;
    --household) HOUSEHOLD=1; shift;;
    --admin-key) ADMIN_KEY="$2"; HOUSEHOLD=1; shift 2;;
    --no-firewall) FIREWALL=0; shift;;
    --lang|--lang=*|--language|--language=*)
      if [[ "$1" == *=* ]]; then LVAL="${1#*=}"; shift; else LVAL="${2:-}"; shift; [[ $# -gt 0 ]] && shift; fi
      ILANG=$(lang_code "$LVAL"); LANG_SET=1
      [[ -n "$ILANG" ]] || { ILANG=en; fail "--lang is es (Español) or en (English). / --lang es (Español) o en (English)."; };;
    --release) RELEASE_URL="${2%/}"; shift 2;;
    -h|--help) [[ -f "$0" ]] && sed -n '2,/^set -euo pipefail/p' "$0" | sed '$d' || echo "See docs/install.md"; exit 0;;
    *) tell "Unknown option: $1" "Opción desconocida: $1"; exit 2;;
  esac
done

# ---------- 0. language (0.58.8) ----------
# --lang wins. A box that is already installed keeps its language. A fresh install in a terminal asks once, before anything else.
# With nobody to ask (cloud-init, a pipe with no terminal) it goes on in English and the setup page follows the browser.
if [[ $LANG_SET -eq 0 ]]; then
  SAVED=$(head -c 8 /run/procurator-web/language 2>/dev/null | tr -dc 'a-z' || true)
  [[ -n "$SAVED" ]] || SAVED=$(grep '^PROCURATOR_LANGUAGE=' /etc/procurator/instance.env 2>/dev/null | cut -d= -f2- || true)
  if [[ -n "$(lang_code "$SAVED")" ]]; then
    ILANG=$(lang_code "$SAVED")
  elif [[ $LINK_ONLY -eq 0 && ! -f /etc/procurator/instance.env && $EUID -eq 0 && -r /dev/tty && -t 1 ]]; then
    brand "Server setup / Instalación del servidor"; BRANDED=1
    printf '    1) English\n    2) Español\n\n  Type 1 or 2 and press Enter / Escriba 1 o 2 y pulse Enter: '
    CHOICE=""
    read -r -t 300 CHOICE </dev/tty || true
    echo
    case "${CHOICE,,}" in 2*|es*) ILANG=es; LANG_SET=1;; 1*|en*) ILANG=en; LANG_SET=1;; esac
  fi
fi

[[ -z "$EDITION" || "$EDITION" == "standard" || "$EDITION" == "x" ]] || fail "--edition is standard (PROCURATOR) or x (PROCURATOR-X, an add-on)." \
      "--edition es standard (PROCURATOR) o x (PROCURATOR-X, un complemento)."
[[ $EUID -eq 0 ]] || fail "Run as root (sudo)." \
      "Ejecútelo como root (sudo)."
[[ -z "$CLAIM_HASH" || "$CLAIM_HASH" =~ ^[0-9a-f]{64}$ ]] || fail "--claim-hash is the 64-character hash the start page gave you." \
      "--claim-hash es el código de 64 caracteres que le dio la página de inicio."

keep_language() {   # 0.58.8: the box's language, on a box that is already installed (integrations/web/language_cli.py)
  [[ -f "$DEST/integrations/web/language_cli.py" ]] || return 0
  python3 "$DEST/integrations/web/language_cli.py" "$1" >/dev/null 2>&1 || say "The language could not be saved. Set it later: send /language $1 to your bot." \
      "No se pudo guardar el idioma. Cámbielo después: envíe /language $1 a su bot."
}
mint_link() {   # prints the one-time setup URL (integrations/web/setup_wizard.py); needs DOMAIN
  local args=(mint --base "https://${DOMAIN}" --state-dir "$WEB_STATE")
  [[ $RECONFIGURE -eq 1 ]] && args+=(--reconfigure)
  python3 "$DEST/integrations/web/setup_wizard.py" "${args[@]}"
}
show_link() {   # 0.59.2: the setup link and its QR code, the warning first (Dec 22: both were photographed, twice). $1 = the link
  tell "  !! Whoever opens this link becomes the owner of this server. Do not photograph it, screenshot it or send it to anyone." \
       "  !! Quien abra este enlace será el propietario de este servidor. No le haga fotos ni capturas, y no se lo envíe a nadie."
  tell "     It is for the person who will use PROCURATOR. It works once, in the next 24 hours." \
       "     Es para la persona que usará PROCURATOR. Sirve una sola vez, en las próximas 24 horas."
  echo; echo "      $1"; echo
  python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import qr; print(qr.terminal(sys.argv[2], ansi=sys.stdout.isatty()))' "$DEST/integrations/web" "$1" 2>/dev/null || true
  tell "  Scan the code with your phone's camera, or open the link on your computer." \
       "  Escanee el código con la cámara de su teléfono, o abra el enlace en su computadora."
  tell "  Did somebody else see it? Make a new one, and this one stops working:  sudo procurator setup-link" \
       "  ¿Lo vio alguien más? Cree uno nuevo, y este deja de servir:  sudo procurator setup-link"
}
if [[ $LINK_ONLY -eq 1 ]]; then
  [[ -f /etc/procurator/instance.env ]] || fail "PROCURATOR is not installed on this box yet. Run the installer without --setup-link first." \
      "PROCURATOR todavía no está instalado en este servidor. Primero ejecute el instalador sin --setup-link."
  DOMAIN=$(grep '^DOMAIN=' /etc/procurator/instance.env | cut -d= -f2-); DEST=$(grep '^INSTALL_DIR=' /etc/procurator/instance.env | cut -d= -f2-)
  [[ -n "$DOMAIN" ]] || fail "No domain is configured, so there is no setup page. Use the terminal instead: sudo python3 $DEST/bin/connect-accounts.py" \
      "No hay un dominio configurado, así que no hay página de configuración. Use la terminal: sudo python3 $DEST/bin/connect-accounts.py"
  [[ $LANG_SET -eq 1 ]] && keep_language "$ILANG"
  LINK=$(mint_link)
  echo; tell "Your new PROCURATOR setup link (the earlier one no longer works):" \
             "Su nuevo enlace de configuración de PROCURATOR (el anterior ya no sirve):"; echo
  show_link "$LINK"; echo
  exit 0
fi
[[ $BRANDED -eq 1 ]] || brand "Server setup" "Instalación del servidor"
# 0.59.2: one installer at a time. A second one (the lines pasted again in another window) stops here and changes nothing.
LOCK="${PROCURATOR_INSTALL_LOCK:-/run/lock/procurator-install.lock}"
if command -v flock >/dev/null 2>&1 && { exec 9>"$LOCK"; } 2>/dev/null; then
  flock -n 9 || fail "The PROCURATOR installer is already running on this server. Wait for it to finish; nothing was done here." \
      "El instalador de PROCURATOR ya está trabajando en este servidor. Espere a que termine; aquí no se hizo nada."
fi
. /etc/os-release 2>/dev/null || fail "Cannot read /etc/os-release." \
      "No se puede leer /etc/os-release."
[[ "${ID:-}" == "ubuntu" && "${VERSION_ID:-}" =~ ^(22\.04|24\.04)$ ]] || fail "PROCURATOR boxes run Ubuntu 22.04 or 24.04 (this is ${PRETTY_NAME:-unknown})." \
      "Los servidores de PROCURATOR usan Ubuntu 22.04 o 24.04 (este es ${PRETTY_NAME:-desconocido})."
MEM_MB=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo); DISK_GB=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
[[ $MEM_MB -ge 1800 ]] || fail "At least 2 GB of memory is needed (found ${MEM_MB} MB). 4 GB is recommended." \
      "Se necesitan al menos 2 GB de memoria (hay ${MEM_MB} MB). Se recomiendan 4 GB."
[[ $DISK_GB -ge 15 ]] || fail "At least 15 GB of free disk is needed (found ${DISK_GB} GB)." \
      "Se necesitan al menos 15 GB libres en el disco (hay ${DISK_GB} GB)."
[[ $MEM_MB -ge 3500 ]] || say "Memory is ${MEM_MB} MB: the gateway will run with the low-memory limits from bin/initialize.py." \
      "La memoria es de ${MEM_MB} MB: el asistente funcionará con los límites para poca memoria de bin/initialize.py."

# ---------- 1. packages ----------
export DEBIAN_FRONTEND=noninteractive
say "Installing packages (git, python3, curl, Docker)" \
      "Instalando paquetes (git, python3, curl, Docker)"
apt-get update -qq
apt-get install -y -qq ca-certificates curl git python3 python3-cryptography gnupg >/dev/null
if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" > /etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin >/dev/null
fi
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin is missing after install." \
      "Falta el complemento Docker Compose después de instalar."
FRESH=1; [[ -f "$DEST/.env" ]] && FRESH=0

# ---------- 1a. hardening on a fresh server (0.57.4, plan A3) ----------
if [[ $FRESH -eq 1 ]]; then
  say "Turning on automatic security updates" \
      "Activando las actualizaciones de seguridad automáticas"
  apt-get install -y -qq unattended-upgrades >/dev/null 2>&1 || true
  printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades
  if [[ $FIREWALL -eq 1 ]] && command -v ufw >/dev/null 2>&1; then
    if ufw status 2>/dev/null | grep -q '^Status: inactive'; then
      say "Firewall: allowing only SSH (22), HTTP (80) and HTTPS (443)" \
      "Cortafuegos: se permite solo SSH (22), HTTP (80) y HTTPS (443)"
      { ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable; } >/dev/null || say "The firewall could not be turned on; continuing without it." \
      "No se pudo activar el cortafuegos; se continúa sin él."
    else
      say "A firewall is already set on this server; leaving its rules as they are (ports 80 and 443 must be open for HTTPS)." \
      "Este servidor ya tiene un cortafuegos; sus reglas se dejan como están (los puertos 80 y 443 deben estar abiertos para HTTPS)."
    fi
  fi
fi
# Outgoing mail: many cloud providers block port 587 on new servers (DigitalOcean did on Dec 3). Setup uses the answer.
SMTP_OUT=blocked
for h in smtp.gmail.com smtp.mail.me.com; do
  if timeout 5 bash -c "</dev/tcp/$h/587" 2>/dev/null; then SMTP_OUT=open; break; fi
done
[[ $SMTP_OUT == open ]] || say "Outgoing mail port 587 is blocked on this server: sending will go through Google sign-in (Setup says how)." \
      "El puerto 587 de correo saliente está bloqueado en este servidor: el envío usará el inicio de sesión de Google (la configuración explica cómo)."
systemctl enable --now docker >/dev/null
if [[ $MEM_MB -lt 3500 && ! -f /swapfile ]]; then
  say "Adding 2 GB of swap (small box)" \
      "Añadiendo 2 GB de memoria de intercambio (servidor pequeño)"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab
elif [[ $MEM_MB -lt 7500 && ! -f /swapfile && $DISK_GB -ge 20 ]] && ! swapon --show=NAME --noheadings 2>/dev/null | grep -q .; then
  # 0.59.0: a 4 to 6 GB server gets 4 GB of swap as a cushion (a new droplet has none), so a busy gateway is not killed mid-task.
  say "Adding 4 GB of swap" \
      "Añadiendo 4 GB de memoria de intercambio"
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# ---------- 1b. address ----------
PUBLIC_IP=$(curl -fsS --max-time 8 https://api.ipify.org 2>/dev/null || true)
[[ "$PUBLIC_IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || PUBLIC_IP=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -Ev '^(10\.|127\.|172\.(1[6-9]|2[0-9]|3[01])\.|192\.168\.)' | head -1 || true)
if [[ -z "$DOMAIN" && $NO_PROXY -eq 0 && -n "$PUBLIC_IP" ]]; then
  DOMAIN="${PUBLIC_IP//./-}.sslip.io"
  say "No --domain given: using the free name $DOMAIN (it always points at this server). You can switch to your own domain later." \
      "No se indicó --domain: se usa el nombre gratuito $DOMAIN (siempre apunta a este servidor). Más adelante puede cambiar a su propio dominio."
fi
if [[ -n "$DOMAIN" && -n "$PUBLIC_IP" && "$DOMAIN" != *.sslip.io ]]; then
  RESOLVED=$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk 'NR==1{print $1}')
  [[ "$RESOLVED" == "$PUBLIC_IP" ]] || say "Heads-up: $DOMAIN points to '${RESOLVED:-nothing}', not to this server ($PUBLIC_IP). Add an A record for it at your DNS provider; HTTPS starts working once it resolves." \
      "Atención: $DOMAIN apunta a '${RESOLVED:-nada}', no a este servidor ($PUBLIC_IP). Añada un registro A en su proveedor de DNS; HTTPS funcionará cuando el nombre apunte aquí."
fi

# ---------- 2. code ----------
if [[ -n "$RELEASE_URL" ]]; then
  # 0.57.4 (plan A5): a signed release instead of a git checkout. Fresh servers only in this release; upgrading a server by
  # release (with backup and roll-back) is `procurator upgrade` in 0.57.5.
  [[ -n "$RELEASE_PUBKEY" ]] || fail "This installer has no release key yet, so it cannot check a release. Use --repo instead." \
      "Este instalador todavía no tiene la clave de publicación, así que no puede comprobar una versión. Use --repo."
  [[ "$RELEASE_URL" =~ ^https:// ]] || fail "--release is an https:// address." \
      "--release es una dirección https://."
  [[ -e "$DEST" ]] && fail "$DEST already exists. Upgrading by release comes with 'procurator upgrade' (0.57.5); run the installer with --repo to upgrade now." \
      "$DEST ya existe. La actualización por versión llega con 'procurator upgrade' (0.57.5); para actualizar ahora ejecute el instalador con --repo."
  RTMP=$(mktemp -d)
  say "Downloading the release from $RELEASE_URL" \
      "Descargando la versión desde $RELEASE_URL"
  for f in RELEASE.json RELEASE.json.sig MANIFEST.sha256; do curl -fsSL --max-time 60 -o "$RTMP/$f" "$RELEASE_URL/$f" || fail "Could not download $f." \
      "No se pudo descargar $f."; done
  ARCHIVE=$(python3 -c 'import json,sys,re; a=json.load(open(sys.argv[1]))["archive"]; print(a if re.fullmatch(r"procurator-[0-9a-z.-]+\.tgz", a) else "")' "$RTMP/RELEASE.json")
  [[ -n "$ARCHIVE" ]] || fail "RELEASE.json does not name a release archive." \
      "RELEASE.json no indica ningún archivo de la versión."
  curl -fsSL --max-time 600 -o "$RTMP/$ARCHIVE" "$RELEASE_URL/$ARCHIVE" || fail "Could not download $ARCHIVE." \
      "No se pudo descargar $ARCHIVE."
  mkdir -p "$DEST.new"
  # --- verify-release (kept identical to bin/release_files.py verify; tests/test_release_files_0574.py runs this block) ---
  python3 - "$RELEASE_PUBKEY" "$RTMP" "$DEST.new" <<'PYVERIFY' || { rm -rf "$DEST.new" "$RTMP"; fail "The release did not verify (above). Nothing was installed." "La versión no pasó la comprobación (arriba). No se instaló nada."; }
import base64, hashlib, json, os, sys, tarfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
pub, d, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
h = lambda b: hashlib.sha256(b).hexdigest()
body = (d / 'RELEASE.json').read_bytes()
try:
    Ed25519PublicKey.from_public_bytes(base64.b64decode(pub)).verify(base64.b64decode((d / 'RELEASE.json.sig').read_bytes().strip()), body)
except Exception:
    sys.exit('The release signature does not match the release key.')
rel = json.loads(body)
if h((d / rel['archive']).read_bytes()) != rel['archive_sha256']:
    sys.exit('The archive differs from the signed release.')
man = (d / 'MANIFEST.sha256').read_bytes()
if h(man) != rel['manifest_sha256']:
    sys.exit('MANIFEST.sha256 differs from the signed release.')
expect = dict((l.partition('  ')[2], l.partition('  ')[0]) for l in man.decode().splitlines())
seen = set()
with tarfile.open(d / rel['archive'], 'r:gz') as tar:
    for m in tar.getmembers():
        name = m.name[len('procurator/'):] if m.name.startswith('procurator/') else ''
        if not name or not m.isfile() or name.startswith('/') or '..' in Path(name).parts:
            sys.exit('Unexpected entry in the archive: %s' % m.name[:80])
        data = tar.extractfile(m).read()
        if expect.get(name) != h(data):
            sys.exit('%s differs from the manifest.' % name)
        seen.add(name)
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        os.chmod(p, m.mode & 0o755)
if seen != set(expect):
    sys.exit('The archive and the manifest list different files.')
print('VERIFIED: PROCURATOR %s (%s), %d files' % (rel['version'], rel['channel'], len(seen)))
PYVERIFY
  # --- end verify-release ---
  mv "$DEST.new" "$DEST"; rm -rf "$RTMP"
elif [[ $LOCAL -eq 1 ]]; then
  SRC="$(cd "$(dirname "$0")/.." && pwd)"
  if [[ "$SRC" != "$DEST" ]]; then
    say "Copying the checkout to $DEST" \
      "Copiando el código a $DEST"
    mkdir -p "$DEST"; cp -a "$SRC"/. "$DEST"/
  fi
else
  [[ -n "$REPO" ]] || fail "Pass --repo <git url>, --release <url> (a signed release) or --local (from a checkout)." \
      "Indique --repo <url de git>, --release <url> (una versión firmada) o --local (desde una copia del código)."
  if [[ -d "$DEST/.git" ]]; then
    say "Updating the code in $DEST" \
      "Actualizando el código en $DEST"
    git -C "$DEST" fetch -q origin "$BRANCH"
    UNFIT=$(addons_that_do_not_fit "$DEST" "origin/$BRANCH")
    if [[ -n "$UNFIT" ]]; then
      while IFS=$'\t' read -r A_NAME A_RANGE A_NEW; do
        say "$A_NAME on this server works with PROCURATOR $A_RANGE. The release about to be installed is $A_NEW." \
      "$A_NAME, en este servidor, funciona con PROCURATOR $A_RANGE. La versión que se iba a instalar es la $A_NEW."
      done <<<"$UNFIT"
      fail "Nothing was changed. In this order: 1. take the add-on off (in its folder, install-x.sh with --remove); 2. run this installer again; 3. install the add-on's new release." \
      "No se cambió nada. En este orden: 1. quite el complemento (en su carpeta, install-x.sh con --remove); 2. ejecute otra vez este instalador; 3. instale la versión nueva del complemento."
    fi
    # 0.46.1: files this installer regenerates for the add-ons present go back to the release copy first, so the pull is clean
    git -C "$DEST" checkout -q -- integrations/web-plugin/addons.mjs integrations/web-plugin/openclaw.plugin.json integrations/web-plugin/connector-policy.json \
      integrations/mail-plugin/connector-policy.json integrations/voice-plugin/connector-policy.json 2>/dev/null || true
    settle_local_edits "$DEST" "$BRANCH" || { (cd "$DEST" && regenerate_addons) || true; exit 1; }   # 0.59.2: "nothing was changed" holds for the add-on's files too
    git -C "$DEST" checkout -q "$BRANCH" && git -C "$DEST" pull -q --ff-only origin "$BRANCH"
  else
    say "Cloning $REPO ($BRANCH) into $DEST" \
      "Clonando $REPO ($BRANCH) en $DEST"
    git clone -q --branch "$BRANCH" "$REPO" "$DEST"
  fi
fi
cd "$DEST"
chmod 700 "$DEST"
# The gateway container is not root: plugin and broker code must be root-owned and world-readable (OpenClaw also refuses
# plugin folders it considers unsafe). Same normalisation the deploy scripts apply.
chown -R root:root integrations bin
find integrations -type d -exec chmod 755 {} +
find integrations -type f -exec chmod 644 {} +
find bin -type f -name '*.sh' -exec chmod 755 {} +

# ---------- 2b. add-ons (0.46.1) ----------
# PROCURATOR-X is an add-on from its own repository. The edition follows the files on this box, and the add-on list, the
# plugin's declared tools and the connector policy are regenerated for exactly the add-ons present, then checked.
if [[ -f integrations/web/addons/x.json ]]; then FOUND=x; else FOUND=standard; fi
if [[ -n "$EDITION" && "$EDITION" != "$FOUND" ]]; then
  [[ "$EDITION" == x ]] && fail "PROCURATOR-X is an add-on: run this installer first, then install-x.sh from the procurator-x repository." \
      "PROCURATOR-X es un complemento: ejecute primero este instalador y después install-x.sh, del repositorio procurator-x."
  fail "The PROCURATOR-X add-on is on this box; --edition standard would leave it half-loaded (see docs/editions.md)." \
      "El complemento PROCURATOR-X está en este servidor; --edition standard lo dejaría a medias (vea docs/editions.md)."
fi
EDITION=$FOUND
regenerate_addons
python3 integrations/web/addons.py check >/dev/null || { python3 integrations/web/addons.py check || true; fail "An add-on on this box does not match this PROCURATOR release (above). Install the matching release of both." \
      "Un complemento de este servidor no corresponde a esta versión de PROCURATOR (arriba). Instale versiones que correspondan entre sí."; }
[[ "$EDITION" == x ]] && say "PROCURATOR-X add-on found: edition x" \
      "Complemento PROCURATOR-X encontrado: edición x"

# ---------- 3. private state ----------
if [[ ! -f .env ]]; then
  say "Creating private state (.env, state/, auth-profiles/)" \
      "Creando los datos privados (.env, state/, auth-profiles/)"
  PROCURATOR_LANG="$ILANG" python3 bin/initialize.py
else
  say "Keeping the existing .env" \
      "Se conserva el .env existente"
fi
grep -q '^OPENCLAW_TZ=' .env || echo "OPENCLAW_TZ=$TZ_NAME" >> .env
# Edition for the gateway container (the brokers read /etc/procurator/instance.env): PROCURATOR = standard, PROCURATOR-X = x.
if grep -q '^PROCURATOR_EDITION=' .env; then sed -i "s/^PROCURATOR_EDITION=.*/PROCURATOR_EDITION=$EDITION/" .env; else echo "PROCURATOR_EDITION=$EDITION" >> .env; fi
if [[ -n "$DOMAIN" ]]; then
  if grep -q '^PROCURATOR_PUBLIC_BASE=' .env; then sed -i "s#^PROCURATOR_PUBLIC_BASE=.*#PROCURATOR_PUBLIC_BASE=https://$DOMAIN#" .env; else echo "PROCURATOR_PUBLIC_BASE=https://$DOMAIN" >> .env; fi
fi

# ---------- 4. instance file ----------
mkdir -p /etc/procurator; chmod 700 /etc/procurator
# 0.47.6: the owner's settings a re-install must not lose (owner id, the two mail addresses, the phone line; written by the
# Setup pages, the deploy scripts or by hand) are carried over from the old file.
KEEP=$(grep -E '^(PROCURATOR_(OWNER_ID|MAIL_GMAIL|MAIL_ICLOUD|VOICE_LINE|RELAXED_DEFAULT|TEST_SERVICES|LANGUAGE)|HOUSEHOLD)=' /etc/procurator/instance.env 2>/dev/null || true)
# 0.58.8: a language chosen now replaces the kept one. The setup page and the brokers start in it (web/i18n.py).
if [[ $LANG_SET -eq 1 ]]; then KEEP=$(grep -v '^PROCURATOR_LANGUAGE=' <<<"$KEEP" || true); fi
{
  echo "# Written by bin/install.sh on $(date -u +%FT%TZ). No secrets here."
  echo "DOMAIN=${DOMAIN}"
  [[ -n "$DOMAIN" ]] && echo "PROCURATOR_PUBLIC_BASE=https://${DOMAIN}"
  [[ -n "$KEEP" ]] && printf '%s\n' "$KEEP"
  [[ $HOUSEHOLD -eq 1 ]] && ! grep -q '^HOUSEHOLD=' <<<"$KEEP" && echo "HOUSEHOLD=1"
  echo "SMTP_OUT=${SMTP_OUT}"
  # 0.55.1: a new box starts site-bound (R10-A) and without the synthetic test services (B3); a re-install keeps the choice.
  grep -q '^PROCURATOR_RELAXED_DEFAULT=' <<<"$KEEP" || echo "PROCURATOR_RELAXED_DEFAULT=off"
  grep -q '^PROCURATOR_TEST_SERVICES=' <<<"$KEEP" || echo "PROCURATOR_TEST_SERVICES=off"
  [[ $LANG_SET -eq 1 ]] && echo "PROCURATOR_LANGUAGE=${ILANG}"
  echo "EDITION=${EDITION}"
  echo "TIMEZONE=${TZ_NAME}"
  echo "INSTALL_DIR=${DEST}"
  echo "RELEASE=$(python3 -c 'import json,sys;print(json.load(open("integrations/web-plugin/package.json"))["version"])' 2>/dev/null || echo unknown)"
} > /etc/procurator/instance.env
chmod 600 /etc/procurator/instance.env
# 0.57.0: one command for the server's own chores, wherever the code lives:  sudo procurator passkey-link | setup-link | machine …
cat > /usr/local/bin/procurator <<'WRAP'
#!/usr/bin/env bash
# Written by bin/install.sh. PROCURATOR's server commands (run: procurator help).
DIR=$(grep '^INSTALL_DIR=' /etc/procurator/instance.env 2>/dev/null | cut -d= -f2-)
[ -n "$DIR" ] && [ -f "$DIR/bin/assistant" ] || { echo "PROCURATOR is not installed on this server (no INSTALL_DIR in /etc/procurator/instance.env)."; exit 1; }
exec bash "$DIR/bin/assistant" "$@"
WRAP
chmod 755 /usr/local/bin/procurator
if [[ -n "$ADMIN_KEY" ]]; then
  python3 "$DEST/bin/admin_key.py" add "$ADMIN_KEY" || fail "The --admin-key line was not accepted (above)." \
      "La línea de --admin-key no se aceptó (arriba)."
fi

# 0.59.23: the computers and builders do not talk to integrations/builder/build-relay.py but to a copy of it, bin/build-relay.py, which
# the join and `procurator machine add` make. An update left that copy as it was, so a server kept the relay of the day its first
# computer joined: what a newer browser program sends (a downloaded file, Chrome's own permission box) was refused or dropped there.
refresh_relay() {
  local src=integrations/builder/build-relay.py dst=bin/build-relay.py
  [[ -f "$dst" && -f "$src" ]] || return 0            # no computer has joined yet: the join makes the copy
  cmp -s "$src" "$dst" && return 0
  install -m 755 "$src" "$dst.new" && mv -f "$dst.new" "$dst" || return 1      # never half a file: a computer may call it this second
  say "Updated the relay your computers connect to" \
      "Se actualizó el relé al que se conectan sus computadoras"
}
refresh_relay || say "WARNING: the relay your computers connect to was not updated (bin/build-relay.py)." \
      "AVISO: no se actualizó el relé al que se conectan sus computadoras (bin/build-relay.py)."

# ---------- 5. broker services ----------
say "Installing broker services" \
      "Instalando los servicios de PROCURATOR"
for unit in integrations/*/procurator-*.service integrations/*/procurator-*.timer integrations/*/procurator-*.path; do
  [[ -f "$unit" ]] || continue
  # Units that run as their own system user (e.g. the voice bridge) get that user created first.
  user=$(awk -F= '/^User=/{print $2; exit}' "$unit")
  if [[ -n "$user" ]] && ! id "$user" >/dev/null 2>&1; then useradd --system --no-create-home --shell /usr/sbin/nologin "$user"; fi
  cp "$unit" /etc/systemd/system/
done
systemctl daemon-reload
for unit in /etc/systemd/system/procurator-*.service; do
  name=$(basename "$unit")
  # The setup applier is a one-shot started only by its .path unit when the setup page asks; never run it here.
  [[ "$name" == *-setup.service ]] && continue
  systemctl enable "$name" >/dev/null 2>&1 || true
  systemctl restart "$name" || say "$name did not start yet (it may wait for its configuration); check: journalctl -u $name -n 20" \
      "$name todavía no arrancó (puede estar esperando su configuración); compruebe: journalctl -u $name -n 20"
done
for timer in /etc/systemd/system/procurator-*.timer /etc/systemd/system/procurator-*.path; do
  [[ -f "$timer" ]] && systemctl enable --now "$(basename "$timer")" >/dev/null 2>&1 || true
done

# ---------- 6. gateway ----------
say "Pulling the pinned OpenClaw image and starting the gateway" \
      "Descargando la imagen de OpenClaw e iniciando el asistente"
IMAGE=$(grep '^OPENCLAW_IMAGE=' .env | cut -d= -f2-)
docker pull -q "$IMAGE" >/dev/null
say "Configuring the gateway for PROCURATOR (plugins, tools, defaults)" \
      "Configurando el asistente para PROCURATOR (complementos, herramientas, valores iniciales)"
python3 bin/configure-gateway.py --timezone "$TZ_NAME" </dev/null
COMPOSE_FILES=(-f compose.yaml)
for f in compose.private.yaml compose.web.yaml compose.mail.yaml compose.voice.yaml compose.google.yaml compose.voice-endcall.yaml; do
  [[ -f "$f" ]] && COMPOSE_FILES+=(-f "$f")
done
docker compose "${COMPOSE_FILES[@]}" up -d --no-build --remove-orphans
# 0.8.11: the voice must finish its last sentence before the call ends (OpenClaw voice-call end-call fix).
if [[ -f compose.voice.yaml ]]; then
  bash bin/patch-openclaw-endcall.sh || say "Voice end-call fix not applied (see above); calls may cut off the last sentence. Run: sudo bash bin/patch-openclaw-endcall.sh" \
      "No se aplicó el arreglo del final de llamada (vea arriba); las llamadas pueden cortar la última frase. Ejecute: sudo bash bin/patch-openclaw-endcall.sh"
fi

# ---------- 6b. HTTPS proxy ----------
if [[ -n "$DOMAIN" && $NO_PROXY -eq 0 ]]; then
  if ss -ltnp 2>/dev/null | grep -E ':(80|443) ' | grep -vq caddy; then
    say "Ports 80/443 are already served by another program (an existing nginx?); leaving it alone. Route https://$DOMAIN/assistant/dashboard/ to 127.0.0.1:3343 yourself." \
      "Otro programa ya usa los puertos 80/443 (¿un nginx existente?); no se toca. Dirija usted https://$DOMAIN/assistant/dashboard/ a 127.0.0.1:3343."
  else
    if ! command -v caddy >/dev/null 2>&1; then
      say "Installing Caddy (automatic HTTPS)" \
      "Instalando Caddy (HTTPS automático)"
      if ! apt-get install -y -qq caddy >/dev/null 2>&1; then
        apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https >/dev/null
        curl -fsSL 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
        curl -fsSL 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
        apt-get update -qq && apt-get install -y -qq caddy >/dev/null
      fi
    fi
    # Only the private pages the brokers serve are reachable; everything else is 404. Every route below exists in this repo.
    cat > /etc/caddy/Caddyfile <<CADDY
# Written by bin/install.sh — PROCURATOR. Re-running the installer rewrites this file.
${DOMAIN} {
	header {
		X-Content-Type-Options nosniff
		Referrer-Policy no-referrer
		-Server
	}
	@dashboard path_regexp ^/assistant/dashboard(/.*)?\$
	handle @dashboard {
		reverse_proxy 127.0.0.1:3343
	}
	@signin path_regexp ^/assistant/signin/[A-Za-z0-9_-]{40,64}(/keys|/done|/login|/code|/shot|/tap|/scroll)?\$
	handle @signin {
		reverse_proxy 127.0.0.1:3340
	}
	@missions path_regexp ^/assistant/missions/[A-Za-z0-9_-]{40,64}(/save)?\$
	handle @missions {
		reverse_proxy 127.0.0.1:3341
	}
	@activity path_regexp ^/assistant/activity/[A-Za-z0-9_-]{40,64}\$
	handle @activity {
		reverse_proxy 127.0.0.1:3342
	}
	handle /assistant/voice/webhook {
		reverse_proxy 127.0.0.1:3335
	}
	@realtime path_regexp ^/assistant/voice/realtime/[A-Za-z0-9_-]{16,128}\$
	handle @realtime {
		reverse_proxy 127.0.0.1:3334
	}
	handle {
		respond "Not found" 404
	}
}
CADDY
    caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 || fail "The generated Caddyfile did not validate (domain: $DOMAIN)." \
      "El Caddyfile generado no es válido (dominio: $DOMAIN)."
    systemctl enable caddy >/dev/null 2>&1 || true
    systemctl reload caddy 2>/dev/null || systemctl restart caddy
    say "HTTPS proxy ready for https://$DOMAIN (the certificate is issued on the first visit; allow a minute)" \
      "HTTPS listo para https://$DOMAIN (el certificado se emite en la primera visita; espere un minuto)"
  fi
fi

# ---------- 7. health ----------
say "Waiting for the gateway health check" \
      "Esperando a que el asistente esté listo"
for i in $(seq 1 40); do
  if docker compose "${COMPOSE_FILES[@]}" ps --format json 2>/dev/null | grep -q '"Health":"healthy"'; then HEALTHY=1; break; fi
  sleep 3
done
[[ "${HEALTHY:-0}" -eq 1 ]] || say "The gateway is still starting; check in a minute with: docker compose ps" \
      "El asistente todavía está arrancando; compruebe en un minuto con: docker compose ps"
# The PROCURATOR plugins must have loaded; a permission or path problem shows up only in the gateway log.
if docker compose "${COMPOSE_FILES[@]}" logs --tail 300 openclaw-gateway 2>&1 | grep -Eq 'unsafe plugin manifest path|plugin not found: (owner|procurator)-'; then
  say "WARNING: the gateway did not load the PROCURATOR plugins. See: docker compose logs --tail 80 openclaw-gateway" \
      "AVISO: el asistente no cargó los complementos de PROCURATOR. Vea: docker compose logs --tail 80 openclaw-gateway"
fi

# ---------- 8. the one thing left: setup ----------
OWNER_SET=0
python3 - "$DEST" 2>/dev/null <<'PYOWNER' && OWNER_SET=1 || true
import sys, json, pathlib
try:
    d = json.loads((pathlib.Path(sys.argv[1]) / 'config' / 'owner.json').read_text())
except (OSError, ValueError):
    sys.exit(1)                     # no owner yet: a fresh install
sys.exit(0 if any(c.get('type') == 'telegram' and str(c.get('id', '')).isdigit() for c in d.get('channels') or []) else 1)
PYOWNER

echo
if [[ $OWNER_SET -eq 1 && $RECONFIGURE -eq 0 ]]; then
  [[ $LANG_SET -eq 1 ]] && keep_language "$ILANG"     # 0.58.8: --lang on a box in use changes its language (as /language does)
  if [[ "$ILANG" == es ]]; then
    cat <<EOF
PROCURATOR está actualizado en $DEST y ya está vinculado a su propietario.
  Panel: envíe /panel a su bot.   Enlace de configuración nuevo (por ejemplo, otro teléfono):  sudo bash $DEST/bin/install.sh --setup-link --reconfigure
  Idioma: envíe /language en para inglés, o /language es para español.
EOF
  else
    cat <<EOF
PROCURATOR is up to date in $DEST and already paired to its owner.
  Dashboard: send /panel to your bot.   New setup link (e.g. a new phone):  sudo bash $DEST/bin/install.sh --setup-link --reconfigure
  Language / Idioma: send /language es to your bot for Spanish (envíe /language es a su bot para español).
EOF
  fi
  exit 0
fi

if [[ -n "$CLAIM_HASH" && -n "$DOMAIN" && $NO_PROXY -eq 0 ]]; then
  python3 "$DEST/integrations/web/setup_wizard.py" claim-register --hash "$CLAIM_HASH" --state-dir "$WEB_STATE" >/dev/null
  brand "Installed" "Instalado"
  tell "  PROCURATOR is installed. Go back to the start page and press 'Open my setup'." \
       "  PROCURATOR está instalado. Vuelva a la página de inicio y pulse 'Open my setup' (abrir mi configuración)."
  tell "  (Server address: $DOMAIN. The start link works once, within 48 hours." \
       "  (Dirección del servidor: $DOMAIN. El enlace de inicio sirve una sola vez, durante 48 horas."
  tell "   Lost it? On this server: sudo procurator setup-link)" "   ¿Lo perdió? En este servidor: sudo procurator setup-link)"
  echo
  exit 0
fi
if [[ -n "$DOMAIN" && $NO_PROXY -eq 0 ]]; then
  LINK=$(mint_link)
  brand "Installed" "Instalado"
  if [[ "$ILANG" == es ]]; then cat <<EOF
  Falta un paso — abra el enlace de abajo en su navegador.
  Le guía con su clave de IA, su bot de Telegram, un toque en su teléfono
  y su llave de acceso (paso 4: créela en el teléfono con el que va a iniciar sesión).

EOF
  else cat <<EOF
  One step left — open the link below in your browser.
  It walks you through your AI key, your Telegram bot, one tap on your phone,
  and your passkey (step 4: create it on the phone you will sign in with).

EOF
  fi
  show_link "$LINK"      # 0.57.4: also as a QR code, to open it on the phone that will hold the passkey
else
  tell "PROCURATOR is installed. Finish setup in this terminal:  sudo python3 $DEST/bin/connect-accounts.py" \
       "PROCURATOR está instalado. Termine la configuración en esta terminal:  sudo python3 $DEST/bin/connect-accounts.py"
fi

# Prefer the terminal? Offer it when someone is at the keyboard (works with curl | bash: we read from the terminal, not the pipe).
if [[ -r /dev/tty && -t 1 ]]; then
  # 0.59.2: install lines pasted twice wait in the terminal. They would answer this question and then install all over again.
  EXTRA=0
  while [[ $EXTRA -lt 200 ]] && IFS= read -r -t 0.2 _ </dev/tty; do EXTRA=$((EXTRA + 1)); done
  [[ $EXTRA -eq 0 ]] || say "Lines pasted while this was working were ignored ($EXTRA)." \
      "Se ignoraron las líneas pegadas mientras esto trabajaba ($EXTRA)."
  printf '\n%s ' "$(pick 'Press Enter to finish here and use the link, or type T then Enter to set up in this terminal instead:' \
                          'Pulse Enter para terminar aquí y usar el enlace, o escriba T y pulse Enter para configurar en esta terminal:')"
  CHOICE=""
  read -r -t 600 CHOICE </dev/tty || true
  if [[ "${CHOICE,,}" == "t" ]]; then
    python3 "$DEST/bin/connect-accounts.py" --lang "$ILANG" </dev/tty || say "Setup did not finish. Run it again any time: sudo python3 $DEST/bin/connect-accounts.py" \
      "La configuración no terminó. Puede ejecutarla de nuevo cuando quiera: sudo python3 $DEST/bin/connect-accounts.py"
  fi
fi
echo
tell "Optional later, on the dashboard: Google (Settings > Connections), phone calls (Setup > Phone), cloud browser (Settings > API keys)." \
     "Opcional, más adelante, en el panel: Google (Ajustes > Conexiones), llamadas (Configuración > Teléfono), navegador en la nube (Ajustes > Claves de API)."
tell "Upgrade any time by running this installer again; nothing in .env, config/ or state/ is replaced." \
     "Actualice cuando quiera ejecutando de nuevo este instalador; no se reemplaza nada de .env, config/ ni state/."
tell "Server commands: sudo procurator help   (what is set up and what is next: sudo procurator setup)" \
     "Comandos del servidor: sudo procurator help   (qué está configurado y qué falta: sudo procurator setup)"
}

main "$@" </dev/null; exit $?
