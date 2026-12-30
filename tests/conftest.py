import logging
from collections.abc import Iterator

import pytest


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
