#!/usr/bin/env python3
"""Export only the read-only scanner fields needed for the n8n briefing."""

import argparse
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen


FLIP_FIELDS = (
    "rank", "item_name", "quality", "source_world", "source_region", "quantity",
    "purchase_cost_with_fees", "net_profit", "roi", "confidence",
)
RUN_FIELDS = ("id", "started_at", "completed_at", "status", "target_world")


def get_json(url):
    with urlopen(url, timeout=10) as response:
        return json.load(response)


def pick(values, keys):
    return {key: values.get(key) for key in keys}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--github-repo", required=True, help="owner/repository")
    parser.add_argument("--api-url", default="http://127.0.0.1:8010")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.github_repo):
        parser.error("--github-repo must be owner/repository")
    base = args.api_url.rstrip("/")
    feed = {"generated_at": datetime.now(timezone.utc).isoformat(),
            "github_repo": args.github_repo, "ffxiv": {}}
    try:
        health = get_json(f"{base}/healthz")
        latest_run = get_json(f"{base}/api/v1/runs/latest")
        latest_flips = get_json(f"{base}/api/v1/flips/latest?limit=5")
        feed["ffxiv"] = {
            "health": health.get("status"),
            "latest_run": pick(latest_run.get("run") or {}, RUN_FIELDS),
            "result": pick(latest_flips, ("run_id", "completed_at", "status", "publishable", "target_world")),
            "flips": [pick(flip, FLIP_FIELDS) for flip in latest_flips.get("flips", [])[:5]],
        }
    except (OSError, ValueError, TypeError, KeyError) as error:
        feed["ffxiv"] = {"health": "unavailable", "error": type(error).__name__}

    args.output.parent.mkdir(exist_ok=True, parents=True)
    fd, temporary = tempfile.mkstemp(prefix=".briefing-", dir=args.output.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(feed, stream, ensure_ascii=False)
            stream.write("\n")
            os.fchmod(stream.fileno(), 0o640)
        os.replace(temporary, args.output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


if __name__ == "__main__":
    main()
