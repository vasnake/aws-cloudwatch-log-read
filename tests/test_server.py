import os
import runpy
import socket
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pytest
from botocore.exceptions import NoRegionError
from botocore.stub import Stubber
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from aclorf.cloudwatch import CloudWatchReader, LogsClient
from aclorf.config import Config
from aclorf.observability import configure_logging
from aclorf.server import create_app

pytestmark = pytest.mark.usefixtures("isolate_logger")


@pytest.mark.asyncio
async def test_mcp_http(
    stubbed_logs: tuple[LogsClient, Stubber], capsys: pytest.CaptureFixture[str]
) -> None:
    client, stub = stubbed_logs
    config = Config.model_validate({"cloudwatch": {"log_group": "task-group"}})
    configure_logging(config.logging)
    reader = CloudWatchReader(client, config.cloudwatch.log_group, config.limits)
    app = create_app(config, reader.search)
    params = {
        "logGroupName": "task-group",
        "startTime": 0,
        "endTime": 999,
        "limit": 200,
    }
    stub.add_response("filter_log_events", {"events": [], "nextToken": "abc"}, params)
    stub.add_response(
        "filter_log_events",
        {
            "events": [
                {"timestamp": 5, "message": "private-event", "logStreamName": "run"}
            ]
        },
        params | {"nextToken": "abc"},
    )
    stub.add_client_error(
        "filter_log_events",
        "AccessDeniedException",
        "private-aws-error",
        expected_params=params,
    )
    url = "http://127.0.0.1:8081/mcp"
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as http,
        streamable_http_client(url, http_client=http) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        info = await session.initialize()
        assert info.serverInfo.name == "aclorf"
        assert [t.name for t in (await session.list_tools()).tools] == ["search_logs"]
        args = {"begin": "1970-01-01T00:00:00Z", "end": "1970-01-01T00:00:01Z"}
        bad = await session.call_tool("search_logs", args | {"log_group": "other"})
        assert bad.isError and bad.structuredContent
        assert bad.structuredContent["error"]["code"] == "INVALID_REQUEST"
        first = await session.call_tool("search_logs", args)
        assert first.structuredContent == {
            "events": [],
            "streams": {},
            "next_cursor": "abc",
        }
        last = await session.call_tool(
            "search_logs", args | {"cursor": first.structuredContent["next_cursor"]}
        )
        assert last.structuredContent == {
            "events": [
                {
                    "timestamp": "1970-01-01T00:00:00.005Z",
                    "message": "private-event",
                    "stream": 1,
                }
            ],
            "streams": {"1": "run"},
            "next_cursor": None,
        }
        denied = await session.call_tool("search_logs", args)
        assert denied.isError and denied.structuredContent
        assert denied.structuredContent["error"]["code"] == "AWS_ACCESS_DENIED"
        trace_id = denied.structuredContent["error"]["trace_id"]
    logs = capsys.readouterr().err
    assert "Starting aclorf at http://127.0.0.1:8081/mcp" in logs
    assert "task-group" in logs and "Shutting down aclorf" in logs
    assert trace_id in logs and "private" not in logs


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "host,port,authority", [("127.0.0.1", 80, "127.0.0.1"), ("::1", 8081, "[::1]:8081")]
)
async def test_transport_boundaries(host: str, port: int, authority: str) -> None:
    config = Config.model_validate(
        {"cloudwatch": {"log_group": "test"}, "server": {"host": host, "port": port}}
    )
    app = create_app(config, Mock())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=f"http://{authority}"
        ) as http,
    ):
        assert (await http.get("/docs")).status_code == 404
        assert (
            await http.get("/mcp", headers={"Host": "invalid.example"})
        ).status_code == 421
        assert (
            await http.get("/mcp", headers={"Origin": "http://invalid.example"})
        ).status_code == 403


@pytest.fixture
def config_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "test.yaml"
    monkeypatch.setattr(sys, "argv", ["aclorf", "--config", str(path)])
    return path


def test_startup(config_path: Path) -> None:
    config_path.write_text(
        "cloudwatch: {log_group: task}\naws: {profile: demo, region: us-east-1}\nserver: {host: 127.0.0.2, port: 8888}"
    )
    with (
        patch("boto3.Session") as session,
        patch("aclorf.server.uvicorn.run") as run,
    ):
        runpy.run_module("aclorf", run_name="__main__")
    session.assert_called_once_with(profile_name="demo", region_name="us-east-1")
    session.return_value.client.assert_called_once_with("logs")
    session.return_value.client.return_value.close.assert_called_once()
    run.assert_called_once()
    assert run.call_args.kwargs["host"] == "127.0.0.2"
    assert run.call_args.kwargs["port"] == 8888


@pytest.mark.parametrize(
    "source",
    ["cloudwatch: [", "server: {host: 0.0.0.0}\ncloudwatch: {log_group: test}"],
)
def test_invalid_config(config_path: Path, source: str) -> None:
    config_path.write_text(source)
    with (
        patch("boto3.Session") as session,
        pytest.raises(SystemExit) as caught,
    ):
        runpy.run_module("aclorf", run_name="__main__")
    assert caught.value.code == 2
    session.assert_not_called()


def test_no_region(config_path: Path) -> None:
    config_path.write_text("cloudwatch: {log_group: test}")
    with (
        patch("boto3.Session") as session,
        pytest.raises(SystemExit) as caught,
    ):
        session.return_value.client.side_effect = NoRegionError()
        runpy.run_module("aclorf", run_name="__main__")
    assert caught.value.code == 1
    session.assert_called_once_with(profile_name=None, region_name=None)


def test_occupied_port_stops_startup(config_path: Path) -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        config_path.write_text(
            f"cloudwatch: {{log_group: test}}\nserver: {{port: {port}}}"
        )
        result = subprocess.run(
            [sys.executable, "-m", "aclorf", "--config", str(config_path)],
            cwd=Path(__file__).resolve().parents[1],
            env={
                "AWS_CONFIG_FILE": os.devnull,
                "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
                "AWS_EC2_METADATA_DISABLED": "true",
                "AWS_DEFAULT_REGION": "us-east-1",
                "AWS_ACCESS_KEY_ID": "offline",
                "AWS_SECRET_ACCESS_KEY": "offline",
            },
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode != 0
    assert str(port) in result.stderr
    assert "Shutting down aclorf" in result.stderr
    assert "Uvicorn running" not in result.stderr
