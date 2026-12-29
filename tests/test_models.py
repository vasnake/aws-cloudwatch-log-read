import pytest
from pydantic import ValidationError

from aclorf.config import LimitsConfig
from aclorf.models import LogEvent, SearchPage, SearchRequest

BEGIN = "1970-01-01T00:00:00Z"
END = "1970-01-01T00:00:01Z"


def test_exclusive_end_and_fractional_precision() -> None:
    assert SearchRequest(begin=BEGIN, end=END).inclusive_bounds_ms() == (0, 999)
    request = SearchRequest(
        begin="1970-01-01T00:00:00.1Z", end="1970-01-01T00:00:00.101Z"
    )
    assert request.inclusive_bounds_ms() == (100, 100)
    midnight = SearchRequest(
        begin="2024-02-29T23:59:59.99Z", end="2024-03-01T00:00:00Z"
    )
    assert midnight.inclusive_bounds_ms() == (1709251199990, 1709251199999)


@pytest.mark.parametrize(
    "changes",
    [
        {"begin": "1969-12-31T23:59:59Z"},
        {"begin": "1970-01-01T00:00:00"},
        {"begin": "1970-01-01T00:00:00+00:00"},
        {"end": "1970-01-01T00:00:01.0001Z"},
        {"end": "2025-02-29T00:00:00Z"},
        {"begin": END},
        {"begin": "1970-01-01T00:00:02Z"},
        {"text": "a", "filter_pattern": "b"},
        {"stream": "one", "stream_prefix": "o"},
        {"text": ""},
        {"text": "é"},
        {"text": "." * 256},
        {"filter_pattern": "a" * 1025},
        {"filter_pattern": ""},
        {"stream": ""},
        {"stream_prefix": ""},
        {"cursor": ""},
        {"log_group": "other"},
        {"logGroupName": "other"},
        {"page_size": 0},
        {"page_size": True},
        {"page_size": "10"},
        {"page_size": 10001},
    ],
)
def test_invalid_query(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SearchRequest.model_validate({"begin": BEGIN, "end": END, **changes})


@pytest.mark.parametrize("field", ["begin", "end"])
def test_required_bounds(field: str) -> None:
    with pytest.raises(ValidationError):
        SearchRequest.model_validate({field: BEGIN})


def test_page_size_uses_instance_limits() -> None:
    limits = LimitsConfig(default_page_size=10, max_page_size=20)
    request = SearchRequest(begin=BEGIN, end=END)
    assert request.effective_page_size(limits) == 10
    assert request.message_pattern() is None
    explicit = SearchRequest(begin=BEGIN, end=END, page_size=20)
    assert explicit.effective_page_size(limits) == 20
    with pytest.raises(ValueError, match="maximum"):
        SearchRequest(begin=BEGIN, end=END, page_size=21).effective_page_size(limits)


@pytest.mark.parametrize(
    ("text", "pattern"),
    [
        ("tepSenso", "%tepSenso%"),
        ("EmrStepSensor.*execute", r"%EmrStepSensor\x2E\x2Aexecute%"),
        ("'aws_default'", r"%\x27aws\x5Fdefault\x27%"),
        ("{a:1} + (%)", r"%\x7Ba\x3A1\x7D\x20\x2B\x20\x28\x25\x29%"),
        ("\\", r"%\x5C%"),
        ("." * 255 + "ab", "%" + r"\x2E" * 255 + "ab%"),
    ],
)
def test_literal_search(text: str, pattern: str) -> None:
    query = SearchRequest(begin=BEGIN, end=END, text=text, stream="one")
    assert query.message_pattern() == pattern


def test_native_pattern_and_cursor_are_opaque() -> None:
    pattern = "%WARNING|UP_FOR_RESCHEDULE%"
    request = SearchRequest(
        begin=BEGIN,
        end=END,
        filter_pattern=pattern,
        stream_prefix="dag_id=x/",
        cursor="a+b/=",
    )
    assert request.message_pattern() == pattern
    assert request.cursor == "a+b/="


def test_page_preserves_order_and_messages() -> None:
    message = "  [timestamp] ERROR\n\tline two\r\n"
    page = SearchPage.from_events(
        [LogEvent(0, "b", message), LogEvent(0, "a", ""), LogEvent(123, "b", "é")],
        "next",
    )
    assert page.model_dump(mode="json") == {
        "streams": {"1": "b", "2": "a"},
        "events": [
            {"timestamp": "1970-01-01T00:00:00.000Z", "stream": 1, "message": message},
            {"timestamp": "1970-01-01T00:00:00.000Z", "stream": 2, "message": ""},
            {"timestamp": "1970-01-01T00:00:00.123Z", "stream": 1, "message": "é"},
        ],
        "next_cursor": "next",
    }
    assert SearchPage.from_events([LogEvent(124, "a", "end")], None).streams == {
        "1": "a"
    }


@pytest.mark.parametrize("cursor", [None, "next"])
def test_empty_page(cursor: str | None) -> None:
    assert SearchPage.from_events([], cursor).model_dump() == {
        "events": [],
        "streams": {},
        "next_cursor": cursor,
    }
