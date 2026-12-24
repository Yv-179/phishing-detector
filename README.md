# Phishing Detector

Scans an email (`.eml` or plain text) for phishing indicators and prints a risk score, a verdict and the reasons.

## Run

```bash
python3 cli.py scan samples/phishing_paypal.eml
python3 cli.py history
```

The CLI uses only the Python standard library.

## Test

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

## How the score works

- Every indicator has a weight, listed in `detector/scoring.py`.
- An indicator counts once, and each category (links, sender, attachments, wording, history) has a maximum.
- 0-29 is clean, 30-59 is suspicious, 60 and above is phishing.
- One category alone never reaches the phishing verdict.

## Safety

- Links are never opened and attachments are never executed or unpacked.
- The history keeps the sender, subject, hash, score and findings, not the email body.
