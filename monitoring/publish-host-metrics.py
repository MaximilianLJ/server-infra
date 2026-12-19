#!/usr/bin/env python3
"""Publish small host/application status metrics for node_exporter."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.request


HOME = Path.home()
TARGET = HOME / "srv/monitoring/node-exporter-textfile/homelab.prom"
USER_STATE = HOME / ".local/state/homelab-backup"
SYSTEM_STATE = Path("/var/lib/homelab-backup")


def command(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=12, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def label(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def metric(name, value, **labels):
    suffix = "{" + ",".join(f'{key}="{label(val)}"' for key, val in sorted(labels.items())) + "}" if labels else ""
    return f"{name}{suffix} {value}"


def latest_status(operation):
    statuses = []
    for directory in (USER_STATE, SYSTEM_STATE):
        try:
            data = json.loads((directory / f"{operation}-status.json").read_text())
            statuses.append(data)
        except (OSError, ValueError):
            continue
    return max(statuses, key=lambda status: status.get("finished_at", 0), default=None)


def timestamp(text):
    if not text or text in ("n/a", "0"):
        return None
    result = command("date", "-d", text, "+%s")
    return int(result) if result and result.isdigit() else None


def physical_disk(mountpoint):
    source = command("findmnt", "-rn", "-M", mountpoint, "-o", "SOURCE")
    if not source:
        return None
    topology = command("lsblk", "-srno", "NAME,TYPE", source)
    if topology:
        for row in topology.splitlines():
            parts = row.split()
            if len(parts) == 2 and parts[1] == "disk" and re.fullmatch(r"(?:sd[a-z]+|nvme\d+n\d+)", parts[0]):
                return parts[0]
    return None


def smart_metrics(mountpoint):
    device = physical_disk(mountpoint)
    labels = {"mountpoint": mountpoint, "device": device or "unavailable"}
    values = [metric("homelab_disk_mounted", int(device is not None), **labels)]
    if not device:
        return values
    device_path = "/dev/" + device
    is_nvme = device.startswith("nvme")
    device_type = "nvme" if is_nvme else "sat"
    capability = "SYS_ADMIN" if is_nvme else "SYS_RAWIO"
    name = f"homelab-smart-{device}-{os.getpid()}"
    args = [
        "docker", "run", "--rm", "--pull", "never", "--network", "none",
        "--read-only", "--security-opt", "no-new-privileges", "--user", "0:0",
        "--cap-drop", "ALL", "--cap-add", capability, "--device", f"{device_path}:{device_path}:r",
        "--name", name, "--entrypoint", "/usr/sbin/smartctl", "prometheuscommunity/smartctl-exporter:v0.14.0",
        "-j", "-i", "-H", "-A", "-d", device_type,
    ]
    if not is_nvme:
        args.extend(("-n", "standby"))
    try:
        result = subprocess.run(args + [device_path], capture_output=True, text=True, timeout=20)
        data = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        command("docker", "rm", "-f", name)
        data = {}
    except (OSError, ValueError):
        data = {}
    health = data.get("smart_status", {}).get("passed")
    sleeping = any("standby" in message.get("string", "").lower() or "sleep" in message.get("string", "").lower()
                   for message in data.get("smartctl", {}).get("messages", []))
    values.append(metric("homelab_disk_smart_available", int(isinstance(health, bool)), **labels))
    values.append(metric("homelab_disk_standby", int(sleeping), **labels))
    if isinstance(health, bool):
        values.append(metric("homelab_disk_smart_passed", int(health), **labels))
    model = data.get("model_name")
    if model:
        values.append(metric("homelab_disk_info", 1, **labels, model=model))
    temperature = data.get("temperature", {}).get("current")
    if isinstance(temperature, (int, float)):
        values.append(metric("homelab_disk_temperature_celsius", temperature, **labels))
    hours = data.get("power_on_time", {}).get("hours")
    if isinstance(hours, int):
        values.append(metric("homelab_disk_power_on_hours", hours, **labels))
    attributes = {5: "reallocated_sectors", 197: "pending_sectors", 198: "uncorrectable_sectors", 199: "interface_crc_errors"}
    for row in data.get("ata_smart_attributes", {}).get("table", []):
        attr = attributes.get(row.get("id"))
        raw = row.get("raw", {}).get("value")
        if attr and isinstance(raw, int):
            values.append(metric(f"homelab_disk_{attr}", raw, **labels))
    for key in ("percentage_used", "available_spare", "media_errors", "critical_warning", "unsafe_shutdowns"):
        raw = data.get("nvme_smart_health_information_log", {}).get(key)
        if isinstance(raw, int):
            values.append(metric(f"homelab_disk_nvme_{key}", raw, **labels))
    return values


metrics = [metric("homelab_metrics_generated_timestamp_seconds", int(time.time()))]

try:
    routes = json.loads(command("ip", "-j", "route", "show", "default") or "[]")
    interface = routes[0]["dev"]
    counters = Path("/sys/class/net") / interface / "statistics"
    for direction, filename in (("receive", "rx_bytes"), ("transmit", "tx_bytes")):
        value = int((counters / filename).read_text().strip())
        metrics.append(metric(f"homelab_network_{direction}_bytes_total", value, device=interface))
except (IndexError, KeyError, OSError, ValueError):
    pass

for operation in ("backup", "verify", "maintenance"):
    status = latest_status(operation)
    if not status:
        continue
    success = int(status["result"] == "success")
    metrics.extend([
        metric("homelab_backup_operation_success", success, operation=operation),
        metric("homelab_backup_operation_finished_timestamp_seconds", status["finished_at"], operation=operation),
        metric("homelab_backup_operation_duration_seconds", status["duration_seconds"], operation=operation),
    ])
    last_success = status.get("last_success_at") or (status["finished_at"] if success else None)
    if last_success:
        metrics.append(metric("homelab_backup_last_success_timestamp_seconds", last_success, operation=operation))
    if operation == "backup" and "total_bytes_processed" in status:
        metrics.append(metric("homelab_backup_logical_bytes", status["total_bytes_processed"]))

for job, service, timer in (
    ("market-scan", "ffxiv-flip-scan.service", "ffxiv-flip-scan.timer"),
    ("listing-archive", "ffxiv-flip-archive-listings.service", "ffxiv-flip-archive-listings.timer"),
):
    result = command("systemctl", "show", service, "--property=Result", "--value")
    last = timestamp(command("systemctl", "show", service, "--property=ExecMainExitTimestamp", "--value"))
    if last:
        metrics.append(metric("homelab_ffxiv_job_finished_timestamp_seconds", last, task=job))
        if result is not None:
            metrics.append(metric("homelab_ffxiv_job_success", int(result == "success"), task=job))
        started = timestamp(command("systemctl", "show", service, "--property=ExecMainStartTimestamp", "--value"))
        if started and last >= started:
            metrics.append(metric("homelab_ffxiv_job_duration_seconds", last - started, task=job))
    last_trigger = timestamp(command("systemctl", "show", timer, "--property=LastTriggerUSec", "--value"))
    if last_trigger:
        metrics.append(metric("homelab_ffxiv_job_last_trigger_timestamp_seconds", last_trigger, task=job))
    next_run = timestamp(command("systemctl", "show", timer, "--property=NextElapseUSecRealtime", "--value"))
    if next_run:
        metrics.append(metric("homelab_ffxiv_job_next_timestamp_seconds", next_run, task=job))

size = command("docker", "exec", "ffxiv-flip-postgres-1", "sh", "-c",
               'psql -X -w -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" '
               '-Atqc "SELECT pg_database_size(current_database());"')
if size and size.isdigit():
    metrics.append(metric("homelab_ffxiv_database_size_bytes", int(size)))

try:
    started = time.monotonic()
    with urllib.request.urlopen("http://127.0.0.1:8010/healthz", timeout=5) as response:
        metrics.append(metric("homelab_ffxiv_api_up", int(response.status == 200)))
        metrics.append(metric("homelab_ffxiv_api_probe_duration_seconds", time.monotonic() - started))
except OSError:
    metrics.append(metric("homelab_ffxiv_api_up", 0))

containers = command("docker", "ps", "-a", "--format", '{{.Names}}\t{{.State}}\t{{.Label "com.docker.compose.project"}}')
if containers:
    for row in containers.splitlines():
        parts = row.split("\t", 2)
        if len(parts) == 3 and parts[2]:
            name, state, project = parts
            metrics.append(metric("homelab_container_running", int(state == "running"), container=name, project=project))

for mountpoint in ("/", "/mnt/hdd1", "/mnt/hdd6"):
    metrics.extend(smart_metrics(mountpoint))

TARGET.parent.mkdir(parents=True, exist_ok=True)
with tempfile.NamedTemporaryFile(mode="w", dir=TARGET.parent, prefix=".homelab-", delete=False) as file:
    file.write("\n".join(metrics) + "\n")
    temporary = file.name
os.chmod(temporary, 0o644)
os.replace(temporary, TARGET)
