"""Host the MCP Streamable HTTP endpoint on one configured listener."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from aclorf.config import Config
from aclorf.tools import Search, search_tool

_logger = logging.getLogger(__name__)


def create_app(config: Config, search: Search) -> FastAPI:
    host, port = config.server.host, config.server.port
    address = f"[{host}]" if ":" in host else host
    authority = f"{address}:{port}"
    # HTTP clients can omit the default port in the Host header.
    hosts = [authority, address] if port == 80 else [authority]
    mcp = FastMCP(
        "aclorf",
        tools=[search_tool(search, config.limits)],
        stateless_http=True,
        json_response=True,
        streamable_http_path="/mcp",
        log_level="WARNING",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=[f"http://{name}" for name in hosts],
        ),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        async with mcp.session_manager.run():
            _logger.info(
                "Starting aclorf at http://%s/mcp group=%r",
                authority,
                config.cloudwatch.log_group,
            )
            try:
                yield
            finally:
                _logger.info("Shutting down aclorf")

    app = FastAPI(lifespan=lifespan, openapi_url=None)
    app.mount("/", mcp.streamable_http_app())
    return app


def serve(config: Config, search: Search) -> None:
    uvicorn.run(
        create_app(config, search),
        host=config.server.host,
        port=config.server.port,
        access_log=False,
        proxy_headers=False,
        ws="none",
    )
