# n8n automation

The private workflow editor uses a loopback-only Docker Compose service on port 5678 and an HTTPS Tailscale Serve route on a separate port. Configure the editor and webhook base URL in the private `.env` file. The shared PostgreSQL instance provides a dedicated `n8n` database and login role. The encryption key must be retained with the encrypted backups so restored credentials remain usable.

## Deploy and operate

- Copy `compose.yaml` into the live stack directory and populate `.env` from `.env.example` with the actual private settings and new random database password and encryption key. Restrict its permissions to the server owner.
- Create the dedicated database and role in the shared PostgreSQL cluster before starting n8n. Create the local `data/` and `feed/` directories with ownership matching the container user.
- Publish port 5678 through a private Tailscale HTTPS route, preserving other existing routes. No public webhook or DNS entry is required by these workflows.
- Run `export-briefing-feed.py --output /path/to/live/n8n/feed/briefing.json --github-repo owner/repository` regularly on the host. The generated JSON contains only the scanner and market fields used in the briefing. The container mounts the feed read-only.
- Import the workflow definitions from `workflows/` into n8n. The `Homelab Discord` webhook credential is a private n8n credential and is not included in the exported JSON. Create or assign it before publishing the workflows.
- The daily workflow runs at 11:00 Europe/Berlin time. Its manual trigger sends a message labeled as a test. It checks feed freshness, fetches public GitHub PR and CI information, and records successful scheduled delivery to avoid duplicate daily messages. The error workflow posts a short failure notification without including raw error or credential data.

The existing encrypted host backup covers the live stack directory and shared PostgreSQL logical export. After restoring, check both the database and the same encryption key before enabling scheduled workflows.

For updates, follow the repository's manual deployment approval procedure and verify the editor, workflow publishing, and Discord delivery after any n8n version changes.
