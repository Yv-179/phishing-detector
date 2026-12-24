"""Command line interface.

python3 cli.py scan samples/phishing_paypal.eml
python3 cli.py history
"""

import argparse
import json
import sys
from pathlib import Path

from detector.analyzer import ScanResult, analyze
from detector.history import FileHistory
from detector.scoring import WEIGHTS

DEFAULT_HISTORY = Path(__file__).parent / "data" / "history.jsonl"

VERDICT_TEXT = {
    "phishing": "LIKELY PHISHING",
    "suspicious": "SUSPICIOUS - check before you trust it",
    "clean": "NO STRONG PHISHING SIGNS",
}


def main() -> int:
    args = _parse_args()
    history = FileHistory(args.history_file)

    if args.command == "history":
        for record in history.recent(args.limit):
            print(
                f"{record['scanned_at']}  {record['score']:>3}  {record['verdict']:<10}  "
                f"{record['sender'] or '(no sender)'}  {record['subject']}"
            )
        return 0

    try:
        raw = args.file.read_bytes()
    except OSError as error:
        print(f"Cannot read {args.file}: {error.strerror}", file=sys.stderr)
        return 2

    result = analyze(raw, history)
    history.add(result.to_dict())
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        _print_result(result)
    return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scan an email for phishing indicators")
    parser.add_argument("--history-file", type=Path, default=DEFAULT_HISTORY)
    commands = parser.add_subparsers(dest="command", required=True)

    scan = commands.add_parser("scan", help="scan one .eml or .txt file")
    scan.add_argument("file", type=Path)
    scan.add_argument("--json", action="store_true", help="print the result as JSON")

    show = commands.add_parser("history", help="show the latest scans")
    show.add_argument("--limit", type=int, default=20)
    return parser.parse_args()


def _print_result(result: ScanResult) -> None:
    print(f"Verdict: {VERDICT_TEXT[result.verdict]}")
    print(f"Score:   {result.score}/100")
    print(f"From:    {result.sender or '(no sender)'}")
    print(f"Subject: {result.subject or '(no subject)'}")
    print("\nIndicators:" if result.findings else "\nNo indicators found.")
    for finding in result.findings:
        category, weight = WEIGHTS[finding.indicator]
        print(f"  [{category}] {finding.indicator} (+{weight}): {finding.detail}")


if __name__ == "__main__":
    sys.exit(main())
