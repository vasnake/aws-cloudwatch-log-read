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

### Configuration fields

| Field | Required | Default |
| --- | --- | --- |
| `server.host` | No | `127.0.0.1` |
| `server.port` | No | `8081` |
| `aws.profile` | No | boto3 discovery |
| `aws.region` | No | boto3 discovery |
| `cloudwatch.log_group` | Yes | None |
| `limits.default_page_size` | No | 200 events |
| `limits.max_page_size` | No | 1,000 events |

Omit the entire `server` section to listen on `127.0.0.1:8081`. For the tested Docker setup, override the host with the bridge address and keep the default port.

```yaml
server:
  host: 172.20.0.1

cloudwatch:
  log_group: airflow-production-Task
```

### Page limits

Both event counts are configurable per instance. Require positive integers with `default_page_size <= max_page_size`. The defaults are equivalent to the following settings.

```yaml
limits:
  default_page_size: 200
  max_page_size: 1000
```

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

## Log queries

In v0.0.1, CloudWatch performs all stream and message filtering. aclorf does no local filtering.

Every query requires a UTC start and end time. Apply the range to each event's timestamp, independently of when CloudWatch ingested it. Search the configured group, optionally narrowing the streams. A query may specify a literal substring or a native CloudWatch filter pattern for event messages. Omit both to include all messages in the selected streams and time range.

Return one bounded page per call. Enforce a server-side maximum even when the caller omits a page size. Never return all pages automatically. An empty page can still have a continuation cursor. Only the absence of a cursor signals completion.

### Proposed MCP tool

Use one tool, `search_logs`, backed by [CloudWatch FilterLogEvents](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_FilterLogEvents.html).

| Input | Proposed behavior |
| --- | --- |
| `begin` | Required UTC timestamp, inclusive |
| `end` | Required UTC timestamp, exclusive and later than `begin` |
| `text` | Optional case-sensitive literal substring |
| `filter_pattern` | Optional native CloudWatch message filter, including supported regex. Mutually exclusive with `text`. |
| `stream` | Optional exact stream name |
| `stream_prefix` | Optional stream name prefix. Mutually exclusive with `stream`. |
| `page_size` | Defaults to `limits.default_page_size`. Reject values outside 1 through `limits.max_page_size`. |
| `cursor` | Omit on the first call. For subsequent calls, repeat the query with the returned cursor. |

Accept UTC timestamps ending in `Z` with up to millisecond precision. Convert the exclusive end to the last included millisecond for CloudWatch. Return events with their timestamp, stream name, and message, plus an opaque `next_cursor` when more results may exist.

#### Message matching

Use [CloudWatch filter patterns](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/FilterAndPatternSyntax.html) for both modes. Pass `filter_pattern` through unchanged. For `text`, generate a CloudWatch regex enclosed in percent signs, escaping literal metacharacters and delimiters. For example, `foo.bar` must match a literal period. CloudWatch regex supports ASCII hex escapes but excludes multibyte characters. If the literal cannot be represented safely or exceeds the pattern length limit after escaping, return a validation error explaining the limitation. Never silently broaden the search.

#### Stream selection

Map `stream` to a single entry in `logStreamNames` and `stream_prefix` to `logStreamNamePrefix`. A message filter can accompany either selector. For example, this MWAA stream identifies a single attempt.

```text
dag_id=compactions/run_id=scheduled__2026-12-28T17_15_00+00_00/task_id=compaction__tribe-messages-show__tg.check_partition_s3/attempt=1.log
```

Use `dag_id=compactions/` as the prefix for all runs of this DAG. The trailing slash prevents matches on longer DAG IDs. A task across runs requires matching inside the stream name because the run ID comes before the task ID. This query is outside the scope of v0.0.1.

#### Response limits

Cap both event count and serialized output size. If a response ends partway through an AWS page, preserve the position of the first unreturned event. Forwarding the AWS token alone would skip it.

## Open questions

- How will each instance restrict access to authorized clients?
- Which literal searches can safely use [CloudWatch filter patterns](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/FilterAndPatternSyntax.html) without missing matches?
- What serialized byte limit and oversized-event behavior should apply?

## Possible improvements

A future version could add `stream_contains` to find a task across runs. For example, CloudWatch could narrow the streams to `dag_id=compactions/`, then aclorf could match `tg.check_partition_s3/` within each returned stream name. Local filtering can produce sparse or empty pages, so preserve continuation cursors and bound the number of AWS requests per call.
