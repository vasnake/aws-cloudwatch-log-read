"""MCP adapter for a single injected, synchronous log search."""

import asyncio
from collections.abc import Callable
from typing import Any

from mcp.server.fastmcp import Context
from mcp.server.fastmcp.tools import Tool
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from aclorf.config import LimitsConfig
from aclorf.errors import ErrorResponse
from aclorf.models import SearchPage, SearchRequest
from aclorf.observability import trace_search

type Search = Callable[[SearchRequest], SearchPage]


def _result(payload: SearchPage | ErrorResponse) -> CallToolResult:
    return CallToolResult(
        isError=isinstance(payload, ErrorResponse),
        structuredContent=payload.model_dump(mode="json"),
        content=[TextContent(type="text", text=payload.model_dump_json())],
    )


class _SearchTool(Tool):
    """Trace raw arguments before FastMCP can coerce or reject them."""

    async def run(
        self,
        arguments: dict[str, Any],
        context: Context | None = None,
        convert_result: bool = False,
    ) -> CallToolResult:
        with trace_search(arguments) as trace:
            try:
                query = SearchRequest.model_validate(arguments)
                page = await asyncio.to_thread(self.fn, query)
            except Exception as error:  # noqa: BLE001 - sanitize all backend failures
                return _result(trace.failure(error))
            return _result(trace.success(page))


def search_tool(search: Search, limits: LimitsConfig) -> Tool:
    """Build the sole tool for FastMCP's tools argument."""

    def search_logs(query: SearchRequest) -> SearchPage:
        """Read one page from the configured CloudWatch log group.

        Use UTC timestamps ending in Z (up to 3 fractional digits).
        Begin is inclusive and end is exclusive.
        Choose literal ASCII text or a native CloudWatch filter_pattern.
        Select an exact stream or stream_prefix, or omit both to search all streams.
        Repeat the same query with cursor set to next_cursor until it is null,
        even if a page is empty. Resolve event stream IDs using that page's streams.
        """
        query.effective_page_size(limits)
        return search(query)

    tool = _SearchTool.from_function(
        search_logs,
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False),
    )
    # Publish flat arguments from the same model that validates the raw call.
    schema = SearchRequest.model_json_schema()
    schema["properties"]["page_size"] = {
        "type": "integer",
        "minimum": 1,
        "maximum": limits.max_page_size,
        "default": limits.default_page_size,
    }
    tool.parameters = schema
    return tool
