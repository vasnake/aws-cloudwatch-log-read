"""Read one CloudWatch Logs page per search using a startup-bound client."""

from dataclasses import dataclass, field
from typing import Protocol, TypedDict

from botocore.exceptions import BotoCoreError, ClientError

from aclorf.config import LimitsConfig
from aclorf.models import LogEvent, SearchPage, SearchRequest


class _Event(TypedDict):
    timestamp: int
    logStreamName: str
    message: str


class _Page(TypedDict, total=False):
    events: list[_Event]
    nextToken: str


class LogsClient(Protocol):
    def filter_log_events(self, **kwargs: object) -> _Page: ...


class CloudWatchError(Exception):
    """Carry the AWS failure category without the SDK's raw diagnostic text."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__("CloudWatch Logs request failed")


def filter_parameters(
    query: SearchRequest, group: str, limits: LimitsConfig
) -> dict[str, object]:
    start, end = query.inclusive_bounds_ms()
    params: dict[str, object] = {
        "logGroupName": group,
        "startTime": start,
        "endTime": end,
        "limit": query.effective_page_size(limits),
    }
    if (pattern := query.message_pattern()) is not None:
        params["filterPattern"] = pattern
    if query.stream is not None:
        params["logStreamNames"] = [query.stream]
    if query.stream_prefix is not None:
        params["logStreamNamePrefix"] = query.stream_prefix
    if query.cursor is not None:
        params["nextToken"] = query.cursor
    return params


@dataclass(frozen=True)
class CloudWatchReader:
    client: LogsClient = field(repr=False)
    log_group: str
    limits: LimitsConfig

    def search(self, query: SearchRequest) -> SearchPage:
        params = filter_parameters(query, self.log_group, self.limits)
        try:
            page = self.client.filter_log_events(**params)
        except ClientError as error:
            raise CloudWatchError(error.response["Error"]["Code"]) from None
        except BotoCoreError as error:
            raise CloudWatchError(type(error).__name__) from None

        events = (
            LogEvent(event["timestamp"], event["logStreamName"], event["message"])
            for event in page.get("events", [])
        )
        return SearchPage.from_events(events, page.get("nextToken"))
