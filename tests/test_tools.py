import json
from threading import get_ident
from unittest.mock import Mock
from uuid import UUID

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session as connect
from mcp.types import TextContent

from aclorf.cloudwatch import CloudWatchError
from aclorf.config import LimitsConfig, LoggingConfig
from aclorf.models import LogEvent, SearchPage, SearchRequest
from aclorf.observability import configure_logging
from aclorf.tools import search_tool

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("isolate_logger")]

BOUNDS = {"begin": "2026-12-28T18:31:00Z", "end": "2026-12-28T18:32:00Z"}


def server(search: Mock) -> FastMCP:
    limits = LimitsConfig(default_page_size=10, max_page_size=30)
    return FastMCP("aclorf", tools=[search_tool(search, limits)])


async def test_discovery() -> None:
    search = Mock()
    async with connect(server(search)) as client:
        (tool,) = (await client.list_tools()).tools
    assert tool.name == "search_logs"
    assert tool.annotations and tool.annotations.readOnlyHint
    assert tool.inputSchema["required"] == ["begin", "end"]
    assert tool.inputSchema["additionalProperties"] is False
    fields = tool.inputSchema["properties"]
    assert set(fields) == set(SearchRequest.model_fields)
    assert fields["page_size"]["maximum"] == 30
    assert fields["page_size"]["default"] == 10
    assert tool.outputSchema == SearchPage.model_json_schema()
    search.assert_not_called()


async def test_pages() -> None:
    thread = get_ident()
    first = SearchPage.from_events([], "token/+")
    last = SearchPage.from_events([LogEvent(1000, "task", "line\n two")], None)

    def read(request: SearchRequest) -> SearchPage:
        assert get_ident() != thread
        return first if request.cursor is None else last

    search = Mock(side_effect=read)
    args = {**BOUNDS, "text": "123", "stream_prefix": "task", "page_size": 10}
    async with connect(server(search)) as client:
        for page, cursor in [(first, None), (last, first.next_cursor)]:
            params = {**args, "cursor": cursor}
            result = await client.call_tool("search_logs", params)
            assert result.isError is False
            assert result.structuredContent == page.model_dump()
            (content,) = result.content
            assert isinstance(content, TextContent)
            assert json.loads(content.text) == result.structuredContent
            search.assert_called_with(SearchRequest.model_validate(params))
    assert search.call_count == 2


@pytest.mark.parametrize(
    "params",
    [
        {"end": BOUNDS["end"]},
        {**BOUNDS, "log_group": "another"},
        {**BOUNDS, "page_size": 31},
        {**BOUNDS, "page_size": "20"},
        {**BOUNDS, "text": "x", "filter_pattern": "y"},
        {**BOUNDS, "stream": "x", "stream_prefix": "x"},
    ],
)
async def test_rejected_before_backend(
    params: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(LoggingConfig(level="DEBUG"))
    search = Mock()
    async with connect(server(search)) as client:
        result = await client.call_tool("search_logs", params)
    search.assert_not_called()
    assert result.isError and result.structuredContent
    error = result.structuredContent["error"]
    assert error["code"] == "INVALID_REQUEST"
    trace_id = error["trace_id"]
    assert UUID(trace_id).version == 4
    records = [
        line for line in capsys.readouterr().err.splitlines() if trace_id in line
    ]
    assert len(records) == 2
    assert "parameters=" in records[0]
    assert "failed code=INVALID_REQUEST" in records[1]


@pytest.mark.parametrize(
    ("exception", "code"),
    [
        (CloudWatchError("AccessDeniedException"), "AWS_ACCESS_DENIED"),
        (RuntimeError("private diagnostic"), "INTERNAL_ERROR"),
    ],
)
async def test_backend_failure(exception: Exception, code: str) -> None:
    search = Mock(side_effect=exception)
    async with connect(server(search)) as client:
        result = await client.call_tool("search_logs", BOUNDS)
    search.assert_called_once()
    assert result.isError and result.structuredContent
    assert result.structuredContent["error"]["code"] == code
    assert "private diagnostic" not in result.model_dump_json()
    (content,) = result.content
    assert isinstance(content, TextContent)
    assert json.loads(content.text) == result.structuredContent
