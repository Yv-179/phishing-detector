# Alpine has no perl and few system tools, so fewer known vulnerabilities than Debian
FROM python:3.13-alpine AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
# Security fixes that are newer than the base image
RUN apk upgrade --no-cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Certificate authority of RDS in our region, to verify the database server
ADD --chmod=644 https://truststore.pki.rds.amazonaws.com/eu-north-1/eu-north-1-bundle.pem rds-ca.pem
COPY detector detector
COPY app app

# Used only by "docker compose run tests"
FROM base AS test
COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY gmail_api gmail_api
COPY samples samples
COPY tests tests
CMD ["pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS production
RUN adduser -S -u 10001 app
USER app
EXPOSE 8000
# Our own JSON request log replaces the uvicorn access log
# Keep-alive is longer than the 60 seconds of the load balancer. Otherwise the server could
# close a connection just as the load balancer reuses it, and users would get a 502.
# Two processes, because one Python process mostly uses one of the two CPU cores.
CMD ["uvicorn", "app.main:build_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--timeout-keep-alive", "65", "--workers", "2"]
