# machine generated

# aclorf — AWS CloudWatch Logs Read Facade

aclorf is a local, read-only Model Context Protocol (MCP) server for AI agents.
Each service instance lets agents read and search one developer-selected CloudWatch log group without giving them AWS credentials.
For example, an agent can investigate a failed Airflow task using logs from Amazon MWAA.

**Project status** — [v0.0.1](CHANGELOG.md) is the first release. The local service passed [end-to-end verification](notes-v0.0.1.md#n017) with Codex and live CloudWatch logs.

## Run locally

From the repository root, copy [config/example.yaml](config/example.yaml) to `config/airflow-task.yaml` and set `cloudwatch.log_group` to the exact group name.
Server host in config have to be accessible from the client, use `ip -4 addr show` to find out your env details.
The host needs uv, an AWS region, and credentials with `logs:FilterLogEvents` access. By default, boto3 uses its normal host configuration.

```bash
uv run python -m aclorf --config config/airflow-task.yaml
```

Service connect to `http://127.0.0.1:8081/mcp` by default. Use the configured IP address in the client URL.
For a containerized client, see [transport and deployment](design.md#transport-and-deployment).
The service has no client authentication. Only bind to an address reachable by trusted clients. Press Ctrl+C to stop.

## Connect Codex

Run this in the environment where Codex runs, using the IP and port selected for aclorf.

```bash
codex mcp add aclorf --url http://127.0.0.1:8081/mcp
```

For Codex inside a Linux Compose container, use the host's address on the Compose bridge for both `server.host` and the URL.
In the [tested setup](notes-v0.0.1.md#n011) this was `172.20.0.1`.
The address can change when the network is recreated. Start a new Codex session and check that `search_logs` appears in the MCP tool list.

Ask Codex to search a recent interval within the group's retention window. For example, request the first five events containing `WARNING` in the last hour.
The tool takes UTC `begin` and `end` timestamps ending in `Z`.
To continue, repeat the query with `cursor` set to the returned `next_cursor`.
Stop when it is null, even if an earlier page was empty.
See the [tool reference](design.md#mcp-tool) for stream selectors and native filter patterns.

## Manual queries with curl and jq

Run the following blocks in the same Bash shell with curl and jq 1.6 or newer.
Set `ACLORF_URL` to the exact listener URL.
For the [tested Docker bridge](notes-v0.0.1.md#n011), use `http://172.20.0.1:8081/mcp`.
These examples use aclorf's stateless MCP endpoint directly.

### Discover tools

```bash
set -o pipefail
export ACLORF_URL=http://172.20.0.1:8081/mcp

aclorf_post() {
  curl --noproxy '*' -fsS "$ACLORF_URL" \
    -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    --data-binary @-
}

echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | \
  aclorf_post | jq '.result.tools[] | {name, description, inputSchema}'
```

### Read a page

This helper takes search arguments on standard input and returns only the structured page. MCP can report an error even when HTTP succeeds. The helper sends errors to stderr, including the trace ID when available.

```bash
aclorf_search() {
  jq -c '{jsonrpc:"2.0", id:2, method:"tools/call",
          params:{name:"search_logs", arguments:.}}' |
    aclorf_post |
    jq -ce 'if .error then error(.error | tostring)
            elif .result.isError then
              error((.result.structuredContent.error // .result.content) | tostring)
            else .result.structuredContent end'
}

query=$(jq -nc 'now | floor | {
  begin: (. - 3600 | todateiso8601),
  end: todateiso8601,
  page_size: 5
}')
page=$(aclorf_search <<<"$query")
jq -r '.events[].message' <<<"$page"
```

Display timestamps and full stream names alongside the messages, resolve each stream ID using the same page.

```bash
jq -r '.streams as $names | .events[] |
       [.timestamp, $names[.stream | tostring], .message] | @tsv' <<<"$page"
```

### Fetch the next page

Keep the original time bounds and filters. Repeat this block to advance one page at a time. Even an empty page can have a cursor.

```bash
if jq -e '.next_cursor != null' <<<"$page" >/dev/null; then
  next=$(jq -c --argjson query "$query" '$query + {cursor: .next_cursor}' <<<"$page")
  page=$(aclorf_search <<<"$next") && jq -r '.events[].message' <<<"$page"
else
  echo 'No more pages'
fi
```

### Filter messages and streams

Use `text` for a literal ASCII substring or `filter_pattern` for native CloudWatch syntax.
These independent searches reuse the same time window. Replace the sample DAG prefix with one from your group.

```bash
jq '. + {text:"WARNING"}' <<<"$query" | \
  aclorf_search | jq -r '.events[].message'

jq '. + {filter_pattern:"%WARNING|ERROR%", stream_prefix:"dag_id=postgres_history/"}' <<<"$query" |
  aclorf_search | jq -r '.events[].message'
```

For a single stream, replace `stream_prefix` with `stream` and its full name.

To check the error path, run `echo '{}' | aclorf_search`. Expect `INVALID_REQUEST` because both timestamps are missing.

## Development

If the host and development container share the checkout, set a container-only environment path before running uv inside the container. This keeps the host's `.venv` intact.

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/aclorf/venv"
```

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
