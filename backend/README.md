# BriefReady backend

FastAPI API for the separately hosted React frontend. `GET /health` returns service status and selected provider without exposing credentials. `POST /api/analyze` runs the configured provider. Gemini is used only when `BRIEFREADY_ANALYSIS_PROVIDER=gemini`, or when `auto` is selected and `GEMINI_API_KEY` is set. Set `rule_based` to disable external AI calls.

## Environment variables

- `BRIEFREADY_ANALYSIS_PROVIDER`: `auto`, `gemini`, or `rule_based`.
- `GEMINI_API_KEY`: backend-only secret. Set through the hosting provider's secret manager when Gemini is enabled.
- `GEMINI_MODEL`: optional model override.
- `BRIEFREADY_CORS_ORIGINS`: comma-separated exact frontend origins, for example `https://briefready.example,https://www.briefready.example`. Wildcards are rejected. Local development defaults to `http://localhost:5173`.
- `PORT`: hosting platform port. Defaults to 8000 when using the command below locally.
- `BRIEFREADY_RATE_LIMIT_REQUESTS`: per-process fallback limit, defaults to 30 analysis requests.
- `BRIEFREADY_RATE_LIMIT_WINDOW_SECONDS`: fallback fixed-window duration, defaults to 60 seconds.

The service loads `backend/.env` for local development. Hosting environment variables take precedence. Never set the Gemini key in a `VITE_*` variable or in frontend files.

## Production start command

Run from the `backend` directory:

```sh
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

Do not use `--reload` in production. Configure the hosting platform health check to `GET /health` and set `BRIEFREADY_CORS_ORIGINS` to the deployed frontend origin(s).

The application includes a per-process IP-based limiter as a safety fallback. For public, multi-instance deployments, configure the hosting platform, gateway, or shared Redis-backed limiter to enforce the authoritative distributed limit. The app limiter does not share counters between workers or instances. Configure the platform proxy to preserve the client address; this app deliberately does not trust arbitrary `X-Forwarded-For` headers.

## Local Windows PowerShell

```powershell
Set-Location C:\Users\ADITY\Downloads\Brief_Ready_Real\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

## Backend tests

```powershell
Set-Location C:\Users\ADITY\Downloads\Brief_Ready_Real\backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
