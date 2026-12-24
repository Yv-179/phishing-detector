CREATE TABLE IF NOT EXISTS scans (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scanned_at TIMESTAMPTZ NOT NULL,
    sha256     CHAR(64)    NOT NULL,
    sender     TEXT        NOT NULL,
    subject    TEXT        NOT NULL,
    score      SMALLINT    NOT NULL CHECK (score BETWEEN 0 AND 100),
    verdict    TEXT        NOT NULL CHECK (verdict IN ('clean', 'suspicious', 'phishing')),
    findings   JSONB       NOT NULL
);

-- Supports the "was this sender flagged before" check
CREATE INDEX IF NOT EXISTS scans_phishing_sender ON scans (sender) WHERE verdict = 'phishing';
