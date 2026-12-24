FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY detector detector
COPY app app

# Used only by "docker compose run tests"
FROM base AS test
COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY samples samples
COPY tests tests
CMD ["pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS production
RUN useradd --system --uid 10001 app
USER app
EXPOSE 8000
# Our own JSON request log replaces the uvicorn access log
CMD ["uvicorn", "app.main:build_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
