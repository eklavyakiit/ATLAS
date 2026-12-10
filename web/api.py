"""HTTP entry point for repository indexing, source navigation, and ATLAS AI chat."""
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from web.indexing import SAMPLE_URL, Store, build_snapshot, normalize_url, subgraph

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger(__name__)
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2200)]
SnapshotID = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ImportRequest(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=220)]


class ChatRequest(BaseModel):
    question: Text
    context: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] = ""


class AtlasEngine:
    def __init__(self):
        self._embeddings = None
        self._init_lock = Lock()
        self._query_slots = Lock()

    @staticmethod
    def missing_settings():
        needed = ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD", "QDRANT_URL", "QDRANT_API_KEY", "GROQ_API_KEY")
        return [name for name in needed if not os.environ.get(name)]

    def embeddings(self):
        with self._init_lock:
            if self._embeddings is None:
                from src.app.vector.embeddings import EmbeddingEngine
                self._embeddings = EmbeddingEngine()
            return self._embeddings

    def graph(self, key, sources, parsed, resolution):
        from src.app.graph.pipeline import build_graph
        return build_graph(key, sources, parsed, resolution)

    def vectors(self, key, parsed):
        from src.app.vector.pipeline import build_vector_index
        return build_vector_index(key, parsed, self.embeddings())

    def ask(self, key, question, context):
        from src.app.generation.llm_client import GroqEngine
        from src.app.generation.pipeline import generate_answer
        from src.app.retrieval.pipeline import retrieve_hybrid

        followup = context and question.lower().startswith(
            ("and ", "what about", "what if", "which of", "why", "how so", "it ", "that ", "then ")
        )
        query = f"{question}\nPrevious user question for reference: {context}" if followup else question
        if not self._query_slots.acquire(blocking=False):
            raise OverflowError("ATLAS is answering another question. Please try again shortly.")
        try:
            result = retrieve_hybrid(key, query, engine=self.embeddings())
            llm = GroqEngine()
            try:
                return generate_answer(result, llm).model_dump()
            finally:
                llm.close()
        finally:
            self._query_slots.release()


class RequestLimits:
    def __init__(self, app):
        self.app = app
        self.visitors = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        if not headers.get(b"content-type", b"").split(b";", 1)[0].strip() == b"application/json":
            await JSONResponse({"detail": "Send an application/json request."}, 415)(scope, receive, send)
            return
        origin = headers.get(b"origin")
        host = headers.get(b"host", b"")
        if origin and origin not in {b"http://" + host, b"https://" + host}:
            await JSONResponse({"detail": "Open the ATLAS interface on this server to submit a request."}, 403)(scope, receive, send)
            return

        now = monotonic()
        client = (scope.get("client") or ("unknown", 0))[0]
        kind = scope["path"].rsplit("/", 1)[-1]
        for key, times in list(self.visitors.items()):
            while times and times[0] <= now - 60:
                times.popleft()
            if not times:
                del self.visitors[key]
        allowed = 6 if kind == "repositories" else 15
        if len(self.visitors[(client, kind)]) >= allowed:
            await JSONResponse({"detail": "Too many requests. Try again in a minute."}, 429)(scope, receive, send)
            return
        self.visitors[(client, kind)].append(now)

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > 20_000:
                await JSONResponse({"detail": "Request body is too large."}, 413)(scope, receive, send)
                return
            if not message.get("more_body"):
                break
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, bounded_receive, send)


def create_app(directory=None, engine=None):
    load_dotenv(ROOT / ".env")
    engine = engine or AtlasEngine()
    directory = Path(directory or os.getenv("ATLAS_DATA_DIR", str(ROOT / ".atlas-web")))

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(directory)
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="atlas-index") as workers:
            app.state.workers = workers
            yield

    app = FastAPI(title="ATLAS Codebase Intelligence", lifespan=lifespan)
    app.add_middleware(RequestLimits)

    def index(store, job_id, url):
        try:
            snapshot = build_snapshot(store, job_id, url, engine)
            store.update(job_id, "ready", "Ready to chat", snapshot=snapshot)
        except ValueError as exc:
            store.update(job_id, "failed", "Indexing failed", error=str(exc))
        except Exception as exc:
            log.error("Indexing failed for job %s (%s)", job_id, type(exc).__name__)
            job = store.job(job_id)
            store.update(job_id, "failed", job["stage"], error="This stage failed. Check the configured service and server logs, then retry.")

    @app.exception_handler(KeyError)
    async def not_found(request, exc):
        return JSONResponse({"detail": "The requested job, source file, or symbol was not found."}, status_code=404)

    @app.get("/api/status")
    def status():
        return {"configured": not engine.missing_settings(), "missing": engine.missing_settings(), "sample": SAMPLE_URL}

    @app.post("/api/repositories", status_code=202)
    def submit(data: ImportRequest, request: Request):
        try:
            url = normalize_url(data.url)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if missing := engine.missing_settings():
            raise HTTPException(503, "Configure these server environment variables: " + ", ".join(missing))
        store = request.app.state.store
        try:
            job_id, created = store.submit(uuid4().hex, url)
        except OverflowError as exc:
            raise HTTPException(429, str(exc)) from exc
        if created:
            request.app.state.workers.submit(index, store, job_id, url)
        return store.job(job_id)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, request: Request):
        return request.app.state.store.job(job_id)

    @app.get("/api/repositories/{snapshot}")
    def repository(snapshot: SnapshotID, request: Request):
        return request.app.state.store.snapshot(snapshot)

    @app.get("/api/repositories/{snapshot}/source")
    def source(snapshot: SnapshotID, request: Request, path: Annotated[str, Query(min_length=1, max_length=1024)]):
        return {"path": path, "content": request.app.state.store.source(snapshot, path)}

    @app.get("/api/repositories/{snapshot}/graph")
    def graph(snapshot: SnapshotID, request: Request, focus: Annotated[str, Query(max_length=2048)] = "",
              direction: Literal["in", "out", "both"] = "both",
              depth: Annotated[int, Query(ge=1, le=3)] = 2):
        return subgraph(request.app.state.store.snapshot(snapshot, graph=True), focus, direction, depth)

    @app.post("/api/repositories/{snapshot}/chat")
    def chat(snapshot: SnapshotID, data: ChatRequest, request: Request):
        request.app.state.store.snapshot(snapshot)
        try:
            return engine.ask("atlas-web:" + snapshot, data.question, data.context)
        except OverflowError as exc:
            raise HTTPException(429, str(exc)) from exc
        except Exception as exc:
            log.error("Answer generation failed (%s)", type(exc).__name__)
            raise HTTPException(502, "ATLAS could not generate a cited answer. Check the AI and retrieval services or try again.") from exc

    frontend = ROOT / "web" / "frontend" / "dist"
    if (frontend / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def home():
            return FileResponse(frontend / "index.html")

    return app
