"""Lambda function: raw email in, JSON report out.

It uses the same detector as the website. These are real private emails, so nothing about
them is saved, and the log contains only the hash and the result.
"""

import base64
import json
from dataclasses import asdict

from app.presentation import VERDICTS, build_report
from detector.analyzer import analyze


def handler(event: dict, _context: object) -> dict:
    body = event.get("body") or ""
    raw = base64.b64decode(body) if event.get("isBase64Encoded") else body.encode()
    if not raw.strip():
        return _response(400, {"error": "The email is empty."})

    result = analyze(raw)
    print(json.dumps({
        "level": "INFO", "event": "scan", "source": "gmail",
        "sha256": result.sha256, "score": result.score, "verdict": result.verdict,
    }))
    return _response(200, {
        "score": result.score,
        "verdict": result.verdict,
        **VERDICTS[result.verdict],
        "categories": [asdict(part) for part in build_report(result.to_dict()["findings"])],
    })


def _response(status: int, content: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(content, ensure_ascii=False),
    }
