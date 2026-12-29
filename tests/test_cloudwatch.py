import os
from collections.abc import Iterator
from contextlib import closing
from traceback import format_exception
from unittest.mock import Mock

import boto3
import pytest
from botocore.exceptions import EndpointConnectionError
from botocore.stub import Stubber

from aclorf.cloudwatch import CloudWatchError, CloudWatchReader
from aclorf.config import LimitsConfig
from aclorf.models import SearchRequest

GROUP = "configured-group"
LIMITS = LimitsConfig(default_page_size=15, max_page_size=50)
BASE = {"logGroupName": GROUP, "startTime": 500, "endTime": 1999, "limit": 15}


def query(**options: object) -> SearchRequest:
    return SearchRequest.model_validate(
        {
            "begin": "1970-01-01T00:00:00.500Z",
            "end": "1970-01-01T00:00:02Z",
            **options,
        }
    )


@pytest.fixture
def backend(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[CloudWatchReader, Stubber]]:
    # Keep host profiles and credential providers out of the test session.
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_PROFILE", raising=False)
    session = boto3.Session(
        aws_access_key_id="offline",
        aws_secret_access_key="test-secret",
        region_name="us-east-1",
    )
    with closing(session.client("logs")) as client, Stubber(client) as stub:
        yield CloudWatchReader(client, GROUP, LIMITS), stub
        stub.assert_no_pending_responses()


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, {}),
        ({"text": "foo.bar"}, {"filterPattern": r"%foo\x2Ebar%"}),
        ({"filter_pattern": "%WARNING|ERROR%"}, {"filterPattern": "%WARNING|ERROR%"}),
        ({"stream": "task/run"}, {"logStreamNames": ["task/run"]}),
        ({"stream_prefix": "task/"}, {"logStreamNamePrefix": "task/"}),
        (
            {"stream": "task/run", "text": "a b", "page_size": 50},
            {"logStreamNames": ["task/run"], "filterPattern": r"%a\x20b%", "limit": 50},
        ),
    ],
)
def test_exact_request(
    backend: tuple[CloudWatchReader, Stubber],
    options: dict[str, object],
    expected: dict[str, object],
) -> None:
    reader, stub = backend
    stub.add_response("filter_log_events", {"events": []}, BASE | expected)
    page = reader.search(query(**options))
    assert page.events == []
    assert page.next_cursor is None


def test_resume_empty_page_and_preserve_messages(
    backend: tuple[CloudWatchReader, Stubber],
) -> None:
    reader, stub = backend
    token = "opaque+/="
    params = BASE | {"logStreamNamePrefix": "task/", "limit": 2}
    stub.add_response("filter_log_events", {"events": [], "nextToken": token}, params)
    message = "error\n" + "x" * 100_000
    stub.add_response(
        "filter_log_events",
        {
            "events": [
                {
                    "timestamp": 501,
                    "message": message,
                    "logStreamName": "task/b",
                    "eventId": "private-id",
                    "ingestionTime": 800,
                },
                {"timestamp": 501, "message": "  second\n", "logStreamName": "task/a"},
            ]
        },
        params | {"nextToken": token},
    )

    first = reader.search(query(stream_prefix="task/", page_size=2))
    assert first.events == [] and first.next_cursor == token
    last = reader.search(
        query(stream_prefix="task/", page_size=2, cursor=first.next_cursor)
    )
    assert last.model_dump() == {
        "streams": {"1": "task/b", "2": "task/a"},
        "events": [
            {"timestamp": "1970-01-01T00:00:00.501Z", "stream": 1, "message": message},
            {
                "timestamp": "1970-01-01T00:00:00.501Z",
                "stream": 2,
                "message": "  second\n",
            },
        ],
        "next_cursor": None,
    }


def test_invalid_limit_skips_aws(backend: tuple[CloudWatchReader, Stubber]) -> None:
    reader, _ = backend
    with pytest.raises(ValueError, match="maximum"):
        reader.search(query(page_size=51))


def test_service_error(
    backend: tuple[CloudWatchReader, Stubber], caplog: pytest.LogCaptureFixture
) -> None:
    reader, stub = backend
    stub.add_client_error(
        "filter_log_events",
        "AccessDeniedException",
        "private-message test-secret",
        expected_params=BASE,
    )
    with pytest.raises(CloudWatchError) as caught:
        reader.search(query())
    assert caught.value.code == "AccessDeniedException"
    diagnostics = "".join(format_exception(caught.value)) + caplog.text
    assert "private-message" not in diagnostics
    assert "test-secret" not in diagnostics


def test_connection_error() -> None:
    client = Mock()
    client.filter_log_events.side_effect = EndpointConnectionError(
        endpoint_url="private-endpoint"
    )
    with pytest.raises(CloudWatchError) as caught:
        CloudWatchReader(client, GROUP, LIMITS).search(query())
    assert caught.value.code == "EndpointConnectionError"
    assert "private-endpoint" not in "".join(format_exception(caught.value))
