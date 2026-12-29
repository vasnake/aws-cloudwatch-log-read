import asyncio
import json
import logging
from collections.abc import Iterator
from uuid import UUID

import pytest
from pydantic import ValidationError

from aclorf.cloudwatch import CloudWatchError
from aclorf.config import LimitsConfig, LoggingConfig
from aclorf.models import LogEvent, SearchPage, SearchRequest
from aclorf.observability import configure_logging, trace_search


@pytest.fixture(autouse=True)
def isolate_logger() -> Iterator[None]:
    logger = logging.getLogger("aclorf")
    handlers, level, propagate = logger.handlers, logger.level, logger.propagate
    logger.handlers = []
    try:
        yield
    finally:
        for handler in logger.handlers:
            handler.close()
        logger.handlers = handlers
        logger.setLevel(level)
        logger.propagate = propagate


def test_success_summary(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(LoggingConfig())
    page = SearchPage.from_events([LogEvent(1000, "stream", "private-event")], "token")
    with trace_search({"text": "private-query"}) as trace:
        result = trace.success(page)
    assert result is page
    assert "trace_id" not in result.model_dump()
    output = capsys.readouterr().err
    assert (
        f"INFO trace_id={trace.trace_id} search_logs completed events=1 elapsed_ms="
        in output
    )
    assert "private" not in output and "token" not in output


def test_debug_logging(capsys: pytest.CaptureFixture[str]) -> None:
    sdk_level = logging.getLogger("botocore").getEffectiveLevel()
    configure_logging(LoggingConfig(level="DEBUG"))
    assert logging.getLogger("botocore").getEffectiveLevel() == sdk_level
    query = {
        "stream_prefix": "dag/",
        "filter_pattern": "warning\r\n\tline two",
        "page_size": 4,
    }
    with trace_search(
        {
            **query,
            "cursor": "raw-token",
            "aws_secret_access_key": "private-key",
            "text": {"password": "secret"},
        }
    ) as trace:
        trace.success(
            SearchPage.from_events([LogEvent(0, "s", "private-message")], None)
        )
    output = capsys.readouterr().err
    debug, summary = output.splitlines()
    assert trace.trace_id in debug and trace.trace_id in summary
    assert json.loads(debug.split("parameters=")[1]) == {**query, "has_cursor": True}
    assert (
        "private" not in output and "raw-token" not in output and "secret" not in output
    )


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (CloudWatchError("AccessDeniedException"), "AWS_ACCESS_DENIED"),
        (CloudWatchError("ResourceNotFoundException"), "AWS_NOT_FOUND"),
        (CloudWatchError("InvalidParameterException"), "INVALID_REQUEST"),
        (CloudWatchError("ThrottlingException"), "AWS_THROTTLED"),
        (CloudWatchError("private-sdk-error"), "AWS_ERROR"),
        (RuntimeError("private-secret"), "INTERNAL_ERROR"),
    ],
)
def test_failure_codes(
    error: Exception, code: str, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging(LoggingConfig())
    with trace_search({}) as trace:
        response = trace.failure(error)
    assert response.error.code == code
    assert response.error.trace_id == trace.trace_id
    output = capsys.readouterr().err
    assert (
        f"ERROR trace_id={trace.trace_id} search_logs failed code={code} elapsed_ms="
        in output
    )
    assert "private" not in output + response.model_dump_json()


def test_invalid_page_size() -> None:
    configure_logging(LoggingConfig())
    request = SearchRequest(
        begin="2026-01-01T00:00:00Z", end="2026-01-02T00:00:00Z", page_size=1001
    )
    with trace_search({}) as trace:
        with pytest.raises(ValueError) as caught:
            request.effective_page_size(LimitsConfig())
        assert trace.failure(caught.value).error.code == "INVALID_REQUEST"


@pytest.mark.asyncio
async def test_concurrent_validation_failures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(LoggingConfig(level="DEBUG"))

    async def invalid(text: str) -> str:
        params = {"text": text, "cursor": "private-token"}
        with trace_search(params) as trace:
            await asyncio.sleep(0)
            with pytest.raises(ValidationError) as caught:
                SearchRequest.model_validate(params)
            response = trace.failure(caught.value)
            assert response.error.code == "INVALID_REQUEST"
            assert "private" not in response.model_dump_json()
            return response.error.trace_id

    ids = await asyncio.gather(invalid("alpha"), invalid("beta"))
    assert len(set(ids)) == 2
    lines = capsys.readouterr().err.splitlines()
    for name, trace_id in zip(("alpha", "beta"), ids, strict=True):
        assert UUID(trace_id).version == 4
        debug, failure = [line for line in lines if trace_id in line]
        assert name in debug and "INVALID_REQUEST" in failure
    assert "private" not in "".join(lines)


def test_trace_cleanup_after_exception(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(LoggingConfig())
    with pytest.raises(RuntimeError), trace_search({}):
        raise RuntimeError
    logging.getLogger("aclorf.server").info("shutdown")
    assert "trace_id=- shutdown" in capsys.readouterr().err


def test_reconfigure_changes_level_without_duplicate_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(LoggingConfig(level="DEBUG"))
    configure_logging(LoggingConfig(level="WARNING"))
    with trace_search({"text": "query"}) as trace:
        trace.failure(RuntimeError("private"))
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1
    assert "ERROR" in lines[0] and "query" not in lines[0]


def test_unexpected_error_debug_locations(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(LoggingConfig(level="DEBUG"))
    with trace_search({}) as trace:
        try:
            raise RuntimeError("private-message") from ValueError("private-cause")
        except RuntimeError as error:
            response = trace.failure(error)
    output = capsys.readouterr().err
    (diagnostic,) = [
        line for line in output.splitlines() if "unexpected exception=" in line
    ]
    assert f"DEBUG trace_id={response.error.trace_id}" in diagnostic
    assert "RuntimeError" in diagnostic and "test_observability.py:" in diagnostic
    assert "test_unexpected_error_debug_locations" in diagnostic
    assert "private" not in output + response.model_dump_json()
    assert "RuntimeError" not in response.model_dump_json()


def test_known_error_has_no_debug_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(LoggingConfig(level="DEBUG"))
    with trace_search({}) as trace:
        trace.failure(CloudWatchError("AccessDeniedException"))
    assert "traceback=" not in capsys.readouterr().err
