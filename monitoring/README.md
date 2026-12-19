# Homelab monitoring

The Grafana home page is **Homelab · Overview**, with navigation to Host, Containers, Storage & Backups, Services and FFXIV. The dashboards and alert rules are provisioned from the Grafana directory. The old imported dashboards remain available in the Previous dashboards folder.

## Data sources

- Prometheus scrapes node-exporter, cAdvisor and named blackbox HTTP/TCP/DNS probes.
- The user-level `publish-host-metrics.py` collector runs every five minutes and publishes backup/restore results, FFXIV job status, Docker stack state, database size, host network counters and disk SMART metrics via node-exporter's textfile collector.
- SMART checks use temporary, network-disabled smartctl containers with read-only access to the individual mounted drive. SATA uses SYS_RAWIO and respects standby; NVMe uses SYS_ADMIN for the read-only health ioctl. No long-running privileged disk exporter or additional application network access is required.
- The FFXIV API health check uses the local loopback endpoint. The public website check accepts HTTP 401 because it is an authenticated endpoint; the separate origin TCP check monitors local reachability.

Run the collector directly to refresh measurements:

```sh
python3 -B monitoring/publish-host-metrics.py
```

The generated dashboards and alert files are reproducible:

```sh
python3 -B monitoring/generate-dashboards.py
python3 -B monitoring/generate-alerts.py
```

Copy the provisioned files to the live monitoring stack and reload the corresponding Grafana provisioners. The live Compose file points Grafana's default home dashboard at the overview JSON. The existing Prometheus datasource UID remains stable.

## Alert notifications

Fifteen Grafana-managed rules evaluate disk health and capacity, backup failures and age, service reachability, FFXIV status, collector freshness and host CPU/RAM. A Discord webhook is required for delivery.

Create a Discord channel webhook and save its URL privately to `~/.config/homelab-discord-webhook` with mode 600. Then run:

```sh
python3 -B monitoring/configure-discord.py
```

The script configures the Grafana contact point and the routing for homelab alert rules using the local administrative API. The webhook value stays out of Git and command output. For additional Uptime Kuma-specific notifications, add the same or a dedicated Discord contact in Uptime Kuma's notification settings and assign it to the desired monitors.
