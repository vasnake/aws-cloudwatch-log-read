"""Transport-independent search inputs and page data."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aclorf.config import LimitsConfig

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MILLISECOND = timedelta(milliseconds=1)
MAX_PATTERN_LENGTH = 1024
UtcTimestamp = Annotated[
    str,
    Field(
        pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,3})?Z$"
    ),
]
NonEmpty = Annotated[str, Field(min_length=1)]


def literal_pattern(text: str) -> str:
    """Encode an ASCII substring as a CloudWatch regex with no active operators."""
    if not text or not text.isascii():
        raise ValueError("text must be a nonempty ASCII substring")
    body = "".join(c if c.isalnum() else f"\\x{ord(c):02X}" for c in text)
    if len(body) + 2 > MAX_PATTERN_LENGTH:
        raise ValueError("Encoded text exceeds the 1024-character filter limit")
    return f"%{body}%"


class PageSizeError(ValueError):
    """Requested page size exceeds the configured instance limit."""


class SearchRequest(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", hide_input_in_errors=True
    )

    begin: UtcTimestamp
    end: UtcTimestamp
    text: NonEmpty | None = Field(default=None, max_length=MAX_PATTERN_LENGTH - 2)
    filter_pattern: NonEmpty | None = Field(default=None, max_length=MAX_PATTERN_LENGTH)
    stream: NonEmpty | None = None
    stream_prefix: NonEmpty | None = None
    page_size: int | None = Field(default=None, gt=0, le=10_000)
    cursor: NonEmpty | None = None

    @model_validator(mode="after")
    def validate_query(self) -> Self:
        if self.stream is not None and self.stream_prefix is not None:
            raise ValueError("Choose either stream or stream_prefix")
        if self.text is not None and self.filter_pattern is not None:
            raise ValueError("Choose either text or filter_pattern")
        if self.text is not None:
            literal_pattern(self.text)
        begin = datetime.fromisoformat(self.begin)
        if begin < EPOCH:
            raise ValueError("begin must be on or after 1970-01-01T00:00:00Z")
        if datetime.fromisoformat(self.end) <= begin:
            raise ValueError("end must be later than begin")
        return self

    def effective_page_size(self, limits: LimitsConfig) -> int:
        if self.page_size is None:
            return limits.default_page_size
        if self.page_size > limits.max_page_size:
            raise PageSizeError(
                f"page_size exceeds the configured maximum of {limits.max_page_size}"
            )
        return self.page_size

    def inclusive_bounds_ms(self) -> tuple[int, int]:
        """Convert [begin, end) to inclusive epoch milliseconds without floats."""
        start = (datetime.fromisoformat(self.begin) - EPOCH) // MILLISECOND
        stop = (datetime.fromisoformat(self.end) - EPOCH) // MILLISECOND
        return start, stop - 1

    def message_pattern(self) -> str | None:
        return (
            literal_pattern(self.text) if self.text is not None else self.filter_pattern
        )


@dataclass(frozen=True)
class LogEvent:
    timestamp_ms: int
    stream_name: str
    message: str


class PageEvent(BaseModel):
    timestamp: UtcTimestamp
    stream: int
    message: str


class SearchPage(BaseModel):
    streams: dict[str, str]
    events: list[PageEvent]
    next_cursor: str | None

    @classmethod
    def from_events(cls, events: Iterable[LogEvent], next_cursor: str | None) -> Self:
        stream_ids: dict[str, int] = {}
        rows = []
        for event in events:
            stream_id = stream_ids.setdefault(event.stream_name, len(stream_ids) + 1)
            instant = EPOCH + timedelta(milliseconds=event.timestamp_ms)
            rows.append(
                PageEvent(
                    timestamp=instant.isoformat(timespec="milliseconds").replace(
                        "+00:00", "Z"
                    ),
                    stream=stream_id,
                    message=event.message,
                )
            )
        return cls(
            streams={str(i): name for name, i in stream_ids.items()},
            events=rows,
            next_cursor=next_cursor,
        )
