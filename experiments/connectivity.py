# /// script
# requires-python = "==3.13.*"
# dependencies = ["fastapi==0.170.0", "uvicorn==0.58.0", "mcp==1.30.0", "httpx>=0.27,<1"]
# ///
"""Standalone MCP connectivity test. No AWS credentials or access required."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from ipaddress import IPv4Address

import httpx
import uvicorn
from fastapi import FastAPI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


def serve(host: str, port: int) -> None:
    server = FastMCP(
        "aclorf-connectivity",
        host=host,
        port=port,
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[f"{host}:{port}", f"host.docker.internal:{port}"],
        ),
    )

    @server.tool()
    def ping() -> str:
        """Check that the aclorf test server is reachable."""
        return "aclorf-pong"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with server.session_manager.run():
            yield

    app = FastAPI(lifespan=lifespan, openapi_url=None)
    app.mount("/", server.streamable_http_app())
    uvicorn.run(app, host=host, port=port)


async def check(host: str, port: int) -> None:
    url = f"http://{host}:{port}/mcp"
    async with httpx.AsyncClient(trust_env=False) as http:
        async with streamable_http_client(url, http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                if [tool.name for tool in tools.tools] != ["ping"]:
                    raise RuntimeError("Unexpected tools on test server")
                result = await session.call_tool("ping", {})
                if (
                    result.isError
                    or not result.content
                    or getattr(result.content[0], "text", None) != "aclorf-pong"
                ):
                    raise RuntimeError("Unexpected ping response")
                print(f"{url} initialized, discovered ping, received aclorf-pong")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["serve", "check"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8081)
    args = parser.parse_args()
    if args.action == "serve":
        if IPv4Address(args.host).is_unspecified:
            parser.error("Choose a specific interface address")
        serve(args.host, args.port)
    else:
        try:
            asyncio.run(asyncio.wait_for(check(args.host, args.port), timeout=10))
        except asyncio.TimeoutError:
            parser.exit(1, f"Timed out checking {args.host}:{args.port} after 10s\n")
        except Exception as error:
            while len(getattr(error, "exceptions", ())) == 1:
                error = error.exceptions[0]
            parser.exit(1, f"Check failed for {args.host}:{args.port}: {error}\n")
