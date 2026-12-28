# aclorf design

## Read-only facade

aclorf is a Model Context Protocol (MCP) server that acts as a read-only facade for AWS CloudWatch Logs. Agents discover and call its log-reading tools through an MCP client. The server uses the operator's AWS credentials to read from the configured log group and returns log lines to the agent. It exposes no credentials or operations to modify logs or manage log groups.

## One log group per instance

Each aclorf instance reads exactly one log group name from a configuration file at startup. That selection stays fixed for the lifetime of the instance. Requests cannot override it, and changing the configuration file takes effect only after a restart.

To serve multiple log groups at the same time, the operator can run a separate aclorf instance for each group on a different localhost port.

## Technology stack

Use Python 3.13 for the service, FastAPI for the HTTP application, and uv to manage the Python environment and dependencies.

## Proposed transport

Run aclorf independently of the agent and serve MCP over Streamable HTTP on a loopback address, for example `http://127.0.0.1:8081/mcp`. This lets the operator start each instance with its own configuration and AWS credentials before connecting an MCP client.

This design assumes the MCP client can reach the operator's loopback address. A client running in a separate container or on a remote host may have its own network environment.

## Open questions

- Where will the MCP client run, and can it connect to the local service under the applicable security rules?
- How will each instance restrict access to authorized clients?
- What information will agents typically have when they begin investigating a failed task, and which tools will they need to find the relevant log lines?
