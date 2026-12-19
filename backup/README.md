# Homelab backups

Restic protects the live Compose stacks, application configuration and persistent data, selected host configuration, the infrastructure repository and the FFXIV listing archive. Logical database exports and online SQLite backups are included. Rebuildable application caches, FFXIV logs and Prometheus time-series history are omitted.

## Set up

Run on the actual server with the two mounted data disks as arguments. Enter a repository password in the terminal and store it separately from the server.

```sh
sudo bash backup/install.sh /path/to/backup-disk /path/to/archive-disk
```

The installer installs the Ubuntu Restic package, creates the encrypted repository under the backup disk's `backups/restic` directory, installs the root-owned backup program and systemd units, and runs an initial backup and isolated restore test.

The nightly backup starts at 02:30 UTC. Weekly retention keeps seven daily, four weekly and six monthly snapshots. Maintenance runs Sundays at 05:30 UTC and checks the contents of all retained encrypted data packs. The backup program checks the identities of both mounted disks and serializes backup, maintenance and verification operations.

The runtime configuration and password are in `/etc/homelab-backup/`. The repository password is stored separately from backup data, and should also be retained securely off the server. Neither file belongs in this Git repository.

When sudo authentication is unavailable, `install-user.sh` implements the same request using a pinned Restic Docker image and the existing user cron service. It uses read-only binds for backup sources, including the known Docker data directories, and writes status and logs under `~/.local/state/homelab-backup/`. The generated repository password and configuration are under `~/.config/homelab-backup/`. The same schedule and isolated database restore checks apply. Run only one scheduler for the repository.

```sh
bash backup/install-user.sh /path/to/backup-disk /path/to/archive-disk
```

## Operations

- Start an on-demand system backup: `sudo systemctl start homelab-backup.service`.
- Verify a system restore: `sudo systemctl start homelab-backup-verify.service`.
- Check system scheduling: `systemctl list-timers 'homelab-backup*'`.
- Check system results: `cat /var/lib/homelab-backup/{backup,verify,maintenance}-status.json`.
- Check system logs: `journalctl -u homelab-backup.service -u homelab-backup-verify.service -u homelab-backup-maintenance.service`.
- For the Docker-based installation, run `bash backup/homelab-backup backup` or `bash backup/homelab-backup verify`, check `crontab -l` and read the corresponding status JSON and cron logs in the user state directory.
- If installation stops after the backup and recovery verification have succeeded, `bash backup/enable-user-schedule.sh` resumes the scheduling step after validating the result records.

The verify job checks the repository, restores a configuration sample and SQLite databases, and restores both PostgreSQL exports and the Uptime Kuma database in temporary containers with networking disabled. The disposable PostgreSQL test clusters use faster, non-durable bulk-loading settings. Production restore procedures retain PostgreSQL durability defaults.

## Restore

On an authenticated root shell, source the installed backup configuration. List available snapshots with:

```sh
restic --repo "$RESTIC_REPOSITORY" --password-file "$RESTIC_PASSWORD_FILE" snapshots
```

For the Docker-based installation the same encrypted repository can be inspected without sudo:

```sh
source ~/.config/homelab-backup/config
docker run --rm --network none \
  --mount "type=bind,source=$RESTIC_REPOSITORY,target=/repository,readonly" \
  --mount "type=bind,source=$RESTIC_PASSWORD_FILE,target=/run/restic-password,readonly" \
  restic/restic:0.16.4 --repo /repository --password-file /run/restic-password --no-lock snapshots
```

Restore into a separate empty directory for inspection and recover the required files from the resulting path structure. Consult the corresponding stack configuration and stop affected services before replacing live state.

The snapshot contains ordinary configuration and file paths, plus a staged recovery tree under `/var/lib/homelab-backup/staging/`. PostgreSQL cluster SQL exports and the embedded Uptime Kuma MariaDB export are in `databases/`. SQLite backups are in `sqlite/`, with paths relative to the live stack root. Restore database exports into matching, isolated database engines before switching production storage. The optional `adguard-overlay/` subdirectory covers the original AdGuard data before its persistent mount migration.

The local disk protects against a failure of the main system disk and provides recoverable snapshots for accidental file changes. A separately stored repository copy remains a future improvement for whole-host loss.
