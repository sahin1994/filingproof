"""The addresses the browser calls."""

from collections.abc import Callable
from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from qdrant_client.http.exceptions import ResponseHandlingException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from filingproof.answer import writer
from filingproof.answer.writer import WriterError
from filingproof.api.ask import Ask, Desk
from filingproof.api.effect import load_rankings, still_found
from filingproof.api.library import ShownReport, downloaded, list_reports, list_results
from filingproof.config import SearchChoices
from filingproof.search.store import NOT_RUNNING

NOT_BUILT = "The screens aren't built yet. Run: cd web && npm ci && npm run build"


def create_app(desk: Desk, list_models: Callable[[], list[str]] | None = None) -> FastAPI:
    settings = desk.settings
    list_models = list_models or (lambda: writer.list_models(settings))
    on_disk = downloaded(settings.data_dir)
    rankings = load_rankings(settings.evals_dir)

    app = FastAPI(title="FilingProof")
    app.state.desk = desk
    # Only this computer. It also stops other websites from reaching the app under their own name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.exception_handler(ResponseHandlingException)
    def database_stopped(request, error) -> JSONResponse:
        return JSONResponse({"detail": NOT_RUNNING}, status_code=503)

    @app.post("/api/ask")
    async def ask(question: Ask) -> StreamingResponse:
        return StreamingResponse(desk.stream(question), media_type="application/x-ndjson")

    @app.get("/api/reports")
    def reports() -> list[ShownReport]:
        return list_reports(on_disk, desk.engine.store)

    @app.get("/api/results")
    def results() -> dict:
        return list_results(settings.evals_dir)

    @app.get("/api/effect")
    def effect(choices: Annotated[SearchChoices, Query()]) -> dict:
        questions = [
            {"id": r.id, "question": r.question, "found": still_found(r, choices)} for r in rankings
        ]
        return {"questions": questions}

    @app.get("/api/models")
    def models() -> dict:
        try:
            return {"models": list_models(), "chosen": settings.model, "problem": None}
        except WriterError as error:
            return {"models": [], "chosen": settings.model, "problem": str(error)}

    if (settings.web_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True))
    else:
        app.get("/", response_class=PlainTextResponse)(lambda: NOT_BUILT)
    return app
