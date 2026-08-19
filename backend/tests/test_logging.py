import logging
import sys

from app.core.logging import JsonFormatter


def test_json_formatter_includes_traceback_for_exceptions() -> None:
    formatter = JsonFormatter()
    logger = logging.getLogger("test.json_formatter")
    try:
        raise ValueError("boom")
    except ValueError:
        record = logger.makeRecord(
            logger.name, logging.ERROR, __file__, 0, "unhandled_request_error", (), sys.exc_info()
        )

    formatted = formatter.format(record)

    assert '"message":"unhandled_request_error"' in formatted
    assert '"exception":' in formatted
    assert "ValueError: boom" in formatted


def test_json_formatter_omits_exception_key_without_error() -> None:
    formatter = JsonFormatter()
    logger = logging.getLogger("test.json_formatter")
    record = logger.makeRecord(logger.name, logging.INFO, __file__, 0, "ok", (), None)

    formatted = formatter.format(record)

    assert '"exception":' not in formatted
