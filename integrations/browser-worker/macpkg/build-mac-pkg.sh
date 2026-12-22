#!/bin/bash
# Build "PROCURATOR for Mac" (0.57.4, plan B2/B5): one installer package that brings its own Node.js, Python, the Python
# 'cryptography' package and the browser-driver libraries, so a new user needs no Homebrew and never sees Apple's
# Command Line Tools prompt. Run on a Mac, as yourself (no sudo), from anywhere:
#
#   bash build-mac-pkg.sh               build, sign with your Developer ID, notarize with Apple, staple
#   bash build-mac-pkg.sh --no-notarize build and sign only (quicker; Gatekeeper will warn on other Macs)
#   bash build-mac-pkg.sh --unsigned    build only, no certificates needed (to test the build itself)
#   RESIGN_NODE=1 bash build-mac-pkg.sh only if Apple's notary service refuses node with the Node.js Foundation's signature
#
# What it checks, so nothing unverified goes into the package:
#   Node.js   downloaded from nodejs.org; its SHA-256 must match nodejs.org's SHASUMS256.txt, its Apple signature must be valid
#             and from the Node.js / OpenJS Foundation. The first build writes the version, the hashes and the signer's team
#             into mac-pkg.lock; every later build must match the lock exactly.
#   Python    python-build-standalone (Astral) "install_only_stripped" builds; SHA-256 checked against the release's SHA256SUMS,
#             then locked the same way. Every program and library inside is re-signed with your Developer ID Application
#             certificate (hardened runtime, secure timestamp), as Apple's notary service requires.
#   Packages  cryptography (+ cffi, pycparser) as binary wheels from PyPI; playwright-core and pdfjs-dist from npm, without
#             install scripts. Versions are locked after the first build.
# Output: out/PROCURATOR-for-Mac-<worker version>.pkg and its .sha256. Nothing outside this folder is changed, except Apple's
# notary service receiving the package.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WORKER_DIR="$(cd "$HERE/.." && pwd)"
DIST="$WORKER_DIR/dist/install-procurator-browser-mac.sh"
LOCK="$HERE/mac-pkg.lock"
WORK="$HERE/work"; OUT="$HERE/out"
NOTARY_PROFILE="${NOTARY_PROFILE:-procurator-notary}"
NODE_LINE="${NODE_LINE:-22}"          # Node.js LTS line (22 runs on macOS 11 and later)
PY_LINE="${PY_LINE:-3.13}"            # Python line
ID="org.primaris.procurator.browser"
MODE=full
case "${1:-}" in --no-notarize) MODE=sign;; --unsigned) MODE=unsigned;; "") ;; *) echo "Unknown option: $1"; exit 2;; esac

say() { printf '\n== %s\n' "$*"; }
die() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }
lock_get() { [ -f "$LOCK" ] && /usr/bin/awk -F= -v k="$1" '$1==k{print substr($0,length(k)+2)}' "$LOCK" || true; }
lock_set() { touch "$LOCK"; /usr/bin/grep -v "^$1=" "$LOCK" > "$LOCK.tmp" || true; echo "$1=$2" >> "$LOCK.tmp"; mv "$LOCK.tmp" "$LOCK"; }
sha() { /usr/bin/shasum -a 256 "$1" | /usr/bin/awk '{print $1}'; }
fetch() { /usr/bin/curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$2" "$1" || die "could not download $1"; }

[ "$(uname -s)" = Darwin ] || die "run this on a Mac"
[ "$(id -u)" != 0 ] || die "run as yourself, not with sudo"
[ -f "$DIST" ] || die "missing $DIST (python3 integrations/browser-worker/bundle.py makes it)"
VERSION=$(/usr/bin/sed -n "s/^VERSION = '\([^']*\)'.*/\1/p" "$WORKER_DIR/browser_worker.py" | head -1)
[ -n "$VERSION" ] || die "cannot read the worker version"
/usr/bin/grep -q "browser worker $VERSION" "$DIST" || die "dist/install-procurator-browser-mac.sh is older than browser_worker.py $VERSION: run bundle.py"
HOSTARCH=$(uname -m)

say "1/8 Signing identities ($MODE)"
APP_ID=""; INST_ID=""
if [ "$MODE" != unsigned ]; then
  APP_ID=$(security find-identity -v -p codesigning | /usr/bin/sed -n 's/.*"\(Developer ID Application: [^"]*\)".*/\1/p' | head -1 || true)
  INST_ID=$(security find-identity -v -p basic | /usr/bin/sed -n 's/.*"\(Developer ID Installer: [^"]*\)".*/\1/p' | head -1 || true)
  [ -n "$APP_ID" ] || die "no 'Developer ID Application' certificate in your keychain (developer.apple.com > Certificates)"
  [ -n "$INST_ID" ] || die "no 'Developer ID Installer' certificate in your keychain (developer.apple.com > Certificates)"
  echo "  programs:  $APP_ID"; echo "  package:   $INST_ID"
  if [ "$MODE" = full ]; then
    xcrun notarytool history --keychain-profile "$NOTARY_PROFILE" >/dev/null 2>&1 \
      || die "notary login '$NOTARY_PROFILE' not found: xcrun notarytool store-credentials $NOTARY_PROFILE --apple-id YOU --team-id TEAMID"
    echo "  notary:    keychain profile $NOTARY_PROFILE works"
  fi
else
  echo "  unsigned build: a Mac that downloads it blocks it once; the user opens System Settings > Privacy & Security and clicks Open Anyway"
fi

rm -rf "$WORK"; mkdir -p "$WORK/dl" "$OUT"
ROOT="$WORK/root/Library/Application Support/PROCURATOR"
mkdir -p "$ROOT/runtime/arm64" "$ROOT/runtime/x86_64" "$ROOT/worker"

say "2/8 Node.js $NODE_LINE (both processors)"
NODE_VER=$(lock_get node_version)
if [ -z "$NODE_VER" ]; then
  fetch "https://nodejs.org/dist/latest-v$NODE_LINE.x/SHASUMS256.txt" "$WORK/dl/node-latest.txt"
  NODE_VER=$(/usr/bin/sed -n 's/.*node-\(v[0-9.]*\)-darwin-arm64\.tar\.gz$/\1/p' "$WORK/dl/node-latest.txt" | head -1 || true)
  [ -n "$NODE_VER" ] || die "could not read the latest Node.js $NODE_LINE version"
fi
fetch "https://nodejs.org/dist/$NODE_VER/SHASUMS256.txt" "$WORK/dl/node-sums.txt"
NODE_TEAM_LOCK=$(lock_get node_team)
for A in arm64 x64; do
  F="node-$NODE_VER-darwin-$A.tar.gz"; DA=$([ $A = x64 ] && echo x86_64 || echo arm64)
  WANT=$(/usr/bin/awk -v f="$F" '$2==f{print $1}' "$WORK/dl/node-sums.txt")
  [ -n "$WANT" ] || die "$F is not in nodejs.org's SHASUMS256.txt"
  L=$(lock_get "node_sha_$A"); [ -z "$L" ] || [ "$L" = "$WANT" ] || die "$F: nodejs.org's checksum changed since the lock ($L). Stop and look."
  fetch "https://nodejs.org/dist/$NODE_VER/$F" "$WORK/dl/$F"
  [ "$(sha "$WORK/dl/$F")" = "$WANT" ] || die "$F does not match its checksum"
  mkdir -p "$ROOT/runtime/$DA/node"; /usr/bin/tar -xzf "$WORK/dl/$F" -C "$ROOT/runtime/$DA/node" --strip-components 1
  NB="$ROOT/runtime/$DA/node/bin/node"
  codesign --verify --strict "$NB" 2>/dev/null || die "$F: node's Apple signature is not valid"
  INFO=$(codesign -dvv "$NB" 2>&1)
  echo "$INFO" | /usr/bin/grep -Eq 'Authority=Developer ID Application: (Node\.js|OpenJS) Foundation' || die "$F: node is not signed by the Node.js/OpenJS Foundation"
  echo "$INFO" | /usr/bin/grep -q 'flags=.*runtime' || die "$F: node is not built with the hardened runtime"
  TEAM=$(echo "$INFO" | /usr/bin/sed -n 's/^TeamIdentifier=//p')
  [ -z "$NODE_TEAM_LOCK" ] || [ "$TEAM" = "$NODE_TEAM_LOCK" ] || die "$F: signed by team $TEAM, the lock says $NODE_TEAM_LOCK"
  lock_set "node_sha_$A" "$WANT"; lock_set node_team "$TEAM"; NODE_TEAM_LOCK="$TEAM"
  echo "  $F  sha256 ok  signed by $(echo "$INFO" | /usr/bin/sed -n 's/^Authority=\(Developer ID Application: .*\)/\1/p' | head -1)"
done
lock_set node_version "$NODE_VER"
HOSTNODE="$ROOT/runtime/$( [ "$HOSTARCH" = arm64 ] && echo arm64 || echo x86_64 )/node/bin"

say "3/8 Driver libraries (playwright-core, pdfjs-dist) from npm, no install scripts"
PW=$(lock_get npm_playwright_core); PJ=$(lock_get npm_pdfjs_dist)
mkdir -p "$WORK/npm"; ( cd "$WORK/npm" && echo '{"name":"procurator-mac","private":true}' > package.json \
  && PATH="$HOSTNODE:$PATH" "$HOSTNODE/npm" install --no-audit --no-fund --ignore-scripts --omit=optional --silent \
     "playwright-core@${PW:-1}" "pdfjs-dist@${PJ:-4}" ) || die "npm install failed"
PW=$("$HOSTNODE/node" -p "require('$WORK/npm/node_modules/playwright-core/package.json').version")
PJ=$("$HOSTNODE/node" -p "require('$WORK/npm/node_modules/pdfjs-dist/package.json').version")
lock_set npm_playwright_core "$PW"; lock_set npm_pdfjs_dist "$PJ"
cp -R "$WORK/npm/node_modules" "$ROOT/node_modules"
echo "  playwright-core $PW · pdfjs-dist $PJ"
# npm itself and headers are not needed on users' Macs
for DA in arm64 x86_64; do N="$ROOT/runtime/$DA/node"; rm -rf "$N/include" "$N/share" "$N/lib/node_modules" "$N/bin/npm" "$N/bin/npx" "$N/bin/corepack" "$N/CHANGELOG.md" "$N/README.md"; done

say "4/8 Python $PY_LINE (python-build-standalone, both processors)"
PBS_TAG=$(lock_get pbs_tag)
if [ -z "$PBS_TAG" ]; then
  fetch "https://raw.githubusercontent.com/astral-sh/python-build-standalone/latest-release/latest-release.json" "$WORK/dl/pbs.json"
  PBS_TAG=$(/usr/bin/tr -d '\n' < "$WORK/dl/pbs.json" | /usr/bin/sed -n 's/.*"tag"[[:space:]]*:[[:space:]]*"\([0-9]*\)".*/\1/p')
  [ -n "$PBS_TAG" ] || die "could not read python-build-standalone's latest release"
fi
PBS="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG"
fetch "$PBS/SHA256SUMS" "$WORK/dl/pbs-sums.txt"
for T in aarch64 x86_64; do
  DA=$([ $T = aarch64 ] && echo arm64 || echo x86_64)
  F=$(lock_get "py_file_$T")
  [ -n "$F" ] || F=$(/usr/bin/awk '{print $2}' "$WORK/dl/pbs-sums.txt" | /usr/bin/grep -E "^cpython-${PY_LINE//./\\.}\.[0-9]+\+$PBS_TAG-$T-apple-darwin-install_only_stripped\.tar\.gz$" | /usr/bin/sort -V | tail -1 || true)
  [ -n "$F" ] || die "no Python $PY_LINE for $T in release $PBS_TAG"
  WANT=$(/usr/bin/awk -v f="$F" '$2==f{print $1}' "$WORK/dl/pbs-sums.txt")
  L=$(lock_get "py_sha_$T"); [ -z "$L" ] || [ "$L" = "$WANT" ] || die "$F: the release's checksum changed since the lock. Stop and look."
  fetch "$PBS/${F//+/%2B}" "$WORK/dl/$F"
  [ "$(sha "$WORK/dl/$F")" = "$WANT" ] || die "$F does not match its checksum"
  /usr/bin/tar -xzf "$WORK/dl/$F" -C "$ROOT/runtime/$DA"
  rm -rf "$ROOT/runtime/$DA/python/lib/python$PY_LINE/test" "$ROOT/runtime/$DA/python/lib/python$PY_LINE/idlelib" "$ROOT/runtime/$DA/python/lib/python$PY_LINE/turtledemo" "$ROOT/runtime/$DA/python/lib/python$PY_LINE/tkinter" "$ROOT/runtime/$DA/python/share"
  lock_set "py_file_$T" "$F"; lock_set "py_sha_$T" "$WANT"
  echo "  $F  sha256 ok"
done
lock_set pbs_tag "$PBS_TAG"
HOSTDA=$( [ "$HOSTARCH" = arm64 ] && echo arm64 || echo x86_64 )
HOSTPY="$ROOT/runtime/$HOSTDA/python/bin/python3"
"$HOSTPY" -m pip --version >/dev/null 2>&1 || "$HOSTPY" -m ensurepip --default-pip >/dev/null || die "the downloaded Python has no pip"
"$HOSTPY" -c 'import ssl, sqlite3, json; print("  host Python", __import__("platform").python_version(), "· OpenSSL", ssl.OPENSSL_VERSION.split()[1])'

say "5/8 cryptography (binary wheels for each processor)"
CRY=$(lock_get pip_cryptography); CFFI=$(lock_get pip_cffi)
PYV=$("$HOSTPY" -c 'import sys;print("%d%d"%sys.version_info[:2])')
for DA in arm64 x86_64; do
  SITE="$ROOT/runtime/$DA/python/lib/python$PY_LINE/site-packages"
  PLAT=$([ $DA = arm64 ] && echo macosx_11_0_arm64 || echo macosx_10_13_x86_64)
  "$HOSTPY" -m pip install --quiet --disable-pip-version-check --no-cache-dir --only-binary=:all: --target "$SITE" \
     --platform "$PLAT" --python-version "$PYV" --implementation cp "cryptography${CRY:+==$CRY}" ${CFFI:+"cffi==$CFFI"} \
     || die "pip could not get cryptography wheels for $DA"
done
CRY=$(ls "$ROOT/runtime/arm64/python/lib/python$PY_LINE/site-packages" | /usr/bin/sed -n 's/^cryptography-\([0-9.]*\)\.dist-info$/\1/p')
CFFI=$(ls "$ROOT/runtime/arm64/python/lib/python$PY_LINE/site-packages" | /usr/bin/sed -n 's/^cffi-\([0-9.]*\)\.dist-info$/\1/p')
lock_set pip_cryptography "$CRY"; [ -z "$CFFI" ] || lock_set pip_cffi "$CFFI"
# pip stays out of users' Macs
for DA in arm64 x86_64; do rm -rf "$ROOT/runtime/$DA/python/lib/python$PY_LINE/site-packages/pip" "$ROOT/runtime/$DA/python/lib/python$PY_LINE/site-packages"/pip-*.dist-info "$ROOT/runtime/$DA/python/bin/pip"*; done
"$HOSTPY" -c 'from cryptography.hazmat.primitives.ciphers.aead import AESGCM; from cryptography.hazmat.primitives.asymmetric import ec; print("  cryptography works on this Mac")'
echo "  cryptography $CRY${CFFI:+ · cffi $CFFI}"

say "6/8 Worker and setup files; signing programs"
cp "$DIST" "$ROOT/worker/install-procurator-browser-mac.sh"; chmod 755 "$ROOT/worker/install-procurator-browser-mac.sh"
cp "$HERE/setup-procurator.command" "$ROOT/Set Up PROCURATOR.command"; chmod 755 "$ROOT/Set Up PROCURATOR.command"
echo "$VERSION" > "$ROOT/VERSION"
/usr/bin/xattr -cr "$WORK/root" 2>/dev/null || true
if [ "$MODE" != unsigned ]; then
  n=0
  for DA in arm64 x86_64; do
    P="$ROOT/runtime/$DA/python"
    # libraries and extension modules first, then the programs (which carry the entitlements)
    while IFS= read -r f; do
      if /usr/bin/file -b "$f" | /usr/bin/grep -q 'Mach-O'; then
        case "$f" in "$P/bin/"*) continue;; esac
        codesign --force --timestamp --options runtime --sign "$APP_ID" "$f" >/dev/null 2>&1 || die "could not sign $f"; n=$((n+1))
      fi
    done < <(/usr/bin/find "$P" -type f \( -name '*.so' -o -name '*.dylib' \))
    for f in "$P"/bin/*; do
      [ -L "$f" ] && continue
      if /usr/bin/file -b "$f" | /usr/bin/grep -q 'Mach-O'; then
        codesign --force --timestamp --options runtime --entitlements "$HERE/python.entitlements" --sign "$APP_ID" "$f" >/dev/null 2>&1 || die "could not sign $f"; n=$((n+1))
      fi
    done
    NB="$ROOT/runtime/$DA/node/bin/node"
    if [ "${RESIGN_NODE:-0}" = 1 ]; then
      # Only if Apple's notary service refuses node with the Foundation's signature: same entitlements, your signature.
      codesign -d --entitlements - --xml "$NB" > "$WORK/node-$DA.entitlements" 2>/dev/null || die "could not read node's entitlements"
      codesign --force --timestamp --options runtime --entitlements "$WORK/node-$DA.entitlements" --sign "$APP_ID" "$NB" >/dev/null 2>&1 || die "could not sign node"
    fi
    codesign --verify --strict "$NB" || die "node's signature broke"
  done
  echo "  signed $n Python programs and libraries (node keeps $([ "${RESIGN_NODE:-0}" = 1 ] && echo 'your signature, with its own entitlements' || echo "the Node.js Foundation's signature"))"
  codesign --verify --strict "$ROOT/runtime/$HOSTDA/python/bin/python$PY_LINE" && "$HOSTPY" -c 'import cryptography.hazmat.bindings._rust' || die "the signed Python does not run"
fi

say "7/8 Package"
mkdir -p "$WORK/scripts"; cp "$HERE/scripts/postinstall" "$WORK/scripts/"; chmod 755 "$WORK/scripts/postinstall"
pkgbuild --root "$WORK/root" --identifier "$ID" --version "$VERSION" --scripts "$WORK/scripts" --install-location / \
  --ownership recommended "$WORK/component.pkg" >/dev/null
cat > "$WORK/distribution.xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
  <title>PROCURATOR for Mac</title>
  <background file="background.png" mime-type="image/png" alignment="bottomleft" scaling="none"/>
  <background-darkAqua file="background-dark.png" mime-type="image/png" alignment="bottomleft" scaling="none"/>
  <welcome file="welcome.html" mime-type="text/html"/>
  <conclusion file="conclusion.html" mime-type="text/html"/>
  <options customize="never" require-scripts="false" hostArchitectures="arm64,x86_64"/>
  <domains enable_localSystem="true"/>
  <allowed-os-versions><os-version min="12.0"/></allowed-os-versions>
  <choices-outline><line choice="default"><line choice="$ID"/></line></choices-outline>
  <choice id="default"/>
  <choice id="$ID" visible="false"><pkg-ref id="$ID"/></choice>
  <pkg-ref id="$ID" version="$VERSION" onConclusion="none">component.pkg</pkg-ref>
</installer-gui-script>
XML
PKG="$OUT/PROCURATOR-for-Mac-$VERSION.pkg"; rm -f "$PKG"
if [ "$MODE" = unsigned ]; then
  productbuild --distribution "$WORK/distribution.xml" --resources "$HERE/resources" --package-path "$WORK" "$PKG" >/dev/null
else
  productbuild --distribution "$WORK/distribution.xml" --resources "$HERE/resources" --package-path "$WORK" --sign "$INST_ID" --timestamp "$PKG" >/dev/null
  pkgutil --check-signature "$PKG" | /usr/bin/sed -n '1,4p' | /usr/bin/sed 's/^/  /'
fi
echo "  $(du -h "$PKG" | /usr/bin/awk '{print $1}')  $PKG"

say "8/8 Notarize and staple"
if [ "$MODE" = full ]; then
  echo "  sending to Apple's notary service (usually 2 to 15 minutes)..."
  SUB=$(xcrun notarytool submit "$PKG" --keychain-profile "$NOTARY_PROFILE" --wait --output-format json 2>&1) || true
  SUBID=$(echo "$SUB" | /usr/bin/tr -d '\n' | /usr/bin/sed -n 's/.*"id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
  STATUS=$(echo "$SUB" | /usr/bin/tr -d '\n' | /usr/bin/sed -n 's/.*"status"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
  echo "  submission $SUBID: $STATUS"
  if [ "$STATUS" != Accepted ]; then
    [ -n "$SUBID" ] && xcrun notarytool log "$SUBID" --keychain-profile "$NOTARY_PROFILE" "$OUT/notary-log.json" >/dev/null 2>&1 && echo "  Apple's reasons: $OUT/notary-log.json"
    echo "$SUB" | tail -5
    die "Apple did not accept the package. Send out/notary-log.json to Claude."
  fi
  xcrun stapler staple "$PKG" >/dev/null || die "stapling failed"
  spctl --assess --type install -vv "$PKG" 2>&1 | /usr/bin/sed 's/^/  /'
else
  echo "  skipped ($MODE)"
fi
sha "$PKG" > "$PKG.sha256"
say "Done"
echo "  $PKG"
echo "  sha256 $(cat "$PKG.sha256")"
echo "  lock:  $LOCK (keep it: later builds must match it)"
cat "$LOCK" | /usr/bin/sed 's/^/    /'
