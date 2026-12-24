"""Tests for the Lambda function of the Gmail add-on."""

import base64
import json
from pathlib import Path

from gmail_api.handler import handler

RAW = (Path(__file__).parent.parent / "samples" / "phishing_paypal.eml").read_bytes()


def test_report_for_a_binary_body():
    # API Gateway sends message/rfc822 to Lambda as base64
    response = handler({"body": base64.b64encode(RAW).decode(), "isBase64Encoded": True}, None)
    report = json.loads(response["body"])
    assert response["statusCode"] == 200
    assert (report["verdict"], report["score"], report["title"]) == ("phishing", 100, "Likely phishing")
    assert report["categories"][0]["indicators"][0]["label"]


def test_text_body_gives_the_same_score():
    response = handler({"body": RAW.decode(), "isBase64Encoded": False}, None)
    assert json.loads(response["body"])["score"] == 100


def test_empty_body_is_rejected():
    assert handler({}, None)["statusCode"] == 400


def test_log_has_no_private_details(capsys):
    handler({"body": RAW.decode()}, None)
    log = capsys.readouterr().out
    assert json.loads(log)["verdict"] == "phishing"
    assert "paypa1" not in log and "Urgent" not in log
