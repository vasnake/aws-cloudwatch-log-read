"""Console logging and request-local tracing for aclorf."""

import json
import logging
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from traceback import walk_tb
from uuid import uuid4

from aclorf.config import LoggingConfig
from aclorf.errors import ErrorResponse, error_response
from aclorf.models import SearchPage, SearchRequest

_logger = logging.getLogger("aclorf")
_trace_id = ContextVar("trace_id", default="-")


class _TraceFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.trace_id = _trace_id.get()
        return True


def configure_logging(config: LoggingConfig) -> None:
    """Configure only the application logger, leaving SDK wire logs off."""
    handler = logging.StreamHandler()
    handler.addFilter(_TraceFilter())
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s trace_id=%(trace_id)s %(message)s")
    )
    for previous in _logger.handlers[:]:
        _logger.removeHandler(previous)
        previous.close()
    _logger.addHandler(handler)
    _logger.setLevel(config.level)
    _logger.propagate = False


def _log_parameters(params: Mapping[str, object]) -> None:
    # Called before validation. Never serialize unknown keys or nested objects.
    fields = {
        key: value
        for key, value in params.items()
        if key in SearchRequest.model_fields
        and key != "cursor"
        and isinstance(value, (str, int))
    }
    fields["has_cursor"] = params.get("cursor") is not None
    _logger.debug("search_logs parameters=%s", json.dumps(fields, ensure_ascii=True))


def _log_unexpected_error(error: Exception) -> None:
    # Raw tracebacks can expose messages, chained exceptions and source text.
    locations = [
        f"{Path(frame.f_code.co_filename).name}:{line} in {frame.f_code.co_name}"
        for frame, line in walk_tb(error.__traceback__)
    ]
    _logger.debug(
        "search_logs unexpected exception=%s traceback=%s",
        type(error).__qualname__,
        json.dumps(locations),
    )


@dataclass(frozen=True)
class SearchTrace:
    trace_id: str
    started: float

    def success(self, page: SearchPage) -> SearchPage:
        _logger.info(
            "search_logs completed events=%d elapsed_ms=%.1f",
            len(page.events),
            (perf_counter() - self.started) * 1000,
        )
        return page

    def failure(self, error: Exception) -> ErrorResponse:
        response = error_response(error, self.trace_id)
        _logger.error(
            "search_logs failed code=%s elapsed_ms=%.1f",
            response.error.code,
            (perf_counter() - self.started) * 1000,
        )
        if response.error.code == "INTERNAL_ERROR" and _logger.isEnabledFor(
            logging.DEBUG
        ):
            _log_unexpected_error(error)
        return response


@contextmanager
def trace_search(params: Mapping[str, object]) -> Generator[SearchTrace]:
    """Enter before validation and finish with success() or failure() in scope."""
    trace = SearchTrace(str(uuid4()), perf_counter())
    token = _trace_id.set(trace.trace_id)
    try:
        if _logger.isEnabledFor(logging.DEBUG):
            _log_parameters(params)
        yield trace
    finally:
        _trace_id.reset(token)
