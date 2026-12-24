# Phishing Detector

Scans an email (`.eml` or plain text) for phishing indicators and prints a risk score, a verdict and the reasons.

## Run the web app

Needs Docker Desktop.

```bash
cp .env.example .env   # then set DB_PASSWORD to any local password
docker compose up --build
```

Open http://127.0.0.1:8000 and upload a file from `samples/`.

| Path | Purpose |
|---|---|
| `/` | Upload an email |
| `/history` | Latest scans, read from PostgreSQL |
| `/health` | Is the server alive? Does not check the database |
| `/ready` | Can the server reach the database? |

When the database is down, scanning still works and the page says that the scan was not saved.

## Run the CLI

Uses only the Python standard library.

```bash
python3 cli.py scan samples/phishing_paypal.eml
python3 cli.py history
```

## Test

```bash
docker compose run --build --rm tests
```

This runs every test, including the ones that need a real PostgreSQL.

## Operations

- [Runbook](docs/runbook.md): failures we caused on purpose, what they looked like and how they were repaired
- [Screenshots](docs/screenshots/README.md) of the dashboard, the servers and the app
- `scripts/load_test.sh`: send load to the site on AWS

## How the score works

- Every indicator has a weight, listed in `detector/scoring.py`.
- An indicator counts once, and each category (links, sender, attachments, wording, history) has a maximum.
- 0-29 is clean, 30-59 is suspicious, 60 and above is phishing.
- One category alone never reaches the phishing verdict.

## Safety

- Links are never opened and attachments are never executed or unpacked.
- Uploads are limited to 5 MB.
- The history keeps the sender, subject, hash, score and findings, not the email body.
