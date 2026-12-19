#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

if (( EUID == 0 )) || (( $# != 2 )); then
    echo "Usage: bash backup/install-user.sh /path/to/backup-disk /path/to/archive-disk" >&2
    exit 2
fi

if [[ -d /etc/homelab-backup ]] || systemctl is-active --quiet homelab-backup.timer; then
    echo "Root-managed backup setup already exists. Use that installer instead." >&2
    exit 1
fi

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
home_root="$HOME"
stack_root="$home_root/srv"
infra_root="$home_root/server-infra"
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

config_dir="$home_root/.config/homelab-backup"
state="$home_root/.local/state/homelab-backup"
repository="$backup_mount/backups/restic"
password_file="$config_dir/restic-password"
install -d -m 0700 "$config_dir" "$state" "$repository"

if [[ -e "$repository/config" && ! -f "$password_file" ]]; then
    echo "Existing repository found without its user recovery password." >&2
    exit 1
fi
if [[ ! -f "$password_file" ]]; then
    openssl rand -base64 48 > "$password_file"
fi
chmod 0600 "$password_file"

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

if ! docker image inspect restic/restic:0.16.4 >/dev/null 2>&1; then
    docker pull restic/restic:0.16.4
fi

restic_action=(docker run --rm --pull never --network none --hostname "$(hostname)"
    --mount "type=bind,source=$repository,target=/repository"
    --mount "type=bind,source=$password_file,target=/run/restic-password,readonly"
    restic/restic:0.16.4 --repo /repository --password-file /run/restic-password --no-cache)
if [[ ! -f "$repository/config" ]]; then
    "${restic_action[@]}" init
else
    "${restic_action[@]}" snapshots >/dev/null
fi

echo "Starting first Docker-based backup."
bash "$source_dir/homelab-backup" backup
echo "Testing the restored application data and databases."
bash "$source_dir/homelab-backup" verify
bash "$source_dir/enable-user-schedule.sh"
echo "Docker-based Restic backup, restore verification and user cron scheduling completed."
echo "Retain the generated recovery password privately and separately from this server."
