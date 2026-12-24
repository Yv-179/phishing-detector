"""Where the database password comes from: an environment variable or AWS Secrets Manager."""

import json
from collections.abc import Callable

from app.config import Settings


def password_source(settings: Settings) -> Callable[[], str]:
    """Return a function that gives the current password.

    The connection pool calls it for every new connection. RDS rotates the password
    every 7 days, so a value read once at startup would stop working.
    """
    if settings.db_secret_arn is None:
        return lambda: settings.db_password

    import boto3  # only needed on AWS
    from botocore.config import Config

    client = boto3.client(
        "secretsmanager",
        config=Config(connect_timeout=3, read_timeout=3, retries={"total_max_attempts": 2}),
    )

    def read_secret() -> str:
        secret = client.get_secret_value(SecretId=settings.db_secret_arn)
        return json.loads(secret["SecretString"])["password"]

    return read_secret
