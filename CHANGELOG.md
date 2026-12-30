# machine generated

# Changelog

## Unreleased

## 0.0.1 - 2026-12-30

### Added

- Manual `curl` and `jq` examples for tool discovery, log searches, pagination, and error handling.
- Codex connection instructions for local and Compose setups, verified against live CloudWatch logs with pagination.
- Runnable FastAPI and Uvicorn service with a Streamable HTTP MCP endpoint at `/mcp`, configuration-based startup, and shutdown cleanup.
- Read-only `search_logs` MCP tool with instance-specific page limits, structured results, and traceable errors.
- Console request logging, per-request trace IDs, and structured error responses with safe messages.
- Read-only CloudWatch adapter for one configured log group with native pagination and offline SDK tests.
- Search request validation, CloudWatch time and pattern conversions, and response pages with stream dictionaries.
- YAML configuration loading with validated, immutable settings and an example configuration.
- Python 3.13 project setup with locked uv dependencies, Ruff, ty, and a pytest import smoke test.
- Standalone experiments for MCP connectivity, CloudWatch Logs access, and search behavior.
- Project intent, service design, experiment results, and the v0.0.1 implementation plan.
