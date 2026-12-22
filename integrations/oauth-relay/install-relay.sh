#!/usr/bin/env bash
# PROCURATOR OAuth relay: installs relay.py on a small Ubuntu 24.04 droplet (0.57.4, plan C0).
#
#   On the relay droplet, as root, from a checkout of this folder:
#     sudo bash install-relay.sh auth.${DOMAIN}
#
# Before running: point the name at this droplet (Namecheap › ${DOMAIN} › Advanced DNS › A record "auth" -> the
# droplet's IPv4). The certificate is issued by Caddy on first start once the name resolves here.
#
# What it does: firewall (22, 80, 443), automatic security updates, a system user, relay.py in /opt/procurator-oauth-relay,
# a systemd unit with a private state folder, and Caddy in front with only /oauth/callback, /register and /health reachable.
# Re-running it upgrades relay.py and keeps the registered servers.
set -euo pipefail
main() {
  DOMAIN="${1:-}"
  [[ $EUID -eq 0 ]] || { echo "Run as root (sudo)."; exit 1; }
  [[ "$DOMAIN" =~ ^[a-z0-9.-]+\.[a-z]{2,}$ ]] || { echo "Usage: sudo bash install-relay.sh auth.example.org"; exit 2; }
  HERE="$(cd "$(dirname "$0")" && pwd)"
  [[ -f "$HERE/relay.py" ]] || { echo "relay.py must be next to this script."; exit 1; }
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq python3 curl ufw unattended-upgrades debian-keyring debian-archive-keyring apt-transport-https gnupg >/dev/null
  printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades
  ufw allow 22/tcp >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; ufw --force enable >/dev/null
  if ! command -v caddy >/dev/null 2>&1; then
    curl -fsSL 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -fsSL 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq && apt-get install -y -qq caddy >/dev/null
  fi
  install -d -m 755 /opt/procurator-oauth-relay
  install -m 644 "$HERE/relay.py" /opt/procurator-oauth-relay/relay.py
  [[ -f "$HERE/mark.svg" ]] && install -m 644 "$HERE/mark.svg" /opt/procurator-oauth-relay/mark.svg   # 0.58.9: the logo on its page
  python3 -c "import ast,sys;ast.parse(open('/opt/procurator-oauth-relay/relay.py').read())"
  cat > /etc/systemd/system/procurator-oauth-relay.service <<'UNIT'
[Unit]
Description=PROCURATOR OAuth relay (fixed sign-in return address)
After=network-online.target
[Service]
ExecStart=/usr/bin/python3 /opt/procurator-oauth-relay/relay.py
Environment=RELAY_DB=/var/lib/procurator-oauth-relay/relay.sqlite3 RELAY_PORT=3360
DynamicUser=yes
StateDirectory=procurator-oauth-relay
StateDirectoryMode=0700
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
NoNewPrivileges=yes
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
UNIT
  cat > /etc/caddy/Caddyfile <<CADDY
# Written by install-relay.sh (PROCURATOR OAuth relay). Re-running the installer rewrites this file. No access log is kept.
${DOMAIN} {
	header {
		-Server
		Referrer-Policy no-referrer
		Strict-Transport-Security "max-age=31536000"
	}
	@relay path /oauth/callback /register /health
	handle @relay {
		reverse_proxy 127.0.0.1:3360
	}
	handle {
		respond "Not found" 404
	}
}
CADDY
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
  systemctl daemon-reload
  systemctl enable --now procurator-oauth-relay >/dev/null
  systemctl restart procurator-oauth-relay
  systemctl enable caddy >/dev/null 2>&1 || true
  systemctl reload caddy 2>/dev/null || systemctl restart caddy
  sleep 2
  curl -fsS http://127.0.0.1:3360/health >/dev/null && echo "Relay running. Check from anywhere: curl https://$DOMAIN/health" || { echo "The relay did not answer; see journalctl -u procurator-oauth-relay"; exit 1; }
  echo "Google Cloud: add https://$DOMAIN/oauth/callback as an Authorized redirect URI of the PROCURATOR OAuth client."
}
main "$@" </dev/null
