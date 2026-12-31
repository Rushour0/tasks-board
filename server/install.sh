#!/usr/bin/env bash
# Run on the server with sudo, from the private folder the laptop filled: install.sh COMMIT FOLDER. Safe to run again.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 DEBIAN_FRONTEND=noninteractive  # root must leave nothing in that folder that its owner cannot remove
umask 022

NODE=24.24.0
NODE_SUM_x64=e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17
NODE_SUM_arm64=1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31
CLOUDFLARED=2026.12.2
CF_SUM_amd64=758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2
CF_SUM_arm64=4dcab96c353485a9b7f3919c2762f2875560553469460c821a696b6f16e2d947
ROOT=/opt/tasks-board
DATA=/var/lib/tasks-board
COPIES=/var/backups/tasks-board
ETC=/etc/tasks-board
COMMIT=${1:?commit is needed}
SOURCE=${2:?source is needed}
stop() { echo "$*" >&2; exit 1; }

case $(uname -m) in x86_64) NODE_ARCH=x64 CF_ARCH=amd64 ;; aarch64) NODE_ARCH=arm64 CF_ARCH=arm64 ;; *) stop "This server needs an x64 or arm64 processor." ;; esac
. /etc/os-release
case "$ID:${VERSION_ID:-}" in ubuntu:22.04 | ubuntu:24.04 | debian:12 | debian:13) ;; *) stop "This server needs Ubuntu 22.04 or 24.04, or Debian 12 or 13." ;; esac
TMP=$(mktemp -d)  # also holds the Cloudflare certificate, so every way out removes it
trap 'rm -rf "$TMP"' EXIT

apt-get update -qq </dev/null
apt-get install -y -qq ca-certificates curl xz-utils python3 </dev/null >/dev/null
id tasks-board >/dev/null 2>&1 || useradd --system --user-group --home-dir "$DATA" --no-create-home --shell /usr/sbin/nologin tasks-board
install -d -o tasks-board -g tasks-board -m 0700 "$DATA" "$DATA/wrangler" "$COPIES" "$COPIES/before"
install -d -m 0755 "$ROOT" "$ROOT/releases"
install -d -o root -g tasks-board -m 0750 "$ETC"

# Keys go from the laptop's file to the server's file and are never an argument of any program.
settings=$(python3 - "$SOURCE/settings.json" <<'PY'
import json, os, re, shlex, shutil, sys
x = json.load(open(sys.argv[1]))
keys = x["keys"]
if any("'" in v or "\n" in v for v in keys.values()): sys.exit("A key has a character that cannot be stored.")
fd = os.open("/etc/tasks-board/keys", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.write(fd, "".join(f"{k}='{keys[k]}'\n" for k in ("VIEW_KEY", "PUBLISH_KEY", "VAPID_KEY")).encode())
os.close(fd)
shutil.chown("/etc/tasks-board/keys", "tasks-board", "tasks-board")
for k, ok in (("timezone", r"[A-Za-z0-9_+/-]+"), ("host", r"[A-Za-z0-9.-]*"), ("address", "tunnel|tailscale")):
    if not re.fullmatch(ok, x[k]): sys.exit(f"The {k} is not usable: {x[k]!r}")
    print(f"{k.upper()}={shlex.quote(x[k])}")
print(f"LOOK={int(x['look'])}")
print(f"STATS={'on' if x.get('stats', True) else 'off'}")
PY
)
rm -f "$SOURCE/settings.json"
eval "$settings"
[[ $ADDRESS != tunnel || -n $HOST ]] || stop "A tunnel needs a web address such as tasks.example.com."

if [[ ! -x $ROOT/node-v$NODE/bin/node ]]; then
  sum=NODE_SUM_$NODE_ARCH
  curl -fsSL -o "$TMP/node.tar.xz" "https://nodejs.org/dist/v$NODE/node-v$NODE-linux-$NODE_ARCH.tar.xz"
  echo "${!sum}  $TMP/node.tar.xz" | sha256sum -c --quiet -
  tar -xJf "$TMP/node.tar.xz" -C "$TMP" --no-same-owner
  rm -rf "$ROOT/node-v$NODE"
  mv "$TMP/node-v$NODE-linux-$NODE_ARCH" "$ROOT/node-v$NODE"
fi
ln -sfn "node-v$NODE" "$ROOT/node"
sum=CF_SUM_$CF_ARCH
if ! echo "${!sum}  $ROOT/cloudflared" | sha256sum -c --status - 2>/dev/null; then
  curl -fsSL -o "$TMP/cloudflared" "https://github.com/cloudflare/cloudflared/releases/download/$CLOUDFLARED/cloudflared-linux-$CF_ARCH"
  echo "${!sum}  $TMP/cloudflared" | sha256sum -c --quiet -
  install -m 0755 "$TMP/cloudflared" "$ROOT/cloudflared"
fi

if (($(awk '/^MemTotal/ {print $2}' /proc/meminfo) < 1572864)) && [[ $(wc -l </proc/swaps) -le 1 ]]; then
  # A container shares its host's swap, so it is left alone.
  if ! systemd-detect-virt -cq && fallocate -l 1G /swap-tasks-board && chmod 600 /swap-tasks-board && mkswap /swap-tasks-board >/dev/null && swapon /swap-tasks-board; then
    grep -q '^/swap-tasks-board ' /etc/fstab || echo '/swap-tasks-board none swap sw 0 0' >>/etc/fstab
  else
    echo "Note: could not add a swap file. Going on without one."
    rm -f /swap-tasks-board
  fi
fi

echo "Installing the board..."
python3 "$SOURCE/server/board.py" prepare "$COMMIT" "$SOURCE"

HARDEN="User=tasks-board
Group=tasks-board
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes"

if [[ $ADDRESS = tunnel ]]; then
  if [[ ! -s $ETC/tunnel.json || ! -s $ETC/tunnel-name || $(cat "$ETC/dns-done" 2>/dev/null) != "$HOST" ]]; then
    cert=$TMP/.cloudflared/cert.pem
    cf() {
      if [[ -z ${TASKS_BOARD_TEST_TUNNEL:-} ]]; then HOME=$TMP "$ROOT/cloudflared" tunnel --origincert "$cert" "$@"; return; fi
      case $1 in  # stand-ins for the three calls that need a Cloudflare account
        login) mkdir -p "$TMP/.cloudflared"; echo test >"$cert"; echo "Open this address to sign in: https://example.com/sign-in" ;;
        create) echo '{"AccountTag":"test","TunnelSecret":"dGVzdA==","TunnelID":"00000000-0000-0000-0000-000000000000"}' >"$3" ;;
        route) [[ $TASKS_BOARD_TEST_TUNNEL != taken ]] ;;
      esac
    }
    echo "Open the Cloudflare address printed next, sign in, and pick the domain of $HOST."
    cf login
    if [[ ! -s $ETC/tunnel.json || ! -s $ETC/tunnel-name ]]; then
      name=tasks-board-$(python3 -c 'import secrets; print(secrets.token_hex(3))')
      cf create --credentials-file "$TMP/tunnel.json" "$name"
      install -o tasks-board -g tasks-board -m 0600 "$TMP/tunnel.json" "$ETC/tunnel.json"
      echo "$name" >"$ETC/tunnel-name"
    fi
    cf route dns "$(cat "$ETC/tunnel-name")" "$HOST" || stop "Could not point $HOST at this server. If Cloudflare says the name is taken: open the DNS records of your domain, delete the record named $HOST (A, AAAA or CNAME), then run the setup again."
    echo "$HOST" >"$ETC/dns-done"
    rm -rf "$TMP/.cloudflared"
  fi
  # The ID, not the name: looking a name up would need the certificate that was just removed.
  id=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["TunnelID"])' "$ETC/tunnel.json")
  printf 'tunnel: %s\ncredentials-file: %s\ningress:\n  - hostname: %s\n    service: http://127.0.0.1:8799\n  - service: http_status:404\n' \
    "$id" "$ETC/tunnel.json" "$HOST" >"$ETC/tunnel.yml"
  chown tasks-board:tasks-board "$ETC/tunnel.yml"
  chmod 0600 "$ETC/tunnel.yml"
  cat >/etc/systemd/system/tasks-board-tunnel.service <<EOF
[Unit]
Description=Tasks board tunnel
After=network-online.target tasks-board.service
Wants=network-online.target
StartLimitIntervalSec=0
[Service]
$HARDEN
Environment=HOME=$DATA
ExecStart=$ROOT/cloudflared --no-autoupdate tunnel --config $ETC/tunnel.yml run
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOF
else
  systemctl disable --now tasks-board-tunnel.service 2>/dev/null || true
  if ! command -v tailscale >/dev/null; then
    install -d -m 0755 /etc/apt/keyrings
    repo=https://pkgs.tailscale.com/stable/$ID
    curl -fsSL "$repo/$VERSION_CODENAME.noarmor.gpg" -o /etc/apt/keyrings/tailscale.gpg
    echo "deb [signed-by=/etc/apt/keyrings/tailscale.gpg] $repo $VERSION_CODENAME main" >/etc/apt/sources.list.d/tailscale.list
    apt-get update -qq </dev/null
    apt-get install -y -qq tailscale </dev/null >/dev/null
  fi
  if ! tailscale status >/dev/null 2>&1; then
    echo "Open the Tailscale address printed next and sign in."
    tailscale up
  fi
  tailscale funnel --bg 8799
  HOST=$(tailscale status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
  [[ $HOST =~ ^[A-Za-z0-9.-]+$ ]] || stop "Tailscale gave no address."
fi

# A fresh file each time, so MOVED_TO from an earlier move away is gone.
printf 'TIMEZONE=%s\nHOST=%s\nLOOK=%s\nSTATS=%s\n' "$TIMEZONE" "$HOST" "$LOOK" "$STATS" >"$ETC/env"
chmod 0644 "$ETC/env"

# The code is read-only for the service. Wrangler writes next to it (.wrangler), which is bound to the data folder.
cat >/etc/systemd/system/tasks-board.service <<EOF
[Unit]
Description=Tasks board
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0
[Service]
$HARDEN
WorkingDirectory=$ROOT/current
Environment=MOVED_TO=
EnvironmentFile=$ETC/env
Environment=HOME=$DATA XDG_CONFIG_HOME=$DATA/config XDG_CACHE_HOME=$DATA/cache
Environment=WRANGLER_SEND_METRICS=false WRANGLER_LOG_PATH=$DATA/logs CLOUDFLARE_CF_FETCH_ENABLED=false
ExecStart=$ROOT/node/bin/node node_modules/wrangler/bin/wrangler.js dev -c wrangler.jsonc --ip 127.0.0.1 --port 8799 --inspector-ip 127.0.0.1 --persist-to $DATA --host \${HOST} --upstream-protocol https --live-reload=false --show-interactive-dev-session=false --log-level warn --env-file $ETC/keys --var TIMEZONE:\${TIMEZONE} --var LOOK:\${LOOK} --var MOVED_TO:\${MOVED_TO} --var STATS:\${STATS}
BindPaths=$DATA/wrangler:$ROOT/current/.wrangler
ReadWritePaths=$DATA
Restart=always
RestartSec=3
MemoryMax=700M
[Install]
WantedBy=multi-user.target
EOF
cat >/etc/systemd/system/tasks-board-backup.service <<EOF
[Unit]
Description=Copy the tasks board
[Service]
Type=oneshot
$HARDEN
ExecStart=/usr/bin/python3 -B $ROOT/current/server/board.py backup
ReadWritePaths=$DATA $COPIES
EOF
cat >/etc/systemd/system/tasks-board-backup.timer <<EOF
[Unit]
Description=Daily tasks board copy
[Timer]
OnCalendar=*-*-* 03:30:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --quiet tasks-board.service tasks-board-backup.timer
python3 "$SOURCE/server/board.py" switch "$COMMIT"
systemctl start tasks-board-backup.timer
if [[ $ADDRESS = tunnel ]]; then
  systemctl enable --quiet tasks-board-tunnel.service
  systemctl restart tasks-board-tunnel.service
fi
if sshd -T 2>/dev/null | grep -qx 'passwordauthentication yes'; then echo "Note: SSH password logins are on. This setup did not change SSH settings."; fi
echo "https://$HOST" | tee "$ETC/url" >"$SOURCE/url"
chmod 0644 "$ETC/url" "$SOURCE/url"
echo "The board runs at https://$HOST"
