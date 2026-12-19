#!/usr/bin/env python3
"""Generate Grafana-managed monitoring rules, without notification credentials."""

from pathlib import Path
import yaml


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "grafana/provisioning/alerting/homelab.yaml"
DATASOURCE = "PBFA97CFB590B2093"


def rule(uid, title, expr, comparison, threshold, duration, component,
         dashboard, panel, description, *, severity="warning", no_data="NoData"):
    return {
        "uid": uid,
        "title": title,
        "condition": "B",
        "data": [
            {
                "refId": "A", "datasourceUid": DATASOURCE,
                "relativeTimeRange": {"from": 600, "to": 0},
                "model": {
                    "datasource": {"type": "prometheus", "uid": DATASOURCE},
                    "editorMode": "code", "expr": expr, "instant": True, "range": False,
                    "intervalMs": 1000, "maxDataPoints": 43200, "refId": "A",
                },
            },
            {
                "refId": "B", "datasourceUid": "__expr__",
                "relativeTimeRange": {"from": 0, "to": 0},
                "model": {
                    "datasource": {"type": "__expr__", "uid": "__expr__"},
                    "expression": "A", "type": "threshold", "refId": "B",
                    "intervalMs": 1000, "maxDataPoints": 43200,
                    "conditions": [{
                        "evaluator": {"params": [threshold], "type": comparison},
                        "operator": {"type": "and"}, "query": {"params": ["B"]},
                        "reducer": {"params": [], "type": "last"}, "type": "query",
                    }],
                },
            },
        ],
        "dashboardUid": f"homelab-{dashboard}",
        "panelId": panel,
        "noDataState": no_data,
        "execErrState": "Error",
        "for": duration,
        "annotations": {"summary": title, "description": description},
        "labels": {"scope": "homelab", "component": component, "severity": severity},
        "isPaused": False,
    }


rules = [
    rule("homelab-filesystem-space", "Filesystem over 85% used",
         '100 * (1 - node_filesystem_avail_bytes{mountpoint=~"/|/mnt/hdd1|/mnt/hdd6",job="node"} / node_filesystem_size_bytes{mountpoint=~"/|/mnt/hdd1|/mnt/hdd6",job="node"})',
         "gt", 85, "10m", "storage", "storage", 1, "A monitored filesystem has less than 15% available."),
    rule("homelab-disk-missing", "Required disk mount unavailable",
         "homelab_disk_mounted", "lt", 1, "5m", "storage", "storage", 4,
         "The monitor could not resolve a required filesystem to its physical drive.", severity="critical"),
    rule("homelab-smart-failure", "SMART health check failed",
         "homelab_disk_smart_passed", "lt", 1, "0s", "storage", "storage", 3,
         "A drive reported a failed SMART overall health check.", severity="critical", no_data="OK"),
    rule("homelab-smart-unavailable", "Drive SMART telemetry unavailable",
         "homelab_disk_smart_available + homelab_disk_standby", "lt", 1, "15m", "storage", "storage", 4,
         "A mounted drive is not reporting SMART health and is not in standby."),
    rule("homelab-ata-errors", "Disk has pending or uncorrectable sectors",
         'sum by(device,mountpoint) ({__name__=~"homelab_disk_(pending_sectors|uncorrectable_sectors)"})',
         "gt", 0, "5m", "storage", "storage", 7,
         "A SATA drive reported pending or uncorrectable sectors.", severity="critical", no_data="OK"),
    rule("homelab-nvme-warning", "NVMe critical warning",
         "homelab_disk_nvme_critical_warning", "gt", 0, "0s", "storage", "storage", 8,
         "The NVMe controller reported a critical SMART warning.", severity="critical", no_data="OK"),
    rule("homelab-backup-failed", "Latest backup failed",
         'homelab_backup_operation_success{operation="backup"}', "lt", 1, "0s",
         "backup", "storage", 13, "The backup job did not finish successfully.", severity="critical"),
    rule("homelab-backup-stale", "No successful backup within 36 hours",
         'time() - homelab_backup_last_success_timestamp_seconds{operation="backup"}',
         "gt", 129600, "5m", "backup", "storage", 9,
         "The local recovery snapshot is older than the expected daily schedule.", severity="critical"),
    rule("homelab-backup-verify-failed", "Latest recovery verification failed",
         'homelab_backup_operation_success{operation="verify"}', "lt", 1, "0s",
         "backup", "storage", 12, "A recovery verification failed.", severity="critical", no_data="OK"),
    rule("homelab-service-down", "Monitored endpoint unavailable",
         'probe_success{service!=""}', "lt", 1, "5m", "services", "services", 1,
         "A named service endpoint failed its reachability probe."),
    rule("homelab-ffxiv-api-down", "FFXIV API unavailable",
         "homelab_ffxiv_api_up", "lt", 1, "10m", "ffxiv", "ffxiv", 1,
         "The host could not reach the FFXIV API health endpoint."),
    rule("homelab-ffxiv-job-failed", "FFXIV scheduled task failed",
         "homelab_ffxiv_job_success", "lt", 1, "5m", "ffxiv", "ffxiv", 2,
         "The last observed completion of an FFXIV scheduled task failed.", no_data="OK"),
    rule("homelab-metrics-stale", "Homelab collector data stale",
         "time() - homelab_metrics_generated_timestamp_seconds", "gt", 900, "5m",
         "monitoring", "services", 5, "The five-minute host collector has not updated its metrics.", no_data="Alerting"),
    rule("homelab-cpu-high", "Host CPU over 90%",
         '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle",job="node"}[5m])))',
         "gt", 90, "15m", "host", "host", 2, "Sustained high host CPU utilization."),
    rule("homelab-memory-high", "Host RAM over 90% used",
         "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)",
         "gt", 90, "15m", "host", "host", 3, "Sustained low available host memory."),
]

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
OUTPUT.write_text(yaml.safe_dump({"apiVersion": 1, "groups": [{
    "orgId": 1, "name": "Homelab health", "folder": "Homelab", "interval": "1m", "rules": rules,
}]}, sort_keys=False, allow_unicode=True))
