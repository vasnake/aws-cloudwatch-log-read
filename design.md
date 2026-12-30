# machine generated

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
| Ruff | Formatting and linting |
| ty | Static type checking |

## Development and startup

Run aclorf directly from the repository root. Keep the application in `aclorf/` with `__main__.py` as its startup module. Use uv to manage dependencies. v0.0.1 needs no build backend or installed console command.

## Project structure and boundaries

Keep the application modules together in `aclorf/`. Use `__init__.py` as a package marker. Importing the package should have no side effects.

| Module | Responsibility |
| --- | --- |
| `__main__.py` | Read startup arguments, load settings, create dependencies, and start the service |
| `config.py` | Read YAML and validate settings with Pydantic |
| `server.py` | Configure Uvicorn, create the FastAPI app, and mount and manage the MCP application |
| `tools.py` | Register `search_logs` with FastMCP, call the supplied search function, and translate results and failures into MCP responses |
| `cloudwatch.py` | Build CloudWatch queries, call the supplied boto3 client, and convert AWS pages into application results |
| `models.py` | Define request and response data independently of HTTP and MCP |
| `errors.py` | Define application errors and map failures to stable codes and safe messages |
| `observability.py` | Configure console logging, manage request traces, and report timing and failures |

### HTTP and MCP

Uvicorn accepts connections. FastAPI hosts the application and manages its lifetime. FastMCP supplies the Streamable HTTP endpoint and handles MCP initialization, discovery, and tool calls. Follow the [connectivity experiment](experiments/connectivity.py) by mounting the SDK application once and running its session manager within the FastAPI lifespan. The public endpoint is `/mcp`.

Keep HTTP routing out of `tools.py` and tool behavior out of `server.py`. Pass a search function to the tool registration code so tests can substitute a fake. The CloudWatch adapter receives the configured group and client at startup and has no dependency on FastAPI or MCP.

### Implementation principles

Prefer small, typed functions with explicit inputs and return values. Keep transformations such as time conversion, literal escaping, and stream dictionary construction pure. Isolate file access, AWS calls, logging, and server startup from those transformations. Keep request state local and avoid mutable global clients or settings.

Keep dependency and tool configuration in `pyproject.toml`, locked dependencies in `uv.lock`, and the Python version in `.python-version`. Track `config/example.yaml` and exclude local configuration files from Git.

## Testing

Keep automated tests in `tests/` and run them with pytest. Use pytest-asyncio for asynchronous tests and pytest-cov for coverage reporting. Use botocore Stubber to simulate CloudWatch responses and errors so the suite runs without AWS credentials or network access.

Group tests by responsibility in `test_config.py`, `test_cloudwatch.py`, `test_tools.py`, and `test_server.py`. Share fixtures through `conftest.py`. Test pure functions directly, tool behavior with a fake search function, and the mounted endpoint through MCP initialization, discovery, and a tool call.

Keep manual integration experiments in `experiments/`. Run them separately when verifying a particular host, MCP client, or live AWS environment.

## Configuration

Keep application settings in YAML files under `config/`, with one file per instance. Use `pyproject.toml` for Python project metadata and dependencies.

Select the configuration file at startup with `--config`. For example, the planned command for an Airflow task log instance is

```bash
uv run python -m aclorf --config config/airflow-task.yaml
```

At startup, parse the selected file with PyYAML's `safe_load()`. Use Pydantic to apply defaults and validate types and constraints before accepting requests.

Treat settings as an immutable snapshot. Reject unknown keys and require native YAML integers for ports and page sizes. Use ports 1 through 65535 and uppercase log levels (`DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`).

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
| `logging.level` | No | `INFO` |

Omit the entire `server` section to listen on `127.0.0.1:8081`. For the tested Docker setup, override the host with the bridge address and keep the default port.

```yaml
server:
  host: 172.20.0.1

cloudwatch:
  log_group: airflow-production-Task
```

### Page limits

Both event counts are configurable per instance. Require positive integers with `default_page_size <= max_page_size <= 10000` to fit the [FilterLogEvents request limit](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_FilterLogEvents.html). The defaults are equivalent to the following settings.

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
  region: us-east-1
```

Pass `aws.profile` as `profile_name` and `aws.region` as `region_name` to `boto3.Session`. Use `None` for omitted fields.

## Transport and deployment

Run aclorf independently of the agent. Serve MCP over Streamable HTTP at `/mcp`. The operator starts each instance with its own configuration and AWS credentials.

Choose the listening address to suit the deployment. Clients sharing the host network can use loopback. For a containerized client, the service can listen on the host's Docker bridge address. The address and port used in the [native Codex test](notes-v0.0.1.md#n012) are specific to that environment.

## Security

aclorf v0.0.1 is a local tool for a developer who controls the machine and trusts the clients that can reach the listener. It does not authenticate MCP clients. Any client with network access to the endpoint can request logs, including other containers that can reach a Docker bridge listener.

Bind only to the configured IP address and port, defaulting to `127.0.0.1:8081`. Reject wildcard addresses such as `0.0.0.0` and `::`. If binding fails, stop startup without trying another address or port.

Expose only the read-only `search_logs` tool. Use `FilterLogEvents` with the log group selected at startup. Clients cannot select another group, supply AWS credentials, or invoke write or management operations.

## Log queries

In v0.0.1, CloudWatch performs all stream and message filtering. aclorf does no local filtering.

Every query requires a UTC start and end time. Apply the range to each event's timestamp, independently of when CloudWatch ingested it. Search the configured group, optionally narrowing the streams. A query may specify a literal substring or a native CloudWatch filter pattern for event messages. Omit both to include all messages in the selected streams and time range.

Return one bounded page per call. Enforce a server-side maximum even when the caller omits a page size. Never return all pages automatically. An empty page can still have a continuation cursor. Pagination ends when `next_cursor` is `null`.

### MCP tool

Use one tool, `search_logs`, backed by [CloudWatch FilterLogEvents](https://docs.aws.amazon.com/AmazonCloudWatchLogs/latest/APIReference/API_FilterLogEvents.html).

| Input | Behavior |
| --- | --- |
| `begin` | Required UTC timestamp, inclusive |
| `end` | Required UTC timestamp, exclusive and later than `begin` |
| `text` | Optional case-sensitive literal substring |
| `filter_pattern` | Optional native CloudWatch message filter, including supported regex. Mutually exclusive with `text`. |
| `stream` | Optional exact stream name |
| `stream_prefix` | Optional stream name prefix. Mutually exclusive with `stream`. |
| `page_size` | Defaults to `limits.default_page_size`. Reject values outside 1 through `limits.max_page_size`. |
| `cursor` | Omit on the first call. For subsequent calls, repeat the query with the returned cursor. |

The FastMCP tool starts tracing before validating raw arguments with `SearchRequest`. It runs the synchronous search in a worker thread. MCP clients receive structured JSON and equivalent text content. Tool failures set `isError` to true.

Accept UTC timestamps ending in `Z` with up to millisecond precision. Convert the exclusive end to the last included millisecond for CloudWatch.

#### Message matching

Use [CloudWatch filter patterns](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/FilterAndPatternSyntax.html) for both modes. Pass `filter_pattern` through unchanged.

For `text`, use the encoding from the [live search experiment](notes-v0.0.1.md#n015). Keep ASCII letters and digits, encode every other ASCII character as `\xHH`, and wrap the result in percent signs. For example, `foo.bar` becomes `%foo\x2Ebar%`. Reject empty or non-ASCII text and patterns longer than 1,024 characters after encoding, including the delimiters. Explain the limitation in the validation error.

#### Stream selection

Map `stream` to a single entry in `logStreamNames` and `stream_prefix` to `logStreamNamePrefix`. A message filter can accompany either selector. For example, this MWAA stream identifies a single attempt.

```text
dag_id=compactions/run_id=scheduled__2026-12-28T17_15_00+00_00/task_id=compaction__tribe-messages-show__tg.check_partition_s3/attempt=1.log
```

Use `dag_id=compactions/` as the prefix for all runs of this DAG. The trailing slash prevents matches on longer DAG IDs. A task across runs requires matching inside the stream name because the run ID comes before the task ID. This query is outside the scope of v0.0.1.

#### Response format

**MCP payload duplication.** aclorf sends the same result in `structuredContent` and as serialized JSON in a `content` text block. This follows the [MCP compatibility recommendation](https://modelcontextprotocol.io/specification/2025-11-25/server/tools#structured-content) for clients that read only text. Large log pages can roughly double in size on the wire. We accept this overhead for local use in v0.0.1.

The effect on model context depends on the client. For successful calls, [Codex CLI 0.180.0](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/protocol/src/models.rs#L2392-L2449) can prefer the structured result or discard equivalent JSON fallback text. Other clients may pass both copies to the model. Check client behavior before increasing page sizes.

Each successful `search_logs` call returns a self-contained JSON page with three fields.

```json
{
  "streams": {
    "1": "dag_id=cold_games_recommendation/run_id=scheduled__2026-12-28T17_15_00+00_00/task_id=watch_step_cold_games_recommendation/attempt=1.log"
  },
  "events": [
    {
      "timestamp": "2026-12-28T18:31:47.671Z",
      "stream": 1,
      "message": "[2026-12-28T18:31:47.671+0000] {baseoperator.py:416} WARNING - EmrStepSensor.execute cannot be called outside TaskInstance!"
    },
    {
      "timestamp": "2026-12-28T18:31:47.693Z",
      "stream": 1,
      "message": "[2026-12-28T18:31:47.693+0000] {base.py:84} INFO - Retrieving connection 'aws_default'"
    }
  ],
  "next_cursor": null
}
```

- `streams` maps each page-local ID to a full stream name. List each distinct stream once. JSON object keys are strings, so an event with integer `stream` value `1` refers to `streams["1"]`. IDs may change between pages.
- `events` preserves CloudWatch order. Format the event timestamp in ISO 8601 UTC with millisecond precision. Preserve message text verbatim, including embedded timestamps, whitespace, and line breaks. Omit ingestion times, event IDs, and echoed query parameters.
- `next_cursor` is an opaque string when more results may exist and `null` at completion. Empty pages use `streams: {}` and `events: []` and still include `next_cursor`.

#### Response limits

In v0.0.1, pass the effective event count as the CloudWatch `limit` and return one complete AWS page per call. CloudWatch applies its native page limits. aclorf adds no byte limit and preserves each message in full.

Return the AWS `nextToken` unchanged as `next_cursor`, or `null` when absent. On continuation, pass `cursor` back as `nextToken`. This requires no server-side pagination state.

## AWS requests and rate limiting

In v0.0.1, aclorf uses boto3's timeout and retry behavior without overriding the host's SDK settings. It applies no application-level rate limit.

## Logging and request tracing

Use Python's standard `logging` module and write to the console. At `INFO`, log startup, the listening address and port, the configured log group, and shutdown.

Generate a fresh UUIDv4 as `trace_id` for each incoming MCP request before validation. Include it in every aclorf log entry for that request, including validation failures and AWS errors. Keep the ID scoped to the request so concurrent requests stay distinguishable. Each page request gets its own ID.

At `INFO`, summarize each successful `search_logs` call with the tool name, event count, and elapsed milliseconds. For failed calls, record the error category and elapsed time with the same trace ID.

At `DEBUG`, log the supplied tool parameters, including time bounds, stream selectors, search text or filter pattern, and page size. Escape control characters to keep each record on one line. Log only the presence of a cursor. Search terms may contain sensitive text, so enable DEBUG only when appropriate for the console destination.

For `INTERNAL_ERROR`, include the exception type and traceback locations in a DEBUG record with the same trace ID. Omit exception messages, chained exceptions, source lines, and local variables.

Never log AWS credentials or retrieved event contents. Keep SDK wire logging disabled even when aclorf runs at `DEBUG`.

## Tool errors

When `search_logs` fails, return an `error` object with a machine-readable `code`, a concise `message`, and the same `trace_id` recorded in the request logs. Successful responses omit the trace ID.

```json
{
  "error": {
    "code": "AWS_ACCESS_DENIED",
    "message": "Access denied to the configured log group.",
    "trace_id": "7f3a9c12-8d41-4e27-a612-39d5f081263b"
  }
}
```

## Possible improvements

Evaluate CloudWatch quoted phrases as an alternative way to implement literal substring searches with `text`. Check whether they support Unicode and longer inputs while preserving literal matching for embedded quotes and backslashes. See the [initial comparison](notes-v0.0.1.md#n016).

If deployment becomes necessary, prefer Docker. If an installable Python package becomes useful, consider `uv_build`.

Custom timeout settings, retry policies, and application-level rate limiting are low priorities for future versions.

Revisit a configurable response byte limit if large messages consume too much agent context. Before introducing one, decide how to resume within an AWS page without skipping events and how to handle a single event larger than the limit.

A future version could add `stream_contains` to find a task across runs. For example, CloudWatch could narrow the streams to `dag_id=compactions/`, then aclorf could match `tg.check_partition_s3/` within each returned stream name. Local filtering can produce sparse or empty pages, so preserve continuation cursors and bound the number of AWS requests per call.
