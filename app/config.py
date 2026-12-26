"""Settings come from environment variables, so one image runs locally and on AWS."""

import os
import socket
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_name: str
    db_user: str
    db_password: str = field(default="", repr=False)  # never print the password
    db_secret_arn: str | None = None  # used instead of db_password on AWS
    db_port: int = 5432
    db_sslmode: str = "verify-full"  # encrypt, and check that this is really our database
    db_sslrootcert: str = "/srv/rds-ca.pem"
    cache_url: str | None = None  # without it, the history is always read from the database
    server_name: str = "local"
    log_file: str | None = None


def load_settings() -> Settings:
    env = os.environ
    if not env.get("DB_SECRET_ARN") and not env.get("DB_PASSWORD"):
        raise RuntimeError("Set DB_SECRET_ARN (on AWS) or DB_PASSWORD (locally)")
    return Settings(
        db_host=env["DB_HOST"],
        db_name=env["DB_NAME"],
        db_user=env["DB_USER"],
        db_password=env.get("DB_PASSWORD", ""),
        db_secret_arn=env.get("DB_SECRET_ARN") or None,
        db_port=int(env.get("DB_PORT", "5432")),
        db_sslmode=env.get("DB_SSLMODE", Settings.db_sslmode),
        cache_url=env.get("CACHE_URL") or None,
        server_name=env.get("SERVER_NAME") or socket.gethostname(),
        log_file=env.get("LOG_FILE") or None,
    )
