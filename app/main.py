"""FastAPI application: upload an email, see the result, browse the history."""

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException

from app.cache import History, connect
from app.config import load_settings
from app.db import Database, DatabaseUnavailable
from app.logs import log, setup_logging
from app.passwords import password_source
from app.presentation import CATEGORIES, VERDICTS, build_report
from detector.analyzer import analyze
from detector.scoring import CATEGORY_MAX, PHISHING_THRESHOLD, SUSPICIOUS_THRESHOLD

BASE = Path(__file__).parent
MAX_EMAIL_BYTES = 5 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_EMAIL_BYTES + 10_000  # room for the form around the file
MAX_ID = 2**63 - 1
CHECK_SECONDS = 20

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def build_app() -> FastAPI:
    """Entry point for uvicorn."""
    settings = load_settings()
    setup_logging(settings.server_name, settings.log_file)
    database = Database(settings, password_source(settings))
    cache = connect(settings.cache_url) if settings.cache_url else None
    return create_app(database, settings.server_name, cache)


def create_app(database: Database, server_name: str, cache=None) -> FastAPI:
    saved_scans = History(database, cache)

    def check_dependencies() -> None:
        try:
            database.ping()
        except DatabaseUnavailable as error:
            log(logging.ERROR, "database_unavailable", path="background check", reason=str(error))
        saved_scans.ping()

    async def keep_checking() -> None:
        """Report a failure even when nobody uses the site. The alarms count these events."""
        while True:
            await asyncio.sleep(CHECK_SECONDS)
            try:
                await asyncio.to_thread(check_dependencies)
            except Exception:  # one bad check must not stop the next ones
                log(logging.ERROR, "unhandled_error", exc_info=True, path="background check")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        database.open()
        checks = asyncio.create_task(keep_checking())
        log(logging.INFO, "app_started")
        yield
        checks.cancel()
        database.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
    templates = Jinja2Templates(directory=BASE / "templates")
    templates.env.globals.update(
        server_name=server_name,
        verdicts=VERDICTS,
        categories=CATEGORIES,
        category_max=CATEGORY_MAX,
        thresholds={"suspicious": SUSPICIOUS_THRESHOLD, "phishing": PHISHING_THRESHOLD},
    )

    def error_page(request: Request, status: int, message: str):
        return templates.TemplateResponse(
            request, "error.html", {"message": message}, status_code=status
        )

    def result_page(request: Request, scan: dict, saved: bool):
        context = {"scan": scan, "saved": saved, "report": build_report(scan["findings"])}
        return templates.TemplateResponse(request, "result.html", context)

    @app.middleware("http")
    async def handle_request(request: Request, call_next):
        """Limit the upload size, log every request and add security headers."""
        started = time.perf_counter()
        if request.method == "POST" and (rejected := _check_size(request)):
            response = rejected
        else:
            try:
                response = await call_next(request)
            except Exception:
                log(logging.ERROR, "unhandled_error", exc_info=True, path=request.url.path)
                response = PlainTextResponse("Internal server error", status_code=500)

        # The load balancer calls /health every few seconds: log it only when it fails
        if request.url.path != "/health" or response.status_code >= 400:
            log(
                logging.ERROR if response.status_code >= 500 else logging.INFO,
                "request",
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
                trace_id=request.headers.get("x-amzn-trace-id", ""),
            )
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return error_page(request, error.status_code, str(error.detail))

    @app.exception_handler(DatabaseUnavailable)
    async def database_error(request: Request, error: DatabaseUnavailable):
        log(logging.ERROR, "database_unavailable", path=request.url.path, reason=str(error))
        return error_page(request, 503, "History is unavailable right now. Scanning still works.")

    @app.get("/health")
    async def health():
        """Is this server alive? Used by the load balancer.

        It is async, so it answers even when all worker threads wait for the database.

        It does not check the database on purpose: when the database is down, replacing
        healthy servers would not help and would only add downtime.
        """
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        """Can this server reach the database? Used for monitoring and debugging."""
        try:
            database.ping()
        except DatabaseUnavailable:
            return JSONResponse({"status": "database unavailable"}, status_code=503)
        return {"status": "ok"}

    @app.get("/")
    def index(request: Request):
        return templates.TemplateResponse(request, "index.html")

    @app.post("/scan")
    def scan(request: Request, file: Annotated[UploadFile | None, File()] = None):
        raw = file.file.read() if file else b""
        if not raw.strip():
            raise HTTPException(400, "Choose an email file that is not empty.")

        try:
            result = analyze(raw, database)
            scan_id = database.save(result)
        except DatabaseUnavailable as error:
            # Scanning is the main job, so it keeps working without the history
            log(logging.ERROR, "scan_not_saved", reason=str(error))
            result, scan_id = analyze(raw), None

        log(
            logging.INFO, "scan", scan_id=scan_id, sha256=result.sha256,
            score=result.score, verdict=result.verdict,
        )
        if scan_id is None:
            return result_page(request, result.to_dict(), saved=False)
        try:
            saved_scans.refresh()
        except DatabaseUnavailable:
            pass  # the scan itself is saved, and the next history request tries again
        # Redirect, so refreshing the page does not scan and save again
        return RedirectResponse(f"/scans/{scan_id}", status_code=303)

    @app.get("/scans/{scan_id}")
    def show_scan(request: Request, scan_id: Annotated[int, PathParam(ge=1, le=MAX_ID)]):
        record = database.get(scan_id)
        if record is None:
            raise HTTPException(404, "This scan does not exist.")
        return result_page(request, record, saved=True)

    @app.get("/history")
    def history(request: Request):
        page = saved_scans.recent()
        log(logging.INFO, "history", source=page.source)
        context = {"scans": page.scans, "stale_since": None}
        if page.source == "stale_cache":
            context["stale_since"] = page.saved_at.astimezone(UTC)
        return templates.TemplateResponse(request, "history.html", context)

    return app


def _check_size(request: Request) -> PlainTextResponse | None:
    """Reject large uploads by their declared size, before reading them."""
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        return PlainTextResponse("Content-Length is required", status_code=411)
    if int(length) > MAX_REQUEST_BYTES:
        return PlainTextResponse("The file is too large. The limit is 5 MB.", status_code=413)
    return None
