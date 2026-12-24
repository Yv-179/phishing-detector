"""FastAPI application: upload an email, see the result, browse the history."""

import logging
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException

from app.config import load_settings
from app.db import Database, DatabaseUnavailable
from app.logs import log, setup_logging
from app.passwords import password_source
from app.presentation import CATEGORIES, VERDICTS, build_report
from detector.analyzer import ScanResult, analyze
from detector.scoring import CATEGORY_MAX, PHISHING_THRESHOLD, SUSPICIOUS_THRESHOLD

BASE = Path(__file__).parent
MAX_EMAIL_BYTES = 5 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_EMAIL_BYTES + 10_000  # room for the form around the file
MAX_ID = 2**63 - 1

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def build_app() -> FastAPI:
    """Entry point for uvicorn."""
    settings = load_settings()
    setup_logging(settings.server_name, settings.log_file)
    return create_app(Database(settings, password_source(settings)), settings.server_name)


def create_app(database: Database, server_name: str) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        database.open()
        log(logging.INFO, "app_started")
        yield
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

    def scan_email(raw: bytes, *, source: str, save: bool) -> tuple[ScanResult, int | None]:
        if not raw.strip():
            raise HTTPException(400, "Choose an email file that is not empty.")
        try:
            result = analyze(raw, database)
            scan_id = database.save(result) if save else None
        except DatabaseUnavailable as error:
            # Scanning is the main job, so it keeps working without the history
            log(logging.ERROR, "scan_not_saved", reason=str(error))
            result, scan_id = analyze(raw), None

        log(
            logging.INFO, "scan", source=source, scan_id=scan_id, sha256=result.sha256,
            score=result.score, verdict=result.verdict,
        )
        return result, scan_id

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
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": str(error.detail)}, status_code=error.status_code)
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
        result, scan_id = scan_email(raw, source="web", save=True)
        if scan_id is None:
            return result_page(request, result.to_dict(), saved=False)
        # Redirect, so refreshing the page does not scan and save again
        return RedirectResponse(f"/scans/{scan_id}", status_code=303)

    @app.post("/api/scan")
    async def api_scan(request: Request):
        """Scan a raw email and return JSON. Used by the Gmail add-on.

        These are real private emails, so nothing about them is saved in the history.
        """
        raw = await request.body()
        result, _ = await run_in_threadpool(scan_email, raw, source="gmail", save=False)
        findings = result.to_dict()["findings"]
        return {
            "score": result.score,
            "verdict": result.verdict,
            **VERDICTS[result.verdict],
            "categories": [asdict(category) for category in build_report(findings)],
        }

    @app.get("/scans/{scan_id}")
    def show_scan(request: Request, scan_id: Annotated[int, PathParam(ge=1, le=MAX_ID)]):
        record = database.get(scan_id)
        if record is None:
            raise HTTPException(404, "This scan does not exist.")
        return result_page(request, record, saved=True)

    @app.get("/history")
    def history(request: Request):
        return templates.TemplateResponse(request, "history.html", {"scans": database.recent()})

    return app


def _check_size(request: Request) -> PlainTextResponse | None:
    """Reject large uploads by their declared size, before reading them."""
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        return PlainTextResponse("Content-Length is required", status_code=411)
    if int(length) > MAX_REQUEST_BYTES:
        return PlainTextResponse("The file is too large. The limit is 5 MB.", status_code=413)
    return None
