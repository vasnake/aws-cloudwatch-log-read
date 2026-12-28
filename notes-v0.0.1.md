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

The [agreed stack](design.md#technology-stack) includes Python 3.13, uv, FastAPI, Uvicorn, FastMCP from the official MCP Python SDK, and boto3. The connectivity tests covered the HTTP and MCP components. CloudWatch access through boto3 remains untested.

<a id="n004"></a>
## N004 — Configuration

Agreed on [YAML configuration](design.md#configuration) under `config/`, file selection via `--config`, PyYAML for parsing, and Pydantic for validation and defaults.

The operator currently uses the default profile in `~/.aws/`. Use boto3 discovery by default and support an [independent profile and region overrides](design.md#aws-profile-and-region) per instance.

Next, verify live CloudWatch access with [N013](#n013). Define the configuration fields, required values, and defaults for the listener, log group, and operational limits.

<a id="n005"></a>
## N005 — MCP tools

Start with a failed Airflow task. What information does the agent already have? Use that example to define the operations, parameters, and responses needed to find relevant log lines.

<a id="n006"></a>
## N006 — Security

Decide how each instance restricts access to authorized clients and protects credentials and sensitive log data.

<a id="n007"></a>
## N007 — Operational limits

Define pagination, response size limits, timeouts, and rate limits.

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

Offline tests passed for empty and nonempty pages, access denial, and a missing group. Live host verification is pending.
