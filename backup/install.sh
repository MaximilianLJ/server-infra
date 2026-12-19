#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if (( EUID != 0 )) || [[ -z "${SUDO_USER:-}" || "$SUDO_USER" == root ]] || (( $# != 2 )); then
    echo "Usage: sudo bash backup/install.sh /path/to/backup-disk /path/to/archive-disk" >&2
    exit 2
fi

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
home_root=$(getent passwd "$SUDO_USER" | cut -d: -f6)
stack_root="$home_root/srv"
infra_root="$home_root/server-infra"
if [[ -f "$home_root/.config/homelab-backup/config" ]]; then
    exec 8<>"$home_root/.local/state/homelab-backup/backup.lock"
    flock -w 3600 8
fi
backup_mount=$(realpath -e -- "$1")
archive_mount=$(realpath -e -- "$2")
backup_uuid=$(findmnt -rn -M "$backup_mount" -o UUID)
archive_uuid=$(findmnt -rn -M "$archive_mount" -o UUID)

if [[ -z "$backup_uuid" || -z "$archive_uuid" || "$backup_uuid" == "$archive_uuid" \
    || ! -d "$stack_root" || ! -d "$infra_root" \
    || ! -d "$archive_mount/ffxiv-flip-archive" ]]; then
    echo "Expected distinct mounted data disks and live homelab directories are required." >&2
    exit 1
fi

config_dir=/etc/homelab-backup
repository="$backup_mount/backups/restic"
password_file="$config_dir/restic-password"

if [[ -e "$config_dir/config" ]]; then
    previous_repository=$(bash -c 'source /etc/homelab-backup/config; printf "%s" "$RESTIC_REPOSITORY"')
    if [[ "$previous_repository" != "$repository" ]]; then
        echo "Existing backup configuration points to a different repository." >&2
        exit 1
    fi
fi

install -d -m 0700 "$config_dir"
if [[ ! -f "$password_file" ]]; then
    user_password="$home_root/.config/homelab-backup/restic-password"
    if [[ -f "$repository/config" && -f "$user_password" ]]; then
        install -m 0600 "$user_password" "$password_file"
    else
        echo "Choose a Restic recovery password and retain it outside this server."
        read -r -s -p "Repository password: " password
        printf '\n'
        read -r -s -p "Confirm repository password: " confirmation
        printf '\n'
        if [[ -z "$password" || "$password" != "$confirmation" ]]; then
            echo "Passwords are empty or do not match." >&2
            exit 1
        fi
        printf '%s\n' "$password" > "$password_file"
        unset password confirmation
    fi
    chmod 0600 "$password_file"
fi
chmod 0600 "$password_file"

if ! command -v restic >/dev/null; then
    apt-get install -y --no-install-recommends restic
fi

{
    printf 'HOME_ROOT=%q\n' "$home_root"
    printf 'STACK_ROOT=%q\n' "$stack_root"
    printf 'INFRA_ROOT=%q\n' "$infra_root"
    printf 'BACKUP_MOUNT=%q\n' "$backup_mount"
    printf 'ARCHIVE_MOUNT=%q\n' "$archive_mount"
    printf 'BACKUP_UUID=%q\n' "$backup_uuid"
    printf 'ARCHIVE_UUID=%q\n' "$archive_uuid"
    printf 'RESTIC_REPOSITORY=%q\n' "$repository"
    printf 'RESTIC_PASSWORD_FILE=%q\n' "$password_file"
} > "$config_dir/config"
chmod 0600 "$config_dir/config"

install -d -m 0700 "$repository"
if [[ ! -f "$repository/config" ]]; then
    restic --repo "$repository" --password-file "$password_file" init
else
    restic --repo "$repository" --password-file "$password_file" snapshots >/dev/null
fi

install -m 0755 "$source_dir/homelab-backup" /usr/local/sbin/homelab-backup
for unit in "$source_dir"/*.service "$source_dir"/*.timer; do
    install -m 0644 "$unit" "/etc/systemd/system/$(basename "$unit")"
done
systemctl daemon-reload

echo "Starting first backup. This can take several minutes."
systemctl start homelab-backup.service
cat /var/lib/homelab-backup/backup-status.json

echo "Starting isolated restore verification. Scheduling is enabled after it succeeds."
systemctl start homelab-backup-verify.service
cat /var/lib/homelab-backup/verify-status.json

systemctl enable --now homelab-backup.timer homelab-backup-maintenance.timer
if crontab -u "$SUDO_USER" -l 2>/dev/null | grep -q '^# BEGIN HOMELAB BACKUP$'; then
    crontab -u "$SUDO_USER" -l |
        awk '/^# BEGIN HOMELAB BACKUP$/ {managed=1; next} /^# END HOMELAB BACKUP$/ {managed=0; next} !managed' |
        crontab -u "$SUDO_USER" -
fi
systemctl list-timers --all homelab-backup.timer homelab-backup-maintenance.timer
echo "Backup, restore verification and scheduling completed."
