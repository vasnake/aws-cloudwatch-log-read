# machine generated

# aclorf — AWS CloudWatch Logs Read Facade

aclorf is a local, read-only Model Context Protocol (MCP) server for AI agents.
Each service instance lets agents read and search one developer-selected CloudWatch log group without giving them AWS credentials.
For example, an agent can investigate a failed Airflow task using logs from Amazon MWAA.

**Project status** — v0.0.1 is in development. Configuration loading, search models, the CloudWatch adapter, request tracing, error handling, and the `search_logs` MCP tool are available. HTTP startup is still pending. See [example.yaml](config/example.yaml) for a sample configuration. The [experiments](experiments/) run independently while the service is being built.

## Development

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
