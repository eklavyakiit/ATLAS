# ATLAS

### Hybrid GraphRAG Codebase Intelligence & Dependency Analysis Engine

**Understand unfamiliar Python codebases through static analysis, semantic retrieval and graph-aware, source-grounded reasoning.**

![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-Knowledge%20Graph-018bff?logo=neo4j&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-Vector%20Search-dc244c)
![Groq](https://img.shields.io/badge/Groq-LLM%20Inference-f55036)
![Status](https://img.shields.io/badge/Status-Web%20app-238636)

ATLAS builds a structural and semantic representation of a Git repository, enabling developers to investigate how code works, which symbols depend on one another, and what may be affected by a change.

Instead of treating source code as an unstructured text corpus, ATLAS combines a **repository-scoped Neo4j knowledge graph** with a **Qdrant semantic index**. A language model receives selected code and dependency evidence, then produces an answer with source locations.

> Paste a public GitHub repository URL to index its Python code, chat with ATLAS using source-grounded answers, and explore dependencies in the browser.

## Contents

- [Run the web app locally](#run-the-web-app-locally)

- [Motivation](#motivation)
- [Capabilities](#capabilities)
- [Architecture](#architecture)
- [Engineering modules](#engineering-modules)
- [Graph data model](#graph-data-model)
- [Hybrid retrieval and dependency traversal](#hybrid-retrieval-and-dependency-traversal)
- [Grounded generation](#grounded-generation)
- [Technology stack](#technology-stack)
- [CLI quick start](#cli-quick-start)
- [Usage](#usage)
- [Evaluation](#evaluation)
- [Repository organization](#repository-organization)
- [Testing](#testing)
- [Limitations and safety](#limitations-and-safety)
- [Roadmap](#roadmap)

## Run the web app locally

On Windows, install **Python 3.13.9 or newer**, **uv**, **Git**, and **Node.js 22 or newer** with npm. Have Neo4j and Qdrant endpoints and a Groq API key ready. From PowerShell:

```powershell
git clone https://github.com/eklavyakiit/ATLAS.git
cd ATLAS
Copy-Item .env.example .env
notepad .env
```

Fill in the Neo4j and Qdrant connection settings and `GROQ_API_KEY` in `.env`. If you already have a checkout, run the commands from its root and keep your existing `.env`.

```powershell
uv sync --frozen
uv pip install --python .venv/Scripts/python.exe -r web/requirements.txt
npm --prefix web/frontend ci
npm --prefix web/frontend run build
.\.venv\Scripts\python.exe -m uvicorn web.api:create_app --factory --host 127.0.0.1 --port 8000
```

Open [ATLAS on localhost](http://127.0.0.1:8000). Paste a public GitHub repository URL and select **Analyze repository**, or choose **Try Mini Commerce**. After indexing, ask a question in **AI chat**, click citations to open the corresponding source lines, or select a symbol in **Dependency graph** to trace dependencies or change impact.

Keep the PowerShell window open while using ATLAS. Press **Ctrl+C** to stop the server. Repeat the Uvicorn command to start it again. The first indexing run may download the embedding model. See the [web app guide](web/README.md) for Docker Compose, development mode, and tests.

## Motivation

Understanding a new repository often requires tracing imports, locating implementations and manually following callers across multiple files. Keyword search finds names, and vector search finds semantically similar code, but neither alone explicitly represents the direction of a dependency.

ATLAS addresses three distinct questions:

| Question | Evidence required |
|---|---|
| How does payment processing work? | Relevant source code and related symbols |
| What does a function depend on? | Outgoing dependency relationships |
| What could break if a function changes? | Incoming relationships and transitive dependents |

The graph complements semantic search by making structural relationships queryable rather than requiring the LLM to infer every connection from raw text.

## Capabilities

- Ingest a Git repository and discover supported Python source files.
- Parse Python with the standard-library AST without executing repository code.
- Extract functions, classes, imports, calls and source locations.
- Resolve local and cross-file references using a symbol table and import/type resolution.
- Build a Neo4j graph with repository-scoped identifiers.
- Embed function/class-level source chunks and index them in Qdrant.
- Retrieve semantic seeds, expand graph neighborhoods, fuse and rank context.
- Inspect direct and indirect dependencies or potential change impact.
- Generate structured, cited explanations using Groq.
- Compare vector-only and hybrid retrieval using a repeatable evaluation dataset.

## Architecture

```mermaid
flowchart TD
    A[Git repository] --> B[Ingestion and file scanning]
    B --> C[Python AST parser]
    C --> D[Symbol table and reference resolution]
    D --> E[(Neo4j knowledge graph)]
    C --> F[Entity-level code chunks]
    F --> G[SentenceTransformer embeddings]
    G --> H[(Qdrant vector index)]
    Q[Developer question] --> I[Semantic seed retrieval]
    H --> I
    I --> J[Directional graph expansion]
    E --> J
    J --> K[Fusion and ranking]
    K --> L[Budgeted evidence context]
    L --> M[Groq LLM]
    M --> N[JSON and citation validation]
    N --> O[Answer and source locations]
    Q --> P[Exact symbol dependency commands]
    E --> P
```

The system has two logical stages: **index construction**, which analyzes and stores code, and **query execution**, which retrieves evidence and produces answers. In the current CLI, index construction runs before the interactive query loop.

### Data lifecycle

```mermaid
flowchart LR
    A[Raw Python] --> B[AST]
    B --> C[Entities]
    C --> D[Relationships]
    C --> E[Code chunks]
    D --> F[(Graph)]
    E --> G[(Vector index)]
```

Both storage layers share deterministic graph-node identifiers. The vector payload links a semantically relevant chunk back to its structural entity, allowing graph expansion without relying on text-name matching alone.

## Engineering modules

| Module | Implementation | Responsibility |
|---|---|---|
| 1. Repository ingestion | [ingestion](src/app/ingestion) | Shallow clone, reuse local clone, scan and read source |
| 2. Code parsing | [parsing](src/app/parsing) | AST traversal, scope-aware entity and reference extraction |
| 3. Dependency resolution | [resolution](src/app/resolution) | Symbol lookup, import resolution, type inference, diagnostics |
| 4. Knowledge graph | [graph](src/app/graph) | Constraints, scoped nodes, typed edges and Cypher queries |
| 5. Vector indexing | [vector](src/app/vector) | Entity chunks, embeddings, batch upserts and semantic search |
| 6. Hybrid retrieval | [retrieval](src/app/retrieval) | Seed selection, bounded traversal, fusion and ranking |
| 7. Grounded answers | [generation](src/app/generation) | Context construction, prompts, model invocation and validation |
| V2. Evaluation | [evaluate_rag.py](evaluate_rag.py) | Comparative retrieval and optional generation evaluation |

### 1. Ingestion

ATLAS uses a shallow Git clone with a subprocess argument list rather than a shell command. The scanner accepts Python files, excludes common generated directories, skips symbolic-link files and limits individual files to 1 MiB. Source records retain paths, language, contents and line counts. Existing clone directories are reused, not automatically refreshed.

### 2. Parsing

The parser uses Python's abstract syntax tree to capture program structure, lexical scopes, declarations, imports and call expressions. Source spans and qualified names preserve the link from a parsed entity to the original file. Parse failures are reported rather than treated as successful extraction.

### 3. Resolution

A repository-level symbol table connects references to declarations. Import resolution and static type inference help identify cross-module calls, class usage and inheritance. Resolution diagnostics distinguish what can be established from uncertain or unresolved references.

### 4. Graph persistence

Neo4j stores structural entities and directed relationships. IDs include repository scope to avoid collisions between similarly named entities in different repositories. Constraints support entity identity, and Cypher queries expose graph relationships for retrieval and inspection.

### 5. Semantic index

Chunks follow declaration boundaries rather than arbitrary text windows. A chunk includes its qualified name, path, docstring and source code. The default embedding model is `sentence-transformers/all-MiniLM-L6-v2`; vectors are normalized and stored using cosine similarity in the `atlas_code_minilm_v1` collection. Batched upserts carry both source metadata and graph IDs. A repository URL payload index supports repository-scoped retrieval.

## Graph data model

```mermaid
flowchart TD
    R[Repository] -->|CONTAINS| F[File]
    F -->|DEFINES| C[Class]
    F -->|DEFINES| FN[Function]
    F -->|IMPORTS| F2[Other file]
    C -->|INHERITS| C2[Base class]
    FN -->|CALLS| FN2[Other function]
    FN -->|INSTANTIATES| C2
    FN -->|USES| C
```

The diagram illustrates the relationship vocabulary; actual edges depend on the analyzed source.

| Relationship | Meaning |
|---|---|
| CONTAINS | Repository membership |
| DEFINES | Declaration ownership |
| IMPORTS | Module dependency |
| CALLS | Function or method invocation |
| INHERITS | Class inheritance |
| INSTANTIATES | Construction of a class |
| USES | Resolved or inferred symbol usage |

Typical entity properties include a scoped ID, qualified name, file path, source code and line range. Relationship status records resolution information where available.

## Hybrid retrieval and dependency traversal

```mermaid
sequenceDiagram
    participant U as Developer
    participant A as ATLAS
    participant V as Qdrant
    participant G as Neo4j
    participant L as Groq
    U->>A: Ask a codebase question
    A->>V: Embed question and retrieve seeds
    V-->>A: Similar entities and scores
    A->>G: Expand scoped graph neighbors
    G-->>A: Entities and typed edges
    A->>A: Deduplicate, rank and budget context
    A->>L: Question and numbered evidence
    L-->>A: Structured answer
    A->>A: Validate citations
    A-->>U: Answer and source locations
```

The default hybrid search retrieves five semantic seeds and selects up to twelve ranked context entities. Question heuristics choose incoming, outgoing or bidirectional expansion. An explicitly named, uniquely identified symbol can replace approximate semantic seeds for directional questions. Default traversal depth is two for bidirectional search and three for directional search, with a default fanout of eight.

Ranking preserves semantic seeds ahead of graph-only candidates; expanded entities receive a score based on seed similarity and graph distance. The context includes relationships only when both endpoints survive selection.

### Direction matters

Consider this **illustrative** call graph:

```mermaid
flowchart LR
    A[checkout] -->|CALLS| B[process_payment]
    B -->|CALLS| C[validate_payment]
    B -->|CALLS| D[record_receipt]
```

- **Dependencies:** starting from `process_payment`, follow outgoing edges toward validation and receipt recording.
- **Potential impact:** starting from `process_payment`, follow incoming edges toward checkout.
- **Indirect impact:** continue traversing toward callers of checkout until the configured depth or node limit is reached.

The explicit CLI commands use bounded graph traversal and return paths without requiring an LLM-generated explanation. These are candidate static dependencies, not proof that a change will cause a runtime failure.

## Grounded generation

Retrieved entities are serialized as numbered evidence sources (for example, S1 and S2), with selected relationships. The default context budget is 24,000 characters and the question limit is 4,000 characters. These are character-based safeguards, not exact token counts.

```mermaid
flowchart TD
    A[Ranked entities and edges] --> B[Budgeted evidence and source IDs]
    B --> C[LLM structured JSON]
    C --> D{Valid schema and citation IDs?}
    D -->|Yes| E[Answer with file and line citations]
    D -->|No| F[Retry with validation feedback]
    F --> G{Valid response?}
    G -->|Yes| E
    G -->|No| H[Directional evidence fallback or error]
```

The generation layer validates JSON using Pydantic and checks inline citation identifiers against provided evidence. Invalid output is retried once. Directional questions can fall back to actual retrieved graph relationships rather than attaching citations to unvalidated model prose. Insufficient evidence can be explicitly signaled.

Citation validation verifies source identity and format; it does **not** prove that every claim is semantically entailed by the cited code.

## Technology stack

| Technology | Role |
|---|---|
| Python 3.13.9+ | Application runtime |
| Python AST | Static source analysis |
| Neo4j / Cypher | Graph persistence and dependency queries |
| Qdrant | Vector storage and similarity retrieval |
| Sentence Transformers | Local semantic embeddings |
| Groq | Structured LLM inference |
| Pydantic | Typed data and model-response validation |
| uv | Dependency and environment management |
| pytest | Automated tests |
| Git | Repository ingestion |

## CLI quick start

### Prerequisites

- Git and uv installed.
- A Python runtime compatible with the project's minimum version (3.13.9).
- A Neo4j database with connection credentials.
- Qdrant Cloud endpoint and API key.
- Groq API key.
- Internet access for the initial model download, Git clone and remote services.

### Installation

```bash
git clone https://github.com/eklavyakiit/ATLAS.git
cd ATLAS
uv sync
```

Copy the example configuration to `.env`:

```powershell
Copy-Item .env.example .env
```

On macOS/Linux use `cp .env.example .env`.

Fill in the variables with your own credentials:

| Variable | Purpose |
|---|---|
| NEO4J_URI | Neo4j connection URI |
| NEO4J_USERNAME | Database username |
| NEO4J_PASSWORD | Database password |
| NEO4J_DATABASE | Optional database name; omit to use configured default |
| QDRANT_URL | Qdrant endpoint |
| QDRANT_API_KEY | Qdrant API key |
| GROQ_API_KEY | Groq API key |
| GROQ_MODEL | Optional generation model; defaults to openai/gpt-oss-20b |

Never commit real credentials. The example file contains placeholders only.

### Run ATLAS

```bash
uv run python main.py
```

The default target is [Mini Commerce](https://github.com/eklavyakiit/mini_commerce), a small Python commerce repository used to exercise cross-module dependencies. The CLI prints ingestion, parsing, resolution, graph and vector-index summaries before displaying the prompt.

To analyze another Python repository, change `repo_url` and `destination` together in [main.py](main.py). Choose a unique clone directory for each repository; the current CLI does not automatically prompt for a URL or refresh a cached checkout.

## Usage

Try these natural-language questions against the default fixture:

```text
Ask ATLAS: How does the system prevent duplicate payments?
Ask ATLAS: What does PaymentService.process_payment() depend on?
Ask ATLAS: What happens if I modify PaymentService.process_payment()?
Ask ATLAS: Explain the order placement workflow.
```

For focused, deterministic graph inspection:

```text
Ask ATLAS: /deps PaymentService.process_payment
Ask ATLAS: /impact PaymentService.process_payment
Ask ATLAS: exit
```

The first command follows dependencies; the second follows potential dependents. Ambiguous names are reported with matching qualified names and locations. Generated answers include source references in the form of a file path, line range and qualified symbol.

## Evaluation

ATLAS includes a repeatable benchmark comparing vector-only retrieval against hybrid retrieval. The dataset contains twelve questions, including ten with expected relevant symbols and two without retrieval ground truth. The evaluator records retrieved symbol IDs, metrics and latency per case.

**Recorded retrieval results (Mini Commerce, k = 10):**

| Metric | Vector only | Hybrid |
|---|---:|---:|
| Recall@10 | 89.05% | 82.62% |
| Precision@10 | 22.00% | 20.00% |
| MRR | 0.9333 | 0.9333 |
| Mean retrieval latency | 326 ms | 3,957 ms |
| Retrieval errors | 0 | 0 |

These are the actual results from [evaluation_results.json](evaluation_results.json), not a claim that hybrid search universally outperforms vector search. The small fixture favors direct semantic retrieval; graph expansion introduces additional remote query latency and can alter the retrieved context. This benchmark is limited to one small repository and does not establish answer accuracy or production performance.

### Metric definitions

- **Recall@k:** fraction of expected symbols present among retrieved results.
- **Precision@k:** number of expected symbols found divided by k.
- **MRR:** mean reciprocal rank of the first relevant symbol.
- **Retrieval latency:** elapsed wall-clock retrieval time, excluding generation.
- **Citation validity and abstention:** optional generation checks.
- **Correctness and faithfulness:** optional LLM-judge scores, not recorded in the committed retrieval-only run.

After indexing the default repository:

```bash
uv run python evaluate_rag.py --k 10
uv run python evaluate_rag.py --k 10 --answers --output evaluation_answers.json
```

The optional `--judge` flag requires `--answers` and incurs additional LLM calls. It is not required to reproduce the retrieval comparison.

## Repository organization

```text
ATLAS/
├── main.py                    # Interactive orchestration and CLI
├── evaluate_rag.py            # Comparative evaluation runner
├── evaluation/
│   └── mini_commerce.json     # Questions and reference symbols
├── evaluation_results.json    # Recorded retrieval benchmark
├── src/
│   ├── app/
│   │   ├── ingestion/         # Repository clone and source discovery
│   │   ├── parsing/           # AST and scope traversal
│   │   ├── resolution/        # Symbol/import/type resolution
│   │   ├── graph/             # Neo4j schema and queries
│   │   ├── vector/            # Chunking, embeddings and Qdrant
│   │   ├── retrieval/         # Hybrid search and graph analysis
│   │   ├── generation/        # Prompt and citation validation
│   │   └── schemas/           # Typed data models
│   └── tests/                 # Parsing and resolution tests
├── test_*.py                  # Unit and service-integration checks
├── .env.example               # Configuration template
├── .gitignore
├── pyproject.toml
└── uv.lock
```

## Testing

Run focused local tests:

```bash
uv run pytest src/tests test_dependency.py test_generation.py test_rag_evaluation.py -q
```

Additional test and demonstration scripts cover chunking, embeddings, indexing, Neo4j, Qdrant and hybrid retrieval. Some require configured cloud services or an embedding model download; inspect the script before running it.

## Limitations and safety

- Python source only; other languages are not yet supported.
- Static analysis cannot reliably resolve all dynamic dispatch, reflection, runtime imports or monkey-patching.
- Traversal depth, fanout and context limits intentionally bound coverage.
- The local clone is reused. Incremental synchronization and stale-index cleanup are not a complete repository lifecycle feature.
- Source text and metadata are stored in configured remote databases; selected source excerpts are sent to the LLM provider. Only index code you are authorized to share with those services.
- Source code is treated as evidence rather than instructions, but prompt injection and incorrect model reasoning remain possible.
- The web app binds to localhost by default. Put shared deployments behind access controls.

## Roadmap

| Version | Scope | Status |
|---|---|---|
| V1 | Ingestion, parsing, resolution, graph, vectors, retrieval and generation | Complete |
| V2 | Directional traversal, impact analysis, citation recovery and evaluation | Complete |
| V3 | FastAPI, repository lifecycle and asynchronous indexing | Implemented |
| V4 | React AI chat, source explorer and interactive dependency visualization | Implemented |
| V5 | Containerization and hosted deployment | Docker configuration included |

## Author

**Eklavya Kumar** — Computer Science undergraduate, interested in backend engineering, applied AI and core computer science.

[GitHub profile](https://github.com/eklavyakiit)
