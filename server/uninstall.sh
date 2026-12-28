#!/usr/bin/env bash
set -euo pipefail
# A Tailscale address would otherwise keep pointing at this port from the internet.
if grep -qs '\.ts\.net$' /etc/tasks-board/url; then tailscale funnel --https=443 off || true; fi
systemctl disable --now tasks-board.service tasks-board-tunnel.service tasks-board-backup.timer 2>/dev/null || true
rm -f /etc/systemd/system/tasks-board.service /etc/systemd/system/tasks-board-tunnel.service /etc/systemd/system/tasks-board-backup.service /etc/systemd/system/tasks-board-backup.timer
rm -rf /opt/tasks-board
systemctl daemon-reload
if [[ ${1:-} = --all ]]; then rm -rf /var/lib/tasks-board /var/backups/tasks-board /etc/tasks-board; fi
echo "Removed the board program. Data, copies and keys were kept. Use --all to remove those too."
