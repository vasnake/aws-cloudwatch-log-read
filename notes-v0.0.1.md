# aclorf task notes for v0.0.1

<a id="n001"></a>
## N001 — Working conventions

Keep the design agenda, open questions, and next steps here. Record decisions in [design.md](design.md) and project goals in [intent.md](intent.md).

Give each new block the next unused ID and a matching lowercase anchor. Keep both when moving or renaming a block. Never renumber or reuse IDs. For example, link to [N002](#n002) even if its title changes.

<a id="n002"></a>
## N002 — Architecture and transport

Agreed on MCP over Streamable HTTP. Keep deployment flexible. Codex inside a Compose container successfully reached the independently running host service. See [N010](#n010) and [N012](#n012).

<a id="n003"></a>
## N003 — Technology stack

The [agreed stack](design.md#technology-stack) includes Python 3.13, uv, FastAPI, Uvicorn, FastMCP from the official MCP Python SDK, and boto3. The connectivity tests covered the HTTP and MCP components. The [host test](#n013) verified CloudWatch access through boto3.

<a id="n004"></a>
## N004 — Configuration

Agreed on [YAML configuration](design.md#configuration) under `config/`, file selection via `--config`, PyYAML for parsing, and Pydantic for validation and defaults.

The operator currently uses the default profile in `~/.aws/`. Use boto3 discovery by default and support [independent profile and region overrides](design.md#aws-profile-and-region) per instance.

Live CloudWatch access passed in [N013](#n013). The [agreed schema](design.md#configuration-fields) requires only `cloudwatch.log_group` and defaults to `127.0.0.1:8081`. Discuss operational limits separately in [N007](#n007). Next, design the [MCP tools](#n005).

<a id="n005"></a>
## N005 — MCP tools

Agreed on mandatory UTC event-time bounds, bounded pages, optional stream selection, and mutually exclusive literal and native CloudWatch message filters. Review the [proposed search_logs tool](design.md#proposed-mcp-tool). Use only CloudWatch filtering in v0.0.1. The [live search experiment](#n015) confirmed the tested ASCII cases. Test validation errors for unsupported input during implementation. See [N014](#n014) for deferred work.

<a id="n006"></a>
## N006 — Security

Decide how each instance restricts access to authorized clients and protects credentials and sensitive log data.

<a id="n007"></a>
## N007 — Operational limits

Agreed on [configurable page sizes](design.md#page-limits) with a default of 200 events and a maximum of 1,000 by default. Choose a byte limit and oversized-event handling. Test empty pages with continuation cursors and resuming within an AWS page. Define timeouts and rate limits.

<a id="n008"></a>
## N008 — Observability and error handling

Decide what aclorf logs for the operator and how it reports errors to agents.

<a id="n009"></a>
## N009 — Project structure and testing

Plan code organization, dependency management, and tests for the service and its access boundaries.

<a id="n010"></a>
## N010 — Streamable HTTP connectivity test

[The experiment](experiments/connectivity.py) exposes only a ping tool. It has no authentication and uses no AWS credentials. Run it only on a trusted test interface and stop it with Ctrl+C when finished.

For a local check, run `uv run experiments/connectivity.py serve` and then `uv run experiments/connectivity.py check` in another terminal. Both use 127.0.0.1 and port 8081 by default.

For a native Linux Docker bridge, identify the host's address on the Compose network. Start the server on the host with `uv run experiments/connectivity.py serve --host <bridge-ip>`. From the container run `uv run experiments/connectivity.py check --host <bridge-ip>`. Use the same optional `--port` on both sides if needed.

The check initializes an MCP session, discovers ping, and verifies the response is `aclorf-pong`. It tests the network path and protocol independently of Codex's MCP configuration.

The local check passed inside the container. The container-to-host check also passed at `http://172.20.0.1:8081/mcp` using the [N011](#n011) Docker bridge. The client initialized the session, discovered only `ping`, and received `aclorf-pong`. This container's default gateway is `172.20.0.1` and `host.docker.internal` did not resolve. Recheck these values when the environment changes.

<a id="n011"></a>
## N011 — Current Docker environment

The host reports Docker Engine Community client 29.4.0, default context, and Docker Compose 5.1.3. The active host bridge `br-980fc9443262` owns `172.20.0.1/16`, matching the container gateway. Use `172.20.0.1:8081` for [N010](#n010). These values apply only to this test.

<a id="n012"></a>
## N012 — Native Codex MCP integration

Passed with Codex CLI 0.180.0 inside the container. In an isolated `CODEX_HOME`, registered the host server with `codex mcp add aclorf-test --url http://172.20.0.1:8081/mcp`. An ephemeral Codex app-server thread discovered `ping` through `mcpServerStatus/list` and invoked it through `mcpServer/tool/call`. Codex returned `aclorf-pong` with `isError: false`.

This verifies native discovery and invocation. The active chat and persistent Codex configuration were unchanged. Automatic tool selection by a model remains untested.

<a id="n013"></a>
## N013 — Host access to CloudWatch Logs

Run `uv run experiments/cloudwatch.py "LOG_GROUP_NAME"` on the AWS-enabled host using the exact group name. The standalone experiment accepts optional `--profile` and `--region` arguments. It uses no MCP server or YAML configuration.

The check calls `FilterLogEvents` for the last five minutes, requests at most one event, and discards the response. A successful empty page counts as a pass. This verifies access to that operation on the selected group only.

Offline tests passed for empty and nonempty pages, access denial, and a missing group. The operator reported a successful live host test in `us-east-1` with the MWAA task log group. No profile or region overrides were supplied. This check ran independently of MCP.

<a id="n014"></a>
## N014 — Possible improvements

Revisit [local stream filtering](design.md#possible-improvements) after v0.0.1 if agents need to find a task across runs without a known run ID. Evaluate sparse pages and extra AWS requests before adding `stream_contains`.

<a id="n015"></a>
## N015 — CloudWatch search experiment

Run `uv run experiments/search.py "LOG_GROUP_NAME"` on the AWS-enabled host. The [experiment](experiments/search.py) targets two supplied MWAA task streams from 18:31:00 UTC up to 18:32:00 UTC on 2026-12-28. It assumes CloudWatch event times fall in the same minute as the embedded timestamps.

Compare event IDs from AWS searches with expected IDs derived from the two-stream baseline. Only the experiment computes expected matches locally. Check exact and prefix stream selection, two-event pages, literal ASCII substrings, escaping, case sensitivity, and native regex. Stop after 20 pages per query. Report counts and statuses without printing log messages.

Offline simulation passed, including continuation after an empty page. The operator reported that all 13 live AWS checks passed. The baseline contained 36 events across two pages.

| Checks | Observed results |
| --- | --- |
| Exact stream and attempt prefix | 18 events each |
| Pagination with a two-event limit | All 36 event IDs recovered across 19 pages |
| Inside a word and native regex | 4 matches each |
| Literal dot, quotes and underscore, braces and colon, spaces and punctuation, parentheses | 2 matches each |
| Timestamp with a plus sign | 10 matches |
| Case mismatch and literal wildcard | 0 matches each, as expected |

The number of events divided by the page limit cannot predict the final page. Follow continuation tokens until absent. This experiment tested CloudWatch directly. MCP cursor handling and output byte limits still need separate tests.
