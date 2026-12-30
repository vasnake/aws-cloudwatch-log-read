# machine generated

# aclorf — AWS CloudWatch Logs Read Facade

aclorf is a local, read-only Model Context Protocol (MCP) server for AI agents.
Each service instance lets agents read and search one developer-selected CloudWatch log group without giving them AWS credentials.
For example, an agent can investigate a failed Airflow task using logs from Amazon MWAA.

**Project status** — v0.0.1 is in development. The local service passed [end-to-end verification](notes-v0.0.1.md#n017) with Codex and live CloudWatch logs.

## Run locally

From the repository root, copy [config/example.yaml](config/example.yaml) to `config/airflow-task.yaml` and set `cloudwatch.log_group` to the exact group name. The host needs uv, an AWS region, and credentials with `logs:FilterLogEvents` access. By default, boto3 uses its normal host configuration.

```bash
uv run python -m aclorf --config config/airflow-task.yaml
```

Connect to `http://127.0.0.1:8081/mcp` by default. Use the configured IP address in the client URL. For a containerized client, see [transport and deployment](design.md#transport-and-deployment). The service has no client authentication. Only bind to an address reachable by trusted clients. Press Ctrl+C to stop.

## Connect Codex

Run this in the environment where Codex runs, using the IP and port selected for aclorf.

```bash
codex mcp add aclorf --url http://127.0.0.1:8081/mcp
```

For Codex inside a Linux Compose container, use the host's address on the Compose bridge for both `server.host` and the URL. In the [tested setup](notes-v0.0.1.md#n011) this was `172.20.0.1`. The address can change when the network is recreated. Start a new Codex session and check that `search_logs` appears in the MCP tool list.

Ask Codex to search a recent interval within the group's retention window. For example, request the first five events containing `WARNING` in the last hour. The tool takes UTC `begin` and `end` timestamps ending in `Z`. To continue, repeat the query with `cursor` set to the returned `next_cursor`. Stop when it is null, even if an earlier page was empty. See the [tool reference](design.md#mcp-tool) for stream selectors and native filter patterns.

## Development

If the host and development container share the checkout, set a container-only environment path before running uv inside the container. This keeps the host's `.venv` intact.

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/aclorf/venv"
```

Run these commands from the repository root with uv installed. The project uses Python 3.13. The checks cover the application and automated tests and require no AWS credentials.

```bash
uv sync --locked
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest
```

## Documentation

- [Project intent](intent.md) describes the use case and access boundaries.
- [Design](design.md) covers the architecture, configuration, and `search_logs` interface.
- [Implementation plan](implementation-v0.0.1.md) tracks v0.0.1 tasks, dependencies, and acceptance criteria.
- [Task notes](notes-v0.0.1.md) record decisions, experiments, and follow-up ideas.
- [Changelog](CHANGELOG.md) tracks changes by release.
