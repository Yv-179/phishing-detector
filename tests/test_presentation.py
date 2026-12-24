"""Tests for the texts and groups on the result page."""

from app.presentation import CATEGORIES, LABELS, VERDICTS, build_report
from detector.scoring import CATEGORY_MAX, WEIGHTS, verdict_for


def test_everything_the_detector_reports_has_a_text():
    assert LABELS.keys() == WEIGHTS.keys()
    assert CATEGORIES.keys() == CATEGORY_MAX.keys()
    assert VERDICTS.keys() == {verdict_for(score) for score in range(101)}


def test_report_groups_indicators_and_applies_the_maximum():
    report = build_report([
        {"indicator": "url_shortener", "detail": "https://bit.ly/a"},
        {"indicator": "url_shortener", "detail": "https://bit.ly/b"},
        {"indicator": "url_shortener", "detail": "https://bit.ly/b"},
        {"indicator": "lookalike_sender", "detail": "paypa1.com"},
        {"indicator": "dmarc_fail", "detail": "fail"},
    ])
    assert [(part.key, part.points, part.start) for part in report] == [("sender", 45, 0), ("links", 15, 45)]
    assert [item.weight for item in report[0].indicators] == [30, 25]
    assert report[1].indicators[0].details == ["https://bit.ly/a", "https://bit.ly/b"]


def test_empty_report():
    assert build_report([]) == []
