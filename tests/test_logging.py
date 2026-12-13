import json
import logging

from app.logging_config import JsonFormatter


def test_log_line_is_valid_json_with_extra_fields():
    record = logging.makeLogRecord(
        {"name": "snip", "levelname": "WARNING", "msg": "hello", "code": "abc123"}
    )
    line = JsonFormatter().format(record)
    data = json.loads(line)
    assert data["level"] == "warning"
    assert data["message"] == "hello"
    assert data["code"] == "abc123"
    assert "timestamp" in data and "service" in data
