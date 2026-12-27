"""The addresses the browser calls."""

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from filingproof.api.ask import Ask, Desk


def create_app(desk: Desk) -> FastAPI:
    app = FastAPI(title="FilingProof")
    # Only this computer. It also stops other websites from reaching the app under their own name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.post("/api/ask")
    async def ask(question: Ask) -> StreamingResponse:
        return StreamingResponse(desk.stream(question), media_type="application/x-ndjson")

    return app
