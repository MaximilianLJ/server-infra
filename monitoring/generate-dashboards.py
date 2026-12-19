#!/usr/bin/env python3
"""Generate the curated Grafana monitoring dashboards."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "grafana/provisioning/dashboards/homelab"
DATASOURCE = {"type": "prometheus", "uid": "PBFA97CFB590B2093"}
PAGES = {
    "overview": "Overview",
    "host": "Host",
    "containers": "Containers",
    "storage": "Storage & Backups",
    "services": "Services",
    "ffxiv": "FFXIV",
}

CPU = '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle",job="node"}[$__rate_interval])))'
MEMORY = '100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)'
ROOT_USED = '100 * (1 - node_filesystem_avail_bytes{mountpoint="/",job="node"} / node_filesystem_size_bytes{mountpoint="/",job="node"})'
DISKS = 'mountpoint=~"/|/mnt/hdd1|/mnt/hdd6",job="node"'
SERVICE_HEALTH = '(sum(probe_success{service!=""}) + sum(homelab_ffxiv_api_up)) / (count(probe_success{service!=""}) + count(homelab_ffxiv_api_up)) * 100'


def thresholds(*steps, base="green"):
    return {"mode": "absolute", "steps": [{"color": base, "value": None}] +
            [{"color": color, "value": value} for value, color in steps]}


def mapping(zero="Down", one="Up", zero_color="red", one_color="green"):
    return [{"type": "value", "options": {
        "0": {"text": zero, "color": zero_color, "index": 0},
        "1": {"text": one, "color": one_color, "index": 1},
    }}]


def queries(items, instant=False):
    return [{
        "refId": chr(ord("A") + index),
        "datasource": DATASOURCE,
        "editorMode": "code",
        "expr": expr,
        "legendFormat": legend,
        "instant": instant,
        "range": not instant,
    } for index, (expr, legend) in enumerate(items)]


def position(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def stat(title, expr, x, y, w=6, h=4, *, unit="short", legend="", steps=None, maps=None,
         description="", maximum=None):
    items = expr if isinstance(expr, list) else [(expr, legend)]
    defaults = {"unit": unit, "color": {"mode": "thresholds"}, "thresholds": steps or thresholds()}
    if maps:
        defaults["mappings"] = maps
    if maximum is not None:
        defaults.update(min=0, max=maximum)
    return {
        "type": "stat", "title": title, "description": description,
        "datasource": DATASOURCE, "gridPos": position(x, y, w, h),
        "targets": queries(items, instant=True),
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {
            "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": ""},
            "orientation": "auto", "textMode": "value_and_name",
            "colorMode": "value", "graphMode": "none", "justifyMode": "center",
            "wideLayout": True,
        },
    }


def trend(title, items, x, y, w=12, h=7, *, unit="short", description="", maximum=None):
    defaults = {
        "unit": unit, "color": {"mode": "palette-classic"},
        "custom": {
            "drawStyle": "line", "lineInterpolation": "linear", "lineWidth": 2,
            "fillOpacity": 8, "showPoints": "never", "axisPlacement": "auto",
            "spanNulls": False,
        },
    }
    if maximum is not None:
        defaults.update(min=0, max=maximum)
    return {
        "type": "timeseries", "title": title, "description": description,
        "datasource": DATASOURCE, "gridPos": position(x, y, w, h),
        "targets": queries(items),
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {
            "legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "mean"]},
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
    }


def bars(title, expr, legend, x, y, w=12, h=6, *, unit="short", steps=None, maximum=None):
    defaults = {"unit": unit, "color": {"mode": "thresholds"}, "thresholds": steps or thresholds()}
    if maximum is not None:
        defaults.update(min=0, max=maximum)
    return {
        "type": "bargauge", "title": title, "datasource": DATASOURCE,
        "gridPos": position(x, y, w, h), "targets": queries([(expr, legend)], instant=True),
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {
            "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": ""},
            "orientation": "horizontal", "displayMode": "gradient",
            "showUnfilled": True,
        },
    }


def text(title, body, x, y, w=24, h=3):
    return {"type": "text", "title": title, "gridPos": position(x, y, w, h),
            "options": {"mode": "markdown", "content": body}}


def dashboard(key, panels, description, period="6h"):
    for index, panel in enumerate(panels, 1):
        panel["id"] = index
    return {
        "uid": f"homelab-{key}", "title": f"Homelab · {PAGES[key]}",
        "description": description, "tags": ["homelab", "operations"],
        "timezone": "browser", "schemaVersion": 39, "version": 1,
        "refresh": "30s", "time": {"from": f"now-{period}", "to": "now"},
        "editable": True, "graphTooltip": 1, "panels": panels,
        "links": [
            {"type": "link", "title": title, "url": f"/d/homelab-{name}",
             "targetBlank": False, "includeVars": False, "keepTime": True}
            for name, title in PAGES.items() if name != key
        ],
    }


PERCENT = thresholds((70, "yellow"), (85, "red"))
BACKUP_AGE = 'time() - homelab_backup_last_success_timestamp_seconds{operation="backup"}'
HEALTH = mapping()
JOB_HEALTH = mapping("Failed", "Passed")
FILESYSTEM_USE = f'100 * (1 - node_filesystem_avail_bytes{{{DISKS}}} / node_filesystem_size_bytes{{{DISKS}}})'
FILESYSTEM_FREE = f'node_filesystem_avail_bytes{{{DISKS}}}'
CONTAINER_CPU = 'sum by (name) (rate(container_cpu_usage_seconds_total{name!=""}[$__rate_interval])) * 100'
CONTAINER_MEMORY = 'max by (name) (container_memory_working_set_bytes{name!=""})'
SERVICE_STATES = [('probe_success{service!=""}', "{{service}}"), ('homelab_ffxiv_api_up', "FFXIV API")]
SERVICE_LATENCY = [('probe_duration_seconds{service!=""}', "{{service}}"), ('homelab_ffxiv_api_probe_duration_seconds', "FFXIV API")]
SMART_HEALTH = [('homelab_disk_smart_passed', "{{mountpoint}} · {{device}}")]
SMART_AVAILABLE = [('homelab_disk_smart_available', "{{mountpoint}} · {{device}}")]
TEMPERATURE = [('homelab_disk_temperature_celsius', "{{mountpoint}} · {{device}}")]


overview = dashboard("overview", [
    text("Go to", "### [Host](/d/homelab-host)　 ·　 [Containers](/d/homelab-containers)　 ·　 "
         "[Storage & Backups](/d/homelab-storage)　 ·　 [Services](/d/homelab-services)　 ·　 [FFXIV](/d/homelab-ffxiv)", 0, 0, h=3),
    stat("CPU", CPU, 0, 3, 4, unit="percent", steps=PERCENT, maximum=100),
    stat("RAM used", MEMORY, 4, 3, 4, unit="percent", steps=PERCENT, maximum=100),
    stat("Root disk used", ROOT_USED, 8, 3, 4, unit="percent", steps=PERCENT, maximum=100),
    stat("Service checks", SERVICE_HEALTH, 12, 3, 4, unit="percent", steps=thresholds((95, "yellow"), (100, "green"), base="red"), maximum=100),
    stat("Last backup age", BACKUP_AGE, 16, 3, 4, unit="s", steps=thresholds((90000, "yellow"), (129600, "red"))),
    stat("SMART drives reporting", 'sum(homelab_disk_smart_available)', 20, 3, 4, unit="short",
         steps=thresholds((2, "yellow"), (3, "green"), base="red"), description="Three mounted drives are monitored."),
    stat("Service availability", SERVICE_STATES, 0, 7, 16, 7, maps=HEALTH,
         description="Public website HTTP 401 is accepted as an authenticated endpoint response."),
    stat("Backup and restore checks", 'homelab_backup_operation_success{operation=~"backup|verify"}', 16, 7, 8, 7,
         legend="{{operation}}", maps=JOB_HEALTH),
    trend("Host resource history", [(CPU, "CPU used"), (MEMORY, "RAM used")], 0, 14, unit="percent", maximum=100),
    bars("Filesystem utilization", FILESYSTEM_USE, "{{mountpoint}}", 12, 14, h=7, unit="percent", steps=PERCENT, maximum=100),
    stat("Drive SMART health", SMART_HEALTH, 0, 21, 12, 4, maps=mapping("Failing", "Passed")),
    stat("FFXIV market scan and API", [('homelab_ffxiv_job_success{task="market-scan"}', "Last scan"), ('homelab_ffxiv_api_up', "API")],
         12, 21, 12, 4, maps=JOB_HEALTH),
], "Operational home page with links to focused dashboards.")

host = dashboard("host", [
    stat("Host uptime", 'node_time_seconds - node_boot_time_seconds', 0, 0, unit="s"),
    stat("CPU busy", CPU, 6, 0, unit="percent", steps=PERCENT, maximum=100),
    stat("RAM available", 'node_memory_MemAvailable_bytes', 12, 0, unit="bytes"),
    stat("5-minute load", 'node_load5', 18, 0, unit="short"),
    trend("CPU utilization", [(CPU, "Busy"), ('100 * avg(rate(node_cpu_seconds_total{mode="iowait"}[$__rate_interval]))', "I/O wait"),
                              ('100 * avg(rate(node_cpu_seconds_total{mode="system"}[$__rate_interval]))', "System")], 0, 4, unit="percent", maximum=100),
    trend("Memory", [('node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes', "Used"), ('node_memory_MemAvailable_bytes', "Available"),
                      ('node_memory_SwapTotal_bytes - node_memory_SwapFree_bytes', "Swap used")], 12, 4, unit="bytes"),
    trend("System load", [('node_load1', "1 minute"), ('node_load5', "5 minutes"), ('node_load15', "15 minutes")], 0, 11),
    trend("LAN interface throughput", [('rate(homelab_network_receive_bytes_total[10m])', "{{device}} receive"),
                                       ('rate(homelab_network_transmit_bytes_total[10m])', "{{device}} transmit")], 12, 11, unit="Bps",
          description="Host network counters sampled every five minutes."),
], "CPU, memory, uptime, load and Ethernet traffic.")

containers = dashboard("containers", [
    stat("Running stack containers", 'sum(homelab_container_running)', 0, 0),
    stat("Stopped stack containers", 'count(homelab_container_running) - sum(homelab_container_running)', 6, 0,
         description="Includes intentionally stopped Gemini Assistant."),
    stat("cAdvisor CPU", 'sum(rate(container_cpu_usage_seconds_total{name="cadvisor"}[$__rate_interval])) * 100', 12, 0, unit="percent"),
    stat("Container memory", f'sum({CONTAINER_MEMORY})', 18, 0, unit="bytes"),
    stat("Compose service states", 'homelab_container_running', 0, 4, 24, 8, legend="{{container}}",
         maps=mapping("Stopped", "Running", "gray", "green")),
    trend("CPU by container (top 10)", [(f"topk(10, {CONTAINER_CPU})", "{{name}}")], 0, 12, unit="percent",
          description="100% corresponds to one CPU core."),
    bars("Current memory by container (top 10)", f"topk(10, {CONTAINER_MEMORY})", "{{name}}", 12, 12, h=7, unit="bytes"),
    trend("Container memory trends (top 10)", [(f"topk(10, {CONTAINER_MEMORY})", "{{name}}")], 0, 19, unit="bytes"),
    trend("Container receive traffic (top 8)", [('topk(8, sum by(name) (rate(container_network_receive_bytes_total{name!=""}[$__rate_interval])))', "{{name}}")], 12, 19, unit="Bps"),
], "Docker stack states and resource utilization.")

storage = dashboard("storage", [
    bars("Filesystem utilization", FILESYSTEM_USE, "{{mountpoint}}", 0, 0, h=6, unit="percent", steps=PERCENT, maximum=100),
    bars("Available storage", FILESYSTEM_FREE, "{{mountpoint}}", 12, 0, h=6, unit="bytes"),
    stat("SMART health", SMART_HEALTH, 0, 6, 12, 5, maps=mapping("Failing", "Passed")),
    stat("SMART telemetry available", SMART_AVAILABLE, 12, 6, 12, 5, maps=mapping("Unavailable", "Reporting", "yellow", "green"),
         description="A sleeping USB disk may temporarily be unavailable without meaning it failed."),
    trend("Drive temperatures", TEMPERATURE, 0, 11, unit="celsius"),
    trend("Disk throughput", [('sum by(device) (rate(node_disk_read_bytes_total{device=~"sda|sdb|nvme0n1"}[$__rate_interval]))', "{{device}} read"),
                              ('sum by(device) (rate(node_disk_written_bytes_total{device=~"sda|sdb|nvme0n1"}[$__rate_interval]))', "{{device}} write")], 12, 11, unit="Bps"),
    stat("ATA sector errors", [('homelab_disk_reallocated_sectors', "{{device}} reallocated"), ('homelab_disk_pending_sectors', "{{device}} pending"),
                               ('homelab_disk_uncorrectable_sectors', "{{device}} uncorrectable")], 0, 18, 12, 5,
         steps=thresholds((1, "red"))),
    stat("NVMe wear and media health", [('homelab_disk_nvme_percentage_used', "Wear %"), ('homelab_disk_nvme_available_spare', "Spare %"),
                                      ('homelab_disk_nvme_media_errors', "Media errors"), ('homelab_disk_nvme_critical_warning', "Critical warnings")],
         12, 18, 12, 5),
    stat("Last backup age", BACKUP_AGE, 0, 23, unit="s", steps=thresholds((90000, "yellow"), (129600, "red"))),
    stat("Last backup duration", 'homelab_backup_operation_duration_seconds{operation="backup"}', 6, 23, unit="s"),
    stat("Source data protected", 'homelab_backup_logical_bytes', 12, 23, unit="bytes"),
    stat("Restore verification", 'homelab_backup_operation_success{operation="verify"}', 18, 23, maps=JOB_HEALTH),
    stat("Backup operation results", 'homelab_backup_operation_success', 0, 27, 12, 5, legend="{{operation}}", maps=JOB_HEALTH,
         description="Maintenance status appears after the first weekly run."),
    stat("Recovery test duration", 'homelab_backup_operation_duration_seconds{operation="verify"}', 12, 27, 12, 5, unit="s"),
    text("Backup schedule", "Nightly at **02:30 UTC** · Weekly retention and data check on **Sunday 05:30 UTC** · "
         "Keep 7 daily, 4 weekly and 6 monthly snapshots.", 0, 32, h=3),
], "Filesystem capacity, drive health, and encrypted backup recovery status.", period="24h")

services = dashboard("services", [
    stat("Application and endpoint checks", SERVICE_STATES, 0, 0, 24, 8, maps=HEALTH,
         description="The public website is an authenticated endpoint; HTTP 401 is an expected reachability response."),
    trend("Service response time", SERVICE_LATENCY, 0, 8, 16, 8, unit="s"),
    stat("Prometheus scrape health", 'up', 16, 8, 8, 8, legend="{{job}} · {{instance}}", maps=HEALTH),
    bars("Success rate over the available 24-hour history", '100 * avg_over_time(probe_success{service!=""}[24h])', "{{service}}", 0, 16, 16, 8,
         unit="percent", steps=thresholds((95,"yellow"),(99,"green"),base="red"), maximum=100),
    stat("Metrics collector age", 'time() - homelab_metrics_generated_timestamp_seconds', 16, 16, 8, 4, unit="s",
         steps=thresholds((600, "yellow"), (1200, "red"))),
    stat("FFXIV loopback API", 'homelab_ffxiv_api_up', 16, 20, 8, 4, maps=HEALTH),
], "Named local and public endpoint checks with latency and historical availability.", period="24h")

ffxiv = dashboard("ffxiv", [
    stat("API health", 'homelab_ffxiv_api_up', 0, 0, maps=HEALTH),
    stat("Last market scan", 'homelab_ffxiv_job_success{task="market-scan"}', 6, 0, maps=JOB_HEALTH),
    stat("Database size", 'homelab_ffxiv_database_size_bytes', 12, 0, unit="bytes"),
    stat("Running stack services", 'sum(homelab_container_running{project="ffxiv-flip"})', 18, 0),
    stat("Last timer trigger age", 'time() - homelab_ffxiv_job_last_trigger_timestamp_seconds', 0, 4, 12, 5, legend="{{task}}", unit="s"),
    stat("Next scheduled job in", 'homelab_ffxiv_job_next_timestamp_seconds - time()', 12, 4, 12, 5, legend="{{task}}", unit="s"),
    trend("PostgreSQL database size", [('homelab_ffxiv_database_size_bytes', "Database")], 0, 9, unit="bytes"),
    trend("API response time", [('homelab_ffxiv_api_probe_duration_seconds', "Health endpoint")], 12, 9, unit="s"),
    trend("FFXIV container CPU", [('sum by(name) (rate(container_cpu_usage_seconds_total{name=~"ffxiv-flip.*"}[$__rate_interval])) * 100', "{{name}}")], 0, 16, unit="percent"),
    trend("FFXIV container memory", [('max by(name) (container_memory_working_set_bytes{name=~"ffxiv-flip.*"})', "{{name}}")], 12, 16, unit="bytes"),
    stat("Last scan duration", 'homelab_ffxiv_job_duration_seconds{task="market-scan"}', 0, 23, 8, 4, unit="s"),
    stat("Archive disk free", 'node_filesystem_avail_bytes{mountpoint="/mnt/hdd6"}', 8, 23, 8, 4, unit="bytes"),
    stat("Stack container states", 'homelab_container_running{project="ffxiv-flip"}', 16, 23, 8, 4, legend="{{container}}", maps=mapping("Stopped", "Running")),
], "Market scanner availability, scheduling, database growth and resource usage.", period="24h")

OUTPUT.mkdir(parents=True, exist_ok=True)
for key, data in zip(PAGES, (overview, host, containers, storage, services, ffxiv)):
    (OUTPUT / f"{key}.json").write_text(json.dumps(data, indent=2) + "\n")
