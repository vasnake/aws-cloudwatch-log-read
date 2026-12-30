# machine generated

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

Agreed on mandatory UTC event-time bounds, bounded pages, optional stream selection, and mutually exclusive literal and native CloudWatch message filters. See the [search_logs tool](design.md#mcp-tool). Use only CloudWatch filtering in v0.0.1. The [live search experiment](#n015) confirmed the tested ASCII cases. Test validation errors for unsupported input during implementation. See [N014](#n014) for deferred work.

Agreed on [Option B](design.md#response-format). Each page has a stream dictionary, ordered event objects with verbatim messages, and a nullable continuation cursor. Use CloudWatch continuation tokens directly, returning one complete AWS page per call.

<a id="n006"></a>
## N006 — Security

Agreed on a [trusted local deployment](design.md#security) without client authentication. Bind only to the selected IP and port. Expose read-only search for the configured group. Test wildcard rejection, binding failures, and the inability to override the group.

<a id="n007"></a>
## N007 — Operational limits

Agreed on [configurable page sizes](design.md#page-limits) with a default of 200 events and a maximum of 1,000 by default. Test empty pages with continuation cursors. Use boto3's existing timeout and retry behavior and apply no rate limit in aclorf. See [N014](#n014) for deferred controls.

<a id="n008"></a>
## N008 — Observability and error handling

Agreed on [console logging and request tracing](design.md#logging-and-request-tracing). Default to INFO, include request parameters at DEBUG, and assign each request its own trace ID. [Tool errors](design.md#tool-errors) include a code, message, and trace ID. Test concurrent requests to verify each error carries the ID from its own logs and successful responses omit it.

<a id="n009"></a>
## N009 — Project structure and testing

Use uv for project management, Ruff for formatting and linting, and ty for type checking. [Run from the repository](design.md#development-and-startup) without a build backend or installed console command.

Agreed on [pytest, pytest-asyncio, pytest-cov, and botocore Stubber](design.md#testing). Keep automated tests independent of the manual experiments.

Agreed on the [module layout and boundaries](design.md#project-structure-and-boundaries). Keep transformations pure and dependencies explicit so HTTP hosting, MCP tools, and CloudWatch access can be tested independently. The initial design is complete. Track implementation in the [v0.0.1 plan](implementation-v0.0.1.md).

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

Keep both MCP result representations in v0.0.1 for compatibility. Revisit [payload duplication](design.md#response-format) if network overhead becomes significant or another client sends both copies to the model.

Revisit native CloudWatch quoted phrases for `text` after v0.0.1. Extend [N016](#n016) with Unicode, long inputs, embedded double quotes, and backslashes.

Prefer Docker for future deployment. Consider `uv_build` if an installable Python package is needed.

Low priority for future versions — configurable AWS timeouts, custom retry policies, and application-level rate limiting.

Consider response byte limits after v0.0.1 if large events cause context problems. Account for oversized events and pagination within an AWS page.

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

The number of events divided by the page limit cannot predict the final page. Follow continuation tokens until absent. This experiment tested CloudWatch directly. MCP cursor handling still needs a separate test.

<a id="n016"></a>
## N016 — Quoted phrases versus escaped regex

Run `uv run python -m experiments.compare_patterns "LOG_GROUP_NAME"` from the AWS-enabled host checkout. The [experiment](experiments/compare_patterns.py) uses the [N015](#n015) streams and minute, with optional `--profile`, `--region`, and `--rounds`. It compares a quoted phrase and the production literal regex against event IDs from an unfiltered baseline.

Only time searches when both modes return the expected IDs. Exclude warm-up calls, alternate which mode runs first, and report median elapsed time across all pages per search and total timed API calls. The default is four timed searches per mode per matching case. Retries are disabled. Client timing includes network overhead and cannot establish AWS processing cost.

Offline checks passed for pagination, alternating order, call counts, mismatched IDs, rejected patterns, and output privacy.

Both live runs matched the expected event IDs in all eight cases against the same 36-event baseline, including four inside-word matches for `tepSenso`. Both modes used two calls per positive search and one for the zero-match case.

| Rounds per case and mode | Timed calls per mode | Quoted (ms) | Escaped regex (ms) |
| --- | ---: | ---: | ---: |
| 4 | 60 | 555.2 | 536.8 |
| 10 | 150 | 532.7 | 522.7 |

Times are equal-weight averages of the eight per-case medians. Three cases changed which mode was faster between runs. This small sample gives no performance reason to switch to quoted phrases.

Agreed to keep escaped regex for literal substring searches in v0.0.1. Further evaluation of quoted phrases is deferred to [N014](#n014).

<a id="n017"></a>
## N017 — Native Codex end-to-end verification

On 2026-12-30, Codex CLI 0.180.0 in the Compose container connected to the host service at `http://172.20.0.1:8081/mcp` using an isolated Codex configuration and an ephemeral app-server thread. Native discovery found only `search_logs`. The client invoked it explicitly. Persistent Codex settings stayed unchanged.

Both [N015](#n015) streams were still available. Exact stream and attempt-prefix searches returned 18 events each across four pages each at size 7. Exact searches at size 200 returned the same ordered timestamps and messages in two pages each. The client verified stream references and followed cursors to null. Literal and native regex searches matched the expected two and one events respectively. A request missing both timestamps returned `INVALID_REQUEST` with a trace ID.

The operator reports three-day retention for this group. For future verification, select a recent window with known events, update the stream names and expected matches, and establish a new baseline. Historical counts depend on retention.

Use a separate uv project environment inside the container when the checkout is shared. The host interpreter path in `.venv` was unavailable inside the container, causing uv to recreate that environment. The final offline checks used `UV_PROJECT_ENVIRONMENT="$HOME/.cache/aclorf/venv"`.
