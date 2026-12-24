"""JSON logs, one object per line, so CloudWatch can filter by field."""

import json
import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

logger = logging.getLogger("phishing")


class JsonFormatter(logging.Formatter):
    def __init__(self, server_name: str) -> None:
        super().__init__()
        self._server_name = server_name

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "server": self._server_name,
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def setup_logging(server_name: str, log_file: str | None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        handlers.append(
            RotatingFileHandler(log_file, maxBytes=10_000_000, backupCount=3, encoding="utf-8")
        )
    for handler in handlers:
        handler.setFormatter(JsonFormatter(server_name))
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
    # Failed connection attempts are reported by our own events, without the flood
    logging.getLogger("psycopg.pool").setLevel(logging.ERROR)


def log(level: int, event: str, *, exc_info: bool = False, **fields) -> None:
    logger.log(level, event, extra={"fields": fields}, exc_info=exc_info)
