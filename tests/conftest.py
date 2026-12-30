import logging
import os
from collections.abc import Iterator
from contextlib import closing

import boto3
import pytest
from botocore.stub import Stubber

from aclorf.cloudwatch import LogsClient


@pytest.fixture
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


@pytest.fixture
def stubbed_logs(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[LogsClient, Stubber]]:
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
        yield client, stub
        stub.assert_no_pending_responses()
