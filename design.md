# aclorf design

## Read-only facade

aclorf is a Model Context Protocol (MCP) server that acts as a read-only facade for AWS CloudWatch Logs. Agents discover and call its log-reading tools through an MCP client. The server uses the operator's AWS credentials to read from the configured log group and returns log lines to the agent. It exposes no credentials or operations to modify logs or manage log groups.

## One log group per instance

Each aclorf instance reads exactly one log group name from a configuration file at startup. That selection stays fixed for the lifetime of the instance. Requests cannot override it, and changing the configuration file takes effect only after a restart.

To serve multiple log groups at the same time, the operator can run a separate aclorf instance for each group on a different port.

## Technology stack

| Component | Role |
| --- | --- |
| Python 3.13 | Service runtime |
| uv | Python environment and dependency management |
| FastAPI | HTTP application and lifecycle |
| Uvicorn | ASGI server for FastAPI |
| FastMCP from the official MCP Python SDK | MCP protocol, tool discovery, and invocation |
| boto3 | AWS SDK for reading CloudWatch Logs |
| PyYAML | YAML parsing with `safe_load()` |
| Pydantic | Configuration validation, constraints, and defaults |

## Configuration

Keep application settings in YAML files under `config/`, with one file per instance. Use `pyproject.toml` for Python project metadata and dependencies.

Select the configuration file at startup with `--config`. For example, the planned command for an Airflow task log instance is

```bash
uv run aclorf --config config/airflow-task.yaml
```

At startup, parse the selected file with PyYAML's `safe_load()`. Use Pydantic to apply defaults and validate types and constraints before accepting requests.

### AWS profile and region

The `aws` section is optional. With no overrides, let boto3 discover credentials and region using the host environment and existing `~/.aws/` settings. Keep AWS credentials out of the YAML file.

Set either field independently or both together. For example, an instance can use the following overrides.

```yaml
aws:
  profile: development
  region: eu-central-1
```

Pass `aws.profile` as `profile_name` and `aws.region` as `region_name` to `boto3.Session`. Use `None` for omitted fields.

## Transport and deployment

Run aclorf independently of the agent. Serve MCP over Streamable HTTP at `/mcp`. The operator starts each instance with its own configuration and AWS credentials.

Choose the listening address to suit the deployment. Clients sharing the host network can use loopback. For a containerized client, the service can listen on the host's Docker bridge address. The address and port used in the [native Codex test](notes-v0.0.1.md#n012) are specific to that environment.

## Open questions

- How will each instance restrict access to authorized clients?
- What information will agents typically have when they begin investigating a failed task, and which tools will they need to find the relevant log lines?
