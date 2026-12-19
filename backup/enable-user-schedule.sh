#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if (( EUID == 0 )); then
    echo "Use the normal homelab user for this scheduler." >&2
    exit 2
fi

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
state="$HOME/.local/state/homelab-backup"
if [[ -d /etc/homelab-backup ]] || systemctl is-active --quiet homelab-backup.timer; then
    echo "Root-managed backup setup already exists." >&2
    exit 1
fi

python3 -B - "$state" <<'PY'
import json
import sys
from pathlib import Path

state = Path(sys.argv[1])
backup = json.loads((state / "backup-status.json").read_text())
verify = json.loads((state / "verify-status.json").read_text())
if (
    backup["result"] != "success"
    or verify["result"] != "success"
    or not backup.get("snapshot_id")
    or verify["started_at"] < backup["finished_at"]
):
    raise SystemExit("A successful backup and subsequent restore verification are required.")
PY

cron_file=$(mktemp "$state/crontab.XXXXXX")
trap 'rm -f -- "$cron_file"' EXIT
if ! crontab -l > "$cron_file" 2>/dev/null; then
    : > "$cron_file"
fi
touch "$state/cron-backup.log" "$state/cron-maintenance.log"
chmod 0600 "$state/cron-backup.log" "$state/cron-maintenance.log"
awk '/^# BEGIN HOMELAB BACKUP$/ {managed=1; next} /^# END HOMELAB BACKUP$/ {managed=0; next} !managed' "$cron_file" |
    {
        cat
        printf '# BEGIN HOMELAB BACKUP\n'
        printf '30 2 * * * /bin/bash %s/homelab-backup backup > %s/cron-backup.log 2>&1\n' "$source_dir" "$state"
        printf '30 5 * * 0 /bin/bash %s/homelab-backup maintenance > %s/cron-maintenance.log 2>&1\n' "$source_dir" "$state"
        printf '# END HOMELAB BACKUP\n'
    } | crontab -
echo "Nightly backup and weekly maintenance are scheduled."
