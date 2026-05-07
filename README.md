# SwiftDeploy

A declarative deployment tool where `manifest.yaml` is the single source of truth. The CLI generates all infrastructure config files from it, manages the container lifecycle, enforces policy gates before every deployment and promotion, and provides live observability and audit trails.

## Project Structure

```
swiftdeploy-stage4/
├── manifest.yaml                  ← the ONLY file you edit by hand
├── swiftdeploy                    ← the CLI tool
├── Dockerfile                     ← builds the API service image
├── app/
│   ├── main.py                    ← Flask API (stable / canary modes)
│   └── requirements.txt
├── templates/
│   ├── nginx.conf.j2              ← nginx config template
│   └── docker-compose.yml.j2     ← compose template
├── policies/
│   ├── infrastructure.rego        ← OPA policy: host resource checks
│   ├── canary.rego                ← OPA policy: canary safety checks
│   └── data.json                  ← policy thresholds
├── nginx.conf                     ← GENERATED — do not edit
├── docker-compose.yml             ← GENERATED — do not edit
├── history.jsonl                  ← written by swiftdeploy status
└── audit_report.md                ← written by swiftdeploy audit
```

## Prerequisites

| Tool | Version |
|------|---------|
| Docker | 24+ |
| Docker Compose plugin | v2 |
| Python | 3.9+ |

```bash
docker --version
docker compose version
python3 --version
```

Install Python dependencies for the CLI:

```bash
pip install pyyaml jinja2 requests
```

## Quick Start

```bash
# 1. Build the app image
docker build -t swift-deploy-1-node:latest .

# 2. Deploy the full stack
./swiftdeploy deploy

# 3. Verify it is running
curl http://localhost:8080/
curl http://localhost:8080/healthz
```

Visit `http://localhost:8080` to see the service running.

## Subcommand Walkthrough

### `init`

Reads `manifest.yaml` and renders `nginx.conf` and `docker-compose.yml` from the Jinja2 templates in `templates/`. Also ensures OPA will load all `.rego` files from the `policies/` directory when the stack starts.

```bash
./swiftdeploy init
```

```
✅ Generated docker-compose.yml
✅ Generated nginx.conf
```

The grader deletes all generated files and re-runs `init` to verify the stack can regenerate correctly.

### `validate`

Runs five pre-flight checks and exits with a non-zero code if any fail.

```bash
./swiftdeploy validate
```

```
✅ manifest.yaml valid
✅ Required fields OK
✅ Docker image exists
✅ Nginx port 8080 is free
✅ nginx.conf syntax valid
✅ All checks passed
```

| Check | What it verifies |
|-------|-----------------|
| 1 | `manifest.yaml` exists and parses as valid YAML |
| 2 | All required fields are present and non-empty |
| 3 | The Docker image referenced in the manifest exists locally |
| 4 | The nginx port is not already bound on the host |
| 5 | The generated `nginx.conf` passes `nginx -t` syntax check |

### `deploy`

Runs validate, then a pre-deploy policy check, then init, then starts the full stack and waits up to 60 seconds for health checks to pass.

```bash
./swiftdeploy deploy
```

```
🚀 Deploying...
✅ All checks passed

🔍 Pre-deploy policy checks...
   Host — disk free: 45.2GB | CPU load: 0.34 | mem free: 6.1GB
✅ Infrastructure policy passed: Infrastructure checks passed

✅ Generated docker-compose.yml
✅ Generated nginx.conf
⏳ Waiting for health check...
✅ Deployment healthy
```

The pre-deploy gate sends host disk, CPU, and memory stats to OPA. If the infrastructure policy fails, the deployment is blocked:

```
❌ Infrastructure policy FAILED: Deployment blocked: disk free 8.1GB is below required 10GB
❌ Deployment aborted — infrastructure policy violation
```

### `promote`

Switches the deployment mode between `stable` and `canary`. Runs a pre-promote policy check before making any changes.

```bash
./swiftdeploy promote canary
./swiftdeploy promote stable
```

```
🔁 Promoting to canary...

🔍 Pre-promote policy checks...
   Canary metrics — error rate: 0.00% | P99: 12.3ms
✅ Canary policy passed: Canary safety checks passed

✅ Generated docker-compose.yml
✅ Generated nginx.conf
✅ Canary active — uptime: 3s
```

What happens internally:
1. Scrapes `/metrics` and calculates current error rate and P99 latency
2. Sends those values to OPA for evaluation
3. If OPA approves, updates the `mode` field in `manifest.yaml`
4. Regenerates `docker-compose.yml` with the new `MODE` environment variable
5. Restarts only the `app` container — nginx and OPA stay up
6. Confirms the new mode is active by checking the `/healthz` response

If the canary is unhealthy, promotion is blocked:

```
❌ Canary policy FAILED: Promotion blocked: error rate 0.7850 exceeds allowed 0.0100
❌ Promotion aborted — canary policy violation
```

### `teardown`

Stops all containers and removes networks and volumes.

```bash
./swiftdeploy teardown           # stop and remove stack
./swiftdeploy teardown --clean   # also delete nginx.conf and docker-compose.yml
```

### `status`

Opens a live terminal dashboard that refreshes every 5 seconds. Scrapes `/metrics`, calculates real-time req/s and P99 latency, and queries OPA to display the current compliance state of both policy domains. Every scrape is appended to `history.jsonl`.

```bash
./swiftdeploy status
```

```
=== SwiftDeploy Status === 2026-05-06 14:32:18

  Mode:         canary
  Uptime:       847s
  Chaos:        error

  Throughput:   12.40 req/s
  P99 Latency:  204.3ms
  Error Rate:   78.50%
  Total Reqs:   4821

--- Policy Compliance ---
  Infrastructure: ✅ PASS — Infrastructure checks passed
  Canary Safety : ❌ FAIL — Promotion blocked: error rate 0.7850 exceeds allowed 0.0100

  Logged → history.jsonl | Next refresh in 5s...
```

Press `Ctrl+C` to exit.

### `audit`

Reads `history.jsonl` and generates `audit_report.md` — a GitHub Flavored Markdown report containing a timeline of mode changes and chaos injections, a table of every policy violation, and a summary.

```bash
./swiftdeploy audit
```

```
✅ Audit report generated: audit_report.md
   Records: 48 | Violations: 3 | Timeline events: 4
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Welcome message with mode, version, and timestamp |
| `GET` | `/healthz` | Liveness check returning status and process uptime |
| `POST` | `/chaos` | Inject failures — canary mode only |
| `GET` | `/metrics` | Prometheus-format metrics |

### `GET /`

```json
{
  "message": "Welcome to SwiftDeploy API",
  "mode": "stable",
  "version": "1.0.0",
  "timestamp": "2026-05-06 14:30:00"
}
```

### `GET /healthz`

```json
{
  "status": "ok",
  "uptime": 42
}
```

### `POST /chaos` (canary mode only)

```bash
# Slow every request by 3 seconds
curl -X POST http://localhost:8080/chaos \
  -H "Content-Type: application/json" \
  -d '{"mode": "slow", "duration": 3}'

# Return 500 on approximately 50% of requests
curl -X POST http://localhost:8080/chaos \
  -H "Content-Type: application/json" \
  -d '{"mode": "error", "rate": 0.5}'

# Clear all chaos state
curl -X POST http://localhost:8080/chaos \
  -H "Content-Type: application/json" \
  -d '{"mode": "recover"}'
```

### `GET /metrics`

Returns Prometheus text format with the following metrics:

| Metric | Type | Description |
|--------|------|-------------|
| `http_requests_total` | counter | Total requests, labelled by method, path, status_code |
| `http_request_duration_seconds` | histogram | Request latency with standard buckets |
| `app_uptime_seconds` | gauge | Seconds since application start |
| `app_mode` | gauge | 0 = stable, 1 = canary |
| `chaos_active` | gauge | 0 = none, 1 = slow, 2 = error |

## Policy Enforcement

All allow/deny decisions live in OPA. The CLI never makes these decisions itself — it sends data to OPA and surfaces the response.

### Infrastructure Policy

Evaluated before every deployment. The CLI sends current host stats to OPA.

| Check | Threshold |
|-------|-----------|
| Disk free | must be ≥ 10GB |
| CPU load | must be ≤ 2.0 |

### Canary Safety Policy

Evaluated before every promotion. The CLI scrapes `/metrics` and sends the calculated values to OPA.

| Check | Threshold |
|-------|-----------|
| Error rate | must be ≤ 1% |
| P99 latency | must be ≤ 500ms |

Thresholds are defined in `policies/data.json` and can be updated without changing the Rego policy files.

OPA is bound to `127.0.0.1:8181` — reachable by the CLI on the host, but not accessible through nginx and not exposed to external networks.

## Nginx

- Listens on the port defined in `nginx.port`
- Proxies all traffic to the `app` container — the app port is never published directly
- Sets `proxy_connect_timeout`, `proxy_send_timeout`, and `proxy_read_timeout` from `nginx.proxy_timeout`
- Returns JSON error bodies for 502, 503, and 504 with distinct messages per code
- Adds `X-Deployed-By: swiftdeploy` to every response
- Forwards `X-Mode` header from the upstream app
- Access log format: `$time_iso8601 | $status | ${request_time}s | $upstream_addr | $request`

## Security

- App container runs as a non-root user
- All Linux capabilities dropped via `cap_drop: ALL`
- App port uses `expose` not `ports` — only reachable through nginx
- OPA port bound to `127.0.0.1` only — not accessible externally
- Base image is `python:3.12-alpine` — minimal attack surface, well under 300MB

## manifest.yaml Reference

```yaml
services:
  image: swift-deploy-1-node:latest
  port: 3000
  mode: stable                    # stable | canary
  version: 1.0.0
  restart_policy: unless-stopped

nginx:
  image: nginx:latest
  port: 8080
  proxy_timeout: 5s

network:
  name: swiftdeploy-net
  driver_type: bridge
```

## Full Demo Walkthrough

```bash
# Build the image
docker build -t swift-deploy-1-node:latest .

# Deploy (triggers infrastructure policy check)
./swiftdeploy deploy

# Generate some traffic
for i in $(seq 1 50); do curl -s http://localhost:8080/ > /dev/null; done

# Open the live dashboard in a second terminal
./swiftdeploy status

# Promote to canary (triggers canary policy check)
./swiftdeploy promote canary

# Inject chaos
curl -X POST http://localhost:8080/chaos \
  -H "Content-Type: application/json" \
  -d '{"mode": "error", "rate": 0.8}'

# Watch the dashboard catch the policy violation
# Try to promote — OPA will block it
./swiftdeploy promote stable

# Recover and retry
curl -X POST http://localhost:8080/chaos \
  -H "Content-Type: application/json" \
  -d '{"mode": "recover"}'
./swiftdeploy promote stable

# Generate the audit report
./swiftdeploy audit

# Tear down everything
./swiftdeploy teardown --clean
```

## Troubleshooting

**Docker image not found**
```bash
docker build -t swift-deploy-1-node:latest .
```

**Port 8080 already in use**
```bash
# Find what is using it
lsof -i :8080
# Or change nginx.port in manifest.yaml and re-run init
```

**Stack unhealthy after deploy**
```bash
docker compose logs app
docker compose logs nginx
docker compose logs opa
```

**OPA policy not loading**
```bash
# Confirm the policies directory exists and contains .rego files
ls policies/
# Re-run init and redeploy
./swiftdeploy teardown
./swiftdeploy deploy
```

**Promotion blocked unexpectedly**
```bash
# Check current metrics and policy state
./swiftdeploy status
# If chaos is active, recover first
curl -X POST http://localhost:8080/chaos -d '{"mode": "recover"}'
```
