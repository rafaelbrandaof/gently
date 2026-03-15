# Exception-to-PR Automation Service

Python service that:

1. Queries **Loki** directly (or via **Grafana datasource proxy**) for exception logs.
2. Infers the owning service from log labels.
3. Maps that service to a GitHub repository.
4. Triggers a downstream Cursor automation endpoint with a generated prompt so another agent can analyze the error and open a PR.

## What this service provides

- Continuous polling daemon (`POLL_INTERVAL_SECONDS`)
- HTTP control API:
  - `GET /health`
  - `GET /summary`
  - `POST /run-once`
- Fingerprint-based dedupe window so the same exception is not sent repeatedly
- Stateful cursor checkpoint so each poll continues where the last one ended

## Repository layout

```text
exception_pr_service/
  automation.py      # polling cycle orchestration
  cli.py             # app entrypoint setup
  config.py          # env + service map config
  detector.py        # exception detection + fingerprinting
  http_api.py        # health/run-once API
  loki.py            # Loki/Grafana query client
  runner.py          # background poller + API server
  state.py           # dedupe + cursor state persistence
  trigger.py         # Cursor trigger payload + prompt generation
run_service.py       # executable launcher
service_map.example.json
tests/
```

## Quick start

### 1) Create a service map

```bash
cp service_map.example.json service_map.json
```

Edit `service_map.json` to match your service labels and GitHub repos.

### 2) Set environment

Use Loki direct mode:

```bash
export LOKI_BASE_URL="https://loki.example.com"
```

Or Grafana proxy mode:

```bash
export GRAFANA_BASE_URL="https://grafana.example.com"
export GRAFANA_DATASOURCE_UID="loki_uid_here"
export GRAFANA_API_TOKEN="grafana_api_token"
```

Optional Cursor trigger endpoint:

```bash
export CURSOR_AGENT_WEBHOOK_URL="https://your-automation-endpoint/trigger"
export CURSOR_AGENT_WEBHOOK_TOKEN="optional_token"
```

Recommended runtime env:

```bash
export SERVICE_MAP_PATH="service_map.json"
export DRY_RUN="true"
export POLL_INTERVAL_SECONDS="60"
export LOOKBACK_SECONDS="300"
export DEDUPE_WINDOW_SECONDS="3600"
export HTTP_HOST="0.0.0.0"
export HTTP_PORT="8080"
```

### 3) Run

```bash
python run_service.py
```

### 4) Trigger a manual cycle

```bash
curl -X POST http://localhost:8080/run-once
```

## Cursor trigger payload contract

When not in `DRY_RUN`, service POSTs JSON to `CURSOR_AGENT_WEBHOOK_URL`:

```json
{
  "service": "payments-api",
  "github_repo": "acme/payments-api",
  "default_branch": "main",
  "cursor_project_path": "/workspace/payments-api",
  "exception": {
    "service": "payments-api",
    "timestamp_ns": 1741980000000000000,
    "message": "Traceback ... ValueError: invalid amount",
    "stacktrace": ["Traceback ...", "ValueError: invalid amount"],
    "labels": {"service": "payments-api"},
    "fingerprint": "..."
  },
  "cursor_prompt": "Investigate and fix this production exception..."
}
```

Your downstream endpoint should start a Cursor/cloud automation run using `cursor_prompt`, targeting `github_repo`.

## Testing

```bash
python -m unittest discover -s tests
```