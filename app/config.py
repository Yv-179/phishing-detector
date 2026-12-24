"""Settings come from environment variables, so one image runs locally and on AWS."""

import os
import socket
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_name: str
    db_user: str
    db_password: str = field(repr=False)  # never print the password
    db_port: int = 5432
    db_sslmode: str = "require"
    server_name: str = "local"
    log_file: str | None = None


def load_settings() -> Settings:
    env = os.environ
    return Settings(
        db_host=env["DB_HOST"],
        db_name=env["DB_NAME"],
        db_user=env["DB_USER"],
        db_password=env["DB_PASSWORD"],
        db_port=int(env.get("DB_PORT", "5432")),
        db_sslmode=env.get("DB_SSLMODE", "require"),
        server_name=env.get("SERVER_NAME") or socket.gethostname(),
        log_file=env.get("LOG_FILE") or None,
    )
