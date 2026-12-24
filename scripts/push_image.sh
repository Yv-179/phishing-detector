#!/bin/bash
# Build the production image, push it to ECR and tell Terraform which version to run.
set -euo pipefail
cd "$(dirname "$0")/.."

# The tag is the Git commit, so uncommitted changes would make it a lie
if [[ -n "$(git status --porcelain -- app detector Dockerfile requirements.txt)" ]]; then
  echo "Commit the changes in app/, detector/, Dockerfile and requirements.txt first." >&2
  exit 1
fi

base_output() { terraform -chdir=infra/base output -raw "$1"; }
REPOSITORY=$(base_output ecr_repository_url)
REGION=$(base_output region)
PROFILE=$(base_output aws_profile)
TAG=$(git rev-parse --short HEAD)

aws ecr get-login-password --region "$REGION" --profile "$PROFILE" |
  docker login --username AWS --password-stdin "${REPOSITORY%%/*}"

if aws ecr describe-images --region "$REGION" --profile "$PROFILE" \
  --repository-name "${REPOSITORY#*/}" --image-ids imageTag="$TAG" >/dev/null 2>&1; then
  echo "Image $TAG is already in ECR."
else
  docker build --platform linux/arm64 --provenance=false --target production --tag "$REPOSITORY:$TAG" .
  docker push "$REPOSITORY:$TAG"
fi

echo "image_tag = \"$TAG\"" > infra/app/image.auto.tfvars
echo "Ready to deploy $TAG: terraform -chdir=infra/app apply"
