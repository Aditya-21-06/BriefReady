import os
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.providers.base import AnalysisProvider
from app.providers.factory import create_analysis_provider
from app.providers.gemini import GeminiProvider, GeminiProviderError
from app.schemas import MAX_REQUEST_CHARS, AnalyzeRequest, AnalyzeResponse, HealthResponse
from app.security import InMemoryRateLimiter

logger = logging.getLogger(__name__)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def configured_cors_origins() -> list[str]:
    raw_origins = os.getenv("BRIEFREADY_CORS_ORIGINS", "http://localhost:5173")
    origins = [origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()]
    if "*" in origins:
        raise RuntimeError("BRIEFREADY_CORS_ORIGINS must list explicit frontend origins; '*' is not allowed.")
    return origins


MAX_ANALYZE_BODY_BYTES = 256 * 1024


class AnalyzeRequestGuardMiddleware:
    def __init__(self, app, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST" or scope.get("path") != "/api/analyze":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                body_size = int(content_length)
            except ValueError:
                await JSONResponse(status_code=400, content={"detail": "Invalid request size."})(scope, receive, send)
                return
            if body_size < 0:
                await JSONResponse(status_code=400, content={"detail": "Invalid request size."})(scope, receive, send)
                return
            if body_size > self.max_body_bytes:
                await JSONResponse(status_code=413, content={"detail": "Request body is too large."})(scope, receive, send)
                return

        client = scope.get("client")
        client_id = client[0] if client else "unknown"
        limiter = scope["app"].state.rate_limiter
        allowed, retry_after = limiter.check(client_id)
        if not allowed:
            await JSONResponse(
                status_code=429,
                content={"detail": "Too many analysis requests. Try again later."},
                headers={"Retry-After": str(retry_after)},
            )(scope, receive, send)
            return

        received_bytes = 0
        body_too_large = False

        async def limited_receive():
            nonlocal received_bytes, body_too_large
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_body_bytes:
                    body_too_large = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            if not body_too_large:
                await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not body_too_large:
                raise
        if body_too_large:
            await JSONResponse(status_code=413, content={"detail": "Request body is too large."})(scope, receive, send)

app = FastAPI(title="BriefReady API", version="0.1.0")
cors_origins = configured_cors_origins()
logger.info("Configured CORS allowlist: %s", cors_origins)
rate_limit = int(os.getenv("BRIEFREADY_RATE_LIMIT_REQUESTS", "30"))
rate_limit_window = float(os.getenv("BRIEFREADY_RATE_LIMIT_WINDOW_SECONDS", "60"))
app.state.rate_limiter = InMemoryRateLimiter(rate_limit, rate_limit_window)
app.add_middleware(AnalyzeRequestGuardMiddleware, max_body_bytes=MAX_ANALYZE_BODY_BYTES)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def safe_validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
    if any(item.get("type") == "string_too_long" for item in error.errors()):
        return JSONResponse(
            status_code=413,
            content={"detail": f"Request text must not exceed {MAX_REQUEST_CHARS} characters."},
        )
    return JSONResponse(
        status_code=422,
        content={"detail": f"Invalid request. Provide non-empty text up to {MAX_REQUEST_CHARS} characters."},
    )


@app.exception_handler(Exception)
async def safe_internal_error(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})

analysis_provider: AnalysisProvider = create_analysis_provider()


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    provider_name = "gemini" if isinstance(analysis_provider, GeminiProvider) else "rule_based"
    return HealthResponse(status="ok", service="briefready-api", provider=provider_name)


@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze(payload: AnalyzeRequest) -> AnalyzeResponse:
    try:
        return analysis_provider.analyze(payload.request)
    except GeminiProviderError as error:
        if not isinstance(analysis_provider, GeminiProvider):
            raise HTTPException(
                status_code=500,
                detail="The selected analysis provider could not complete this request.",
            ) from None
        raise HTTPException(
            status_code=error.status_code,
            detail={"provider": "gemini", "message": str(error)},
        ) from None
