#!/bin/bash
# Send steady load to the site to watch the graphs and the automatic scaling.
# Usage: scripts/load_test.sh [seconds] [parallel connections]
set -euo pipefail
cd "$(dirname "$0")/.."

DURATION=${1:-300}
CONNECTIONS=${2:-50}
URL=$(terraform -chdir=infra/app output -raw url)

echo "Sending load to $URL/history for $DURATION seconds with $CONNECTIONS connections"
# -k reuses connections, -l accepts pages of different length, -r continues after an error
ab -q -k -l -r -t "$DURATION" -n 10000000 -c "$CONNECTIONS" "$URL/history" |
  grep -E 'Complete requests|Failed requests|Non-2xx|Requests per second|  (50|95|99)%'
