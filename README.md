# server-infra

This repository contains documentation and sanitized infrastructure definitions for my home lab Docker stacks.

Runtime Docker deployments and persisted service state live outside this repository in `~/srv/`. The files here are templates, notes, and safe examples that can be used to rebuild or document the server without publishing runtime secrets or data.

## Services

Current documented stacks:

- `adguard/` — AdGuard Home DNS/ad-blocking stack.
- `dockge/` — Dockge Docker Compose stack manager.
- `ffxiv-flip/` — FFXIV market-analysis scanner, worker, API, and PostgreSQL stack.
- `homeassistant/` — Home Assistant automation stack.
- `monitoring/` — Prometheus, Grafana, node-exporter, cAdvisor, blackbox exporter, curated dashboards, alert rules and host/SMART monitoring.
- `n8n/` — Private automation editor, daily FFXIV/GitHub Discord briefing and automatic workflow failure notifications.
- `paperless/` — Paperless-ngx document capture and archiving stack.
- `postgres/` — PostgreSQL service definitions for local persistence.
- `shikaare-site/` — Personal website deployment configuration with Caddy.
- `uptime-kuma/` — Uptime Kuma monitoring stack.
- `backup/` — Restic backup installation, scheduled services and recovery verification.

## Scope

This repository is intended to track:

- Docker Compose templates
- deployment notes
- reverse proxy examples
- sanitized environment examples
- sanitized secrets examples
- monitoring example configs

This repository should not track:

- runtime databases
- real `.env` files
- real passwords or API keys
- private host paths beyond examples
- persisted application state from `~/srv/`

## Runtime layout

The live server currently uses `~/srv/` as the runtime root for stacks. New or changed runtime stacks should be sanitized into this repository after they are stable enough to document.

The `ffxiv-flip/` template assumes the application checkout remains in the runtime directory. This repository stores the infrastructure contract and safe configuration examples; it does not copy the application source, market cache, reports, models, logs, or database volume.

## Dependency updates

Renovate checks the Compose image references and pinned backup and monitoring tool images. Regular updates are proposed on Mondays in the Europe/Berlin time zone. Related service images are grouped, with databases and major version changes reviewed individually. Supported vulnerability alerts can appear sooner. Docker image digests retain the exact image identity even for rolling tags.

The repository is a reference for manual deployments. Renovate PRs require review and merging does not change the live server. Before approving a deployment, compare the affected image and release notes with the running version, check the last successful backup, validate the revised live Compose file, and record the current image digest for recovery. Deploy only the approved affected stack and verify its health and dependencies afterward. Database major upgrades require a separate migration and restore plan.

## Restore concept

To rebuild a stack from this repository:

1. Copy the relevant service folder to the server.
2. Create real `.env` or secrets files from the provided examples.
3. Adjust placeholder values such as domains, host IPs, usernames, passwords, and paths.
4. Restore persisted data from backups.
5. Start the service with Docker Compose.

## Sanitization notice

This repository contains sanitized infrastructure templates only.
Real secrets, domains, IP addresses, tunnel IDs, hostnames, backup paths, databases, and runtime state are intentionally excluded.
