#!/usr/bin/env python3
"""Connect the homelab Grafana alert rules to a privately supplied Discord webhook."""

import base64
import json
import os
from pathlib import Path
import stat
import subprocess
import urllib.error
import urllib.parse
import urllib.request


webhook_file = Path.home() / ".config/homelab-discord-webhook"
try:
    metadata = webhook_file.stat()
except FileNotFoundError:
    raise SystemExit(f"Create the private Discord webhook file first: {webhook_file}")
if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) & 0o077:
    raise SystemExit("The webhook file must belong to the current user and have mode 600.")
webhook = webhook_file.read_text().strip()
url = urllib.parse.urlsplit(webhook)
if (
    url.scheme != "https"
    or url.hostname not in ("discord.com", "discordapp.com")
    or not url.path.startswith("/api/webhooks/")
    or len(url.path.split("/")) < 5
    or url.username
    or url.password
):
    raise SystemExit("The supplied file does not contain a valid Discord webhook URL.")

container = json.loads(subprocess.check_output(["docker", "inspect", "grafana"], text=True))[0]
environment = dict(entry.split("=", 1) for entry in container["Config"].get("Env", []) if "=" in entry)
credentials = environment.get("GF_SECURITY_ADMIN_USER", "admin") + ":" + environment.get("GF_SECURITY_ADMIN_PASSWORD", "admin")
authorization = "Basic " + base64.b64encode(credentials.encode()).decode()


def api(method, path, body=None):
    request = urllib.request.Request(
        "http://127.0.0.1:3000" + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": authorization, "Content-Type": "application/json", "X-Disable-Provenance": "true"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read()
            return json.loads(data) if data else None
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Grafana returned HTTP {error.code} for {method} {path}.") from None


uid = "homelab-discord"
name = "Homelab Discord"
point = {
    "uid": uid,
    "name": name,
    "type": "discord",
    "settings": {"url": webhook, "use_discord_username": False},
    "disableResolveMessage": False,
}
points = api("GET", "/api/v1/provisioning/contact-points")
if any(p.get("uid") == uid for p in points):
    api("PUT", f"/api/v1/provisioning/contact-points/{uid}", point)
elif any(p.get("name") == name for p in points):
    raise SystemExit("A contact point with this name exists under a different UID.")
else:
    api("POST", "/api/v1/provisioning/contact-points", point)

policy = api("GET", "/api/v1/provisioning/policies")
routes = policy.get("routes", [])
managed_matcher = [["scope", "=", "homelab"]]
route = {
    "receiver": name,
    "object_matchers": managed_matcher,
    "group_by": ["alertname", "component"],
    "group_wait": "30s",
    "group_interval": "5m",
    "repeat_interval": "4h",
    "continue": False,
}
for index, existing in enumerate(routes):
    if existing.get("receiver") == name and existing.get("object_matchers") == managed_matcher:
        routes[index] = route
        break
else:
    routes.insert(0, route)
policy["routes"] = routes
api("PUT", "/api/v1/provisioning/policies", policy)
print("Grafana homelab alert rules are routed to the configured Discord contact point.")
