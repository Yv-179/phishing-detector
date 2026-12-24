"""Scan history in a local JSON Lines file. Used by the CLI; the web app uses PostgreSQL."""

import json
from pathlib import Path


class FileHistory:
    def __init__(self, path: Path) -> None:
        self._path = path

    def add(self, record: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def recent(self, limit: int = 20) -> list[dict]:
        """Return the newest scans first."""
        return self._read()[-limit:][::-1] if limit > 0 else []

    def was_flagged_before(self, sender: str, sha256: str) -> bool:
        """True if another email from this sender got a phishing verdict.

        The same email (same hash) is ignored, so scanning a file twice gives the same score.
        """
        return any(
            record["sender"] == sender
            and record["verdict"] == "phishing"
            and record["sha256"] != sha256
            for record in self._read()
        )

    def _read(self) -> list[dict]:
        if not self._path.exists():
            return []
        lines = self._path.read_text(encoding="utf-8").split("\n")
        return [json.loads(line) for line in lines if line]
