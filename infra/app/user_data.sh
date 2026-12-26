#!/bin/bash
# Runs once, on the first boot of each server. Output: /var/log/cloud-init-output.log
set -euo pipefail

dnf install -y docker amazon-cloudwatch-agent
systemctl enable --now docker

# IMDSv2: a token is needed to read the instance details
TOKEN=$(curl -sf -X PUT http://169.254.169.254/latest/api/token \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
metadata() { curl -sf -H "X-aws-ec2-metadata-token: $TOKEN" "http://169.254.169.254/latest/meta-data/$1"; }
SERVER_NAME="$(metadata instance-id) ($(metadata placement/availability-zone))"

# The container runs as user 10001 and writes its log here
install -d -o 10001 -g root -m 750 /var/log/phishing
cat > /etc/logrotate.d/phishing <<'ROTATE'
/var/log/phishing/app.log {
  su root root
  size 50M
  rotate 2
  copytruncate
  missingok
}
ROTATE

aws ecr get-login-password --region ${region} |
  docker login --username AWS --password-stdin ${registry}

docker run -d --name app --restart always \
  --publish ${app_port}:8000 \
  --volume /var/log/phishing:/var/log/phishing \
  --log-opt max-size=10m --log-opt max-file=2 \
  --env AWS_DEFAULT_REGION=${region} \
  --env DB_HOST=${db_host} \
  --env DB_NAME=${db_name} \
  --env DB_USER=${db_user} \
  --env DB_SECRET_ARN='${db_secret_arn}' \
  --env CACHE_URL=${cache_url} \
  --env SERVER_NAME="$SERVER_NAME" \
  --env LOG_FILE=/var/log/phishing/app.log \
  ${image}

# Last on purpose: a monitoring problem must not stop the application from starting
AGENT=/opt/aws/amazon-cloudwatch-agent
cat > $AGENT/etc/config.json <<'CONFIG'
${agent_config}
CONFIG
$AGENT/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:$AGENT/etc/config.json
