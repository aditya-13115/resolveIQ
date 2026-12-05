from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# Make src/ importable
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Load .env before pipeline init
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from api.pipeline import Pipeline  # noqa: E402

log = logging.getLogger("uvicorn.error")

app = FastAPI(title="ResolveIQ API", version="0.1.0")


class StripApiPrefix:
    """Serve /api/* as /*.

    Locally the Vite dev proxy removes the /api prefix; on Vercel the request
    reaches this app with the prefix kept, so the same routes answer both.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            path = scope.get("path", "")
            if path == "/api" or path.startswith("/api/"):
                path = path[4:] or "/"
                scope = {**scope, "path": path, "raw_path": path.encode()}
        await self.app(scope, receive, send)


app.add_middleware(StripApiPrefix)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_pipeline: Pipeline | None = None


@app.on_event("startup")
def _startup() -> None:
    global _pipeline
    _pipeline = Pipeline(root=ROOT)
    print(f"[api] pipeline loaded. "
          f"{len(_pipeline.corpus)} corpus docs, "
          f"{len(_pipeline.intent_names)} intents.")


def _client_error(exc: Exception) -> HTTPException:
    """Map a pipeline failure to a client-safe HTTP error.

    The browser gets a plain sentence; the exception itself stays in the
    server log so internal details never reach the client.
    """
    try:
        import groq
    except ImportError:  # pragma: no cover - groq is a declared dependency
        groq = None

    if groq is not None:
        if isinstance(exc, groq.RateLimitError):
            retry_after = None
            if getattr(exc, "response", None) is not None:
                retry_after = exc.response.headers.get("retry-after")
            return HTTPException(
                status_code=429,
                detail="The language model is rate-limited. "
                       "Try again in about a minute.",
                headers={"Retry-After": retry_after} if retry_after else None,
            )
        if isinstance(exc, (groq.AuthenticationError,
                            groq.PermissionDeniedError)):
            return HTTPException(
                status_code=503,
                detail="The language model key was rejected. "
                       "Check GROQ_API_KEY in .env.",
            )
        if isinstance(exc, groq.APIConnectionError):  # includes timeouts
            return HTTPException(
                status_code=502,
                detail="Couldn't reach the language model. "
                       "Check the connection and try again.",
            )
        if isinstance(exc, groq.APIStatusError):
            return HTTPException(
                status_code=502,
                detail="The language model returned an error. "
                       "Try again shortly.",
            )
    if isinstance(exc, json.JSONDecodeError):
        return HTTPException(
            status_code=502,
            detail="The language model returned an unreadable answer. "
                   "Try again.",
        )
    if "groq_api_key" in str(exc).lower():
        return HTTPException(
            status_code=503,
            detail="No language model key is configured. "
                   "Set GROQ_API_KEY in .env.",
        )
    return HTTPException(
        status_code=500,
        detail="The agent failed unexpectedly. Details are in the API log.",
    )


class ClassifyRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(5, ge=1, le=10)
    force_escalate: bool = False


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "pipeline_loaded": _pipeline is not None,
    }


@app.get("/taxonomy")
def taxonomy() -> dict:
    if _pipeline is None:
        raise HTTPException(status_code=503, detail="Pipeline not loaded")
    return _pipeline.get_taxonomy()


@app.post("/classify")
def classify(req: ClassifyRequest) -> dict:
    if _pipeline is None:
        raise HTTPException(status_code=503, detail="Pipeline not loaded")
    message = req.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is empty")
    try:
        return _pipeline.run(
            message,
            top_k=req.top_k,
            force_escalate=req.force_escalate,
        )
    except Exception as e:
        log.exception("POST /classify failed")
        raise _client_error(e) from e