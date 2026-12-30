# machine generated

# aclorf v0.0.1 implementation plan

Deliver one read-only `search_logs` tool over MCP Streamable HTTP. The [design](design.md) defines the service contract. The [task notes](notes-v0.0.1.md) record the experiments behind it.

Keep task IDs stable when editing or reordering the plan. Update the status table as work progresses. Mark a task done when its acceptance criteria pass and record the verification in its section. Include automated tests with each behavior change.

| ID | Task | Depends on | Status |
| --- | --- | --- | --- |
| [I001](#i001) | Project setup | — | Done |
| [I002](#i002) | Configuration | I001 | Done |
| [I003](#i003) | Query and response models | I002 | Done |
| [I004](#i004) | CloudWatch access | I003 | Done |
| [I005](#i005) | Logging and errors | I002 | Done |
| [I006](#i006) | MCP tool | I003, I005 | Done |
| [I007](#i007) | Server and startup | I004, I006 | Done |
| [I008](#i008) | End-to-end verification and documentation | I007 | Done |

<a id="i001"></a>
## I001 — Project setup

- [x] Create the [repository layout](design.md#project-structure-and-boundaries) for Python 3.13 with uv, a lockfile, and no build backend.
- [x] Verify a clean checkout supports `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, and `uv run ty check`.
- [x] Run an import smoke test with pytest. Importing aclorf must leave the network and AWS credentials untouched.

Verified in a fresh copy using Python 3.13.16. Locked sync, Ruff lint and format checks, ty, and pytest passed. The smoke test imports aclorf in a separate interpreter with temporary AWS paths and guards against network and credential file access.

<a id="i002"></a>
## I002 — Configuration

- [x] Load YAML with PyYAML and validate the [configuration fields](design.md#configuration-fields) with Pydantic. Track a working `config/example.yaml` with a placeholder log group.
- [x] Test defaults, independent AWS profile and region overrides, malformed files, missing or blank log groups, wildcard addresses, invalid ports, and inconsistent page limits.
- [x] Verify the instance keeps its startup settings when the file changes.

Verified with pytest, Ruff, and ty. Tests cover the example, defaults, overrides, validation failures, and immutable snapshots after a file change. Server startup integration belongs to I007.

<a id="i003"></a>
## I003 — Query and response models

- [x] Validate UTC timestamps, exclusive end, event limits, and mutually exclusive message and stream selectors. Reject any request to override the log group.
- [x] Test pure conversions for millisecond bounds, literal ASCII escaping, pattern length after escaping, native filters, and unsupported input. Use the [search experiment](notes-v0.0.1.md#n015) as a source of cases.
- [x] Construct [self-contained pages](design.md#response-format) preserving event order, millisecond timestamps, verbatim messages, and a page-local stream dictionary.

Verified offline with Ruff, ty, and pytest. The 62-test suite passed, including millisecond boundary cases, configured page sizes, escaped pattern limits, stream ID reuse, and empty pages with cursors.

<a id="i004"></a>
## I004 — CloudWatch access

- [x] Inject a boto3 Logs client and the fixed group. Use Stubber to verify the exact `FilterLogEvents` parameters for unfiltered, literal, native pattern, exact stream, and prefix searches.
- [x] Return one AWS page per call. Test unchanged continuation tokens, empty pages with tokens, final pages, and oversized messages without truncation.
- [x] Verify SDK failures reach the error handling boundary without exposing credentials or event contents. Run these tests offline.

Verified with Ruff, ty, and 72 passing tests with outbound Python socket connections blocked. Stubber checked exact parameters, continuation from an empty page, a 100,000-character payload, and access denial. A simulated connection failure also reached the error boundary. Live integration remains in I008.

<a id="i005"></a>
## I005 — Logging and errors

- [x] Implement [console logging and tracing](design.md#logging-and-request-tracing) and stable [tool errors](design.md#tool-errors). Test validation failures, denied access, and unexpected failures.
- [x] Verify concurrent requests have distinct trace IDs. Match each error ID to its logs and omit IDs from successful responses.
- [x] Check INFO summaries and DEBUG parameters. Verify logs exclude credentials, raw cursors, and retrieved event contents.

Verified with Ruff, ty, and 86 passing tests with warnings treated as errors. Tests cover concurrent validation failures, trace cleanup, log levels, sensitive fields, and error mapping. I006 will exercise the request scope through the MCP SDK.

<a id="i006"></a>
## I006 — MCP tool

- [x] Register only `search_logs` with FastMCP. Inject a fake search function to test the tool independently of AWS.
- [x] Verify MCP discovery, input validation, successful pages, and structured failures through the SDK. Check that invalid queries never reach the search function.
- [x] Verify each request receives its trace ID before validation, including a request missing a required timestamp.

Verified with Ruff, ty, and 96 tests with outbound Python socket connections blocked. Ten in-memory SDK cases covered discovery, pagination, strict argument validation, trace IDs, and structured failures. The HTTP endpoint remains in I007.

<a id="i007"></a>
## I007 — Server and startup

- [x] Wire configuration, logging, boto3, FastMCP, FastAPI, and Uvicorn through `python -m aclorf --config PATH`. Keep synchronous AWS calls off the async event loop.
- [x] Test startup, shutdown, and binding failure. Listen only on the configured IP and port with no fallback.
- [x] Use an offline MCP client and stubbed AWS calls to verify initialization, discovery, search, pagination, and error handling through the mounted `/mcp` endpoint.

Verified with 104 passing tests, including a Streamable HTTP client against the mounted application and a stubbed Logs client. A separate loopback smoke test confirmed discovery, validation errors, occupied-port failure, and graceful shutdown. No live AWS requests were made.

<a id="i008"></a>
## I008 — End-to-end verification and documentation

- [x] Run Ruff, ty, and `uv run pytest --cov=aclorf`. Confirm the automated suite needs no live AWS connection.
- [x] On the developer host, verify a native Codex client can search the configured group through aclorf and follow a cursor. Record results in the task notes without copying log contents. Earlier [MCP](notes-v0.0.1.md#n012) and [AWS](notes-v0.0.1.md#n013) experiments tested these paths separately.
- [x] Update the [README](README.md) with verified setup, startup, client configuration, and trusted-network assumptions. Update the [changelog](CHANGELOG.md) with delivered functionality.

Verified on 2026-12-30. [N017](notes-v0.0.1.md#n017) records native Codex discovery, live searches, pagination, and validation errors. Ruff, ty, and 104 tests passed with 100% statement coverage in the separate container environment. The automated test process blocked outbound Python socket connections.
