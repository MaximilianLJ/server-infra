# FFXIV Flip

Sanitized deployment templates for the FFXIV cross-region gil-analysis service.
The application checkout stays in the runtime directory; this folder documents
the Compose contract and safe configuration starting points.

## Components

- `postgres` stores scan history, queue records, and trade-event data.
- `scanner` runs a one-shot market scan and writes reports and logs.
- `worker` processes queued API scan and comparison work.
- `api` serves read-only results and binds to loopback on port `8010` by default.

The stack uses public Universalis and XIVAPI endpoints. It is an analysis tool,
not a game bot, and does not place orders or automate the game client.

## First deployment

Run these commands from the FFXIV application checkout after placing the
sanitized `compose.yaml`, `.env`, and `config.toml` beside the application:

```bash
docker network create ffxiv-flip-internal
cp .env.example .env
cp config.toml.example config.toml
# Edit .env and config.toml; use a real password and an existing archive path.
docker compose build
docker compose run --rm scanner scan
docker compose up -d api worker
```

The external network is shared with the Caddy stack. The `api` service is
available to Caddy as `api:8000` on that network, while its host binding stays
on loopback. If the archive is not used, remove the worker archive bind mount
and its `FFXIV_ARCHIVE_DIR` requirement from the runtime copy.

## Configuration

- Copy `.env.example` to `.env`; never commit the runtime file.
- Copy `config.toml.example` to `config.toml` and tune the target world,
  thresholds, retention, and report paths for the operator.
- Keep database credentials in `.env`. The TOML URL is an example only and
  must use the same credentials as Compose.
- Start with `FFXIV_GIL_DISCORD_NOTIFICATIONS_ENABLED=false`; add the webhook
  only when outbound notifications are wanted.

## Operations

```bash
docker compose ps
docker compose logs -f api worker
docker compose run --rm scanner scan
docker compose down
```

The scanner writes reports, logs, cache, and optional model artifacts into the
bind-mounted directories. PostgreSQL data lives in the named `postgres_data`
volume and should be backed up independently of this repository.

## Caddy integration

The `shikaare-site` template joins `ffxiv-flip-internal` and its Caddy example
routes `/api/*` and `/healthz` to `api:8000`. Copy
`shikaare-site/.env.example`, provide the two checklist client tokens if those
clients are enabled, and create the shared Docker network before starting
either stack.

## Source of truth

The application source, Dockerfile, tests, reports, caches, logs, models, and
runtime database remain outside `server-infra`. Keep this repository limited to
sanitized infrastructure and examples.
