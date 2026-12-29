# aclorf — AWS CloudWatch Logs Read Facade

aclorf is a local, read-only Model Context Protocol (MCP) server for AI agents. Each instance lets agents read and search one developer-selected CloudWatch log group without giving them AWS credentials. For example, an agent can investigate a failed Airflow task using logs from Amazon MWAA.

**Project status** — v0.0.1 is in planning. The repository currently contains the design and [connectivity and search experiments](experiments/). The service is not yet implemented.

## Documentation

- [Project intent](intent.md) describes the use case and access boundaries.
- [Design](design.md) covers the architecture, configuration, and `search_logs` interface.
- [Implementation plan](implementation-v0.0.1.md) tracks v0.0.1 tasks, dependencies, and acceptance criteria.
- [Task notes](notes-v0.0.1.md) record decisions, experiments, and follow-up ideas.
- [Changelog](CHANGELOG.md) tracks changes by release.
