# Run the ATLAS web app

ATLAS takes a public GitHub repository URL, analyzes its Python code, builds a Neo4j graph and a Qdrant index, and opens a chat powered by Groq. Answers use retrieved code and dependency evidence and link back to specific lines in the indexed commit.

## Windows

Run this in PowerShell from the ATLAS Git checkout. Keep your existing `.env` in the root of the checkout. A fresh checkout can copy `.env.example` to `.env` and fill in the Neo4j, Qdrant, and Groq settings.

```powershell
cd "$env:USERPROFILE\Desktop\ATLAS"
uv sync --frozen
uv pip install -r web/requirements.txt
npm --prefix web/frontend ci
npm --prefix web/frontend run build
.\.venv\Scripts\python.exe -m uvicorn web.api:create_app --factory --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Paste a public GitHub repository link or click **Try Mini Commerce**. After indexing, ask **What are the main steps in OrderService.place_order()?** Click a citation to see the supporting lines. Use **Dependency graph**, pick a symbol, then choose **Change impact** to inspect callers and dependents.

ATLAS reuses the graph and index for an unchanged Git commit. Submit a link again to check for a newer snapshot. GitHub, Neo4j, Qdrant, and Groq must be reachable from the backend. The first use may download the embedding model. ATLAS limits imports to 2,000 Python files and 20 MB of Python source. Source parsing is static and limited to Python.

Press **Ctrl+C** to stop the server. To reopen ATLAS, repeat the last command. The generated frontend is served by FastAPI at the same origin as the API. The OpenAPI explorer is at `/docs`.

## Docker

With Docker and Compose installed and the same `.env` in place:

```powershell
docker compose up --build -d
docker compose logs -f atlas
```

Compose publishes the service on localhost, using the configured Neo4j and Qdrant instances and Groq account. It persists repository snapshots and the embedding-model cache in `atlas-data`. For a hosted deployment, build the root `Dockerfile`, supply the service credentials through the host's secret settings, and mount persistent storage at `/data`. Serve port 8000 through your HTTPS ingress. Keep one application instance and one Uvicorn worker per data volume because the indexing worker and request limits run in-process. Place a shared deployment behind your host's access controls.

## Development

To run Vite with live updates, run the backend on port 8000 and use `npm --prefix web/frontend run dev` in a second terminal. Vite proxies `/api` to FastAPI.

Run the API and engine tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q web/test_api.py src/tests test_generation.py test_dependency.py test_hybrid_search.py test_rag_evaluation.py
```

The API tests exercise queueing, commit caching, cited responses, file access, and change-impact traversal with deterministic service substitutes. The existing `main.py` and `evaluate_rag.py` remain available for the CLI and benchmark.
