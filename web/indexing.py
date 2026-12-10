"""Background indexing and stable GitHub snapshots for the ATLAS web service."""
from collections import defaultdict, deque
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

from src.app.ingestion.file_reader import read_files
from src.app.ingestion.file_scanner import scan_repository
from src.app.parsing.pipeline import parse_repository
from src.app.resolution.pipeline import resolve_repository
from src.app.resolution.symbol_table import SymbolTable

GITHUB_URL = re.compile(r"https://github\.com/([a-z0-9][a-z0-9-]{0,38})/([a-z0-9_.-]{1,100})/?", re.I | re.ASCII)
SAMPLE_URL = "https://github.com/eklavyakiit/mini_commerce"
DEPENDENCIES = {"CALLS", "IMPORTS", "USES", "INHERITS", "INSTANTIATES"}


def normalize_url(value):
    match = GITHUB_URL.fullmatch(value.strip())
    if not match:
        raise ValueError("Paste the HTTPS URL of a public GitHub repository.")
    owner, name = (part.lower() for part in match.groups())
    name = name.removesuffix(".git")
    if name in {"", ".", ".."}:
        raise ValueError("Enter a valid repository name.")
    return f"https://github.com/{owner}/{name}"


def git(*args, cwd=None):
    try:
        return subprocess.run(
            ["git", "-c", "credential.helper=", "-c", "http.followRedirects=false",
             "-c", "core.hooksPath=" + os.devnull, *args],
            cwd=cwd, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True, timeout=120,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("GitHub import failed. Check that the repository is public and the server can reach GitHub.") from exc


class Store:
    def __init__(self, directory):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "atlas.sqlite3"
        with closing(self.connect()) as db, db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs (
                  id TEXT PRIMARY KEY, url TEXT NOT NULL, status TEXT NOT NULL,
                  stage TEXT NOT NULL, snapshot TEXT, error TEXT
                );
                CREATE UNIQUE INDEX IF NOT EXISTS active_url ON jobs(url)
                    WHERE status IN ('queued', 'running');
                CREATE TABLE IF NOT EXISTS snapshots (
                  id TEXT PRIMARY KEY, metadata TEXT NOT NULL, graph TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS files (
                  snapshot TEXT NOT NULL, path TEXT NOT NULL, content TEXT NOT NULL,
                  PRIMARY KEY (snapshot, path)
                );
            """)
            db.execute("""UPDATE jobs SET status='failed', error='The server restarted. Submit the link again.'
                          WHERE status IN ('queued','running')""")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def submit(self, identifier, url):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id FROM jobs WHERE url=? AND status IN ('queued','running')", (url,)).fetchone()
            if existing:
                return existing["id"], False
            pending = db.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
            if pending >= 8:
                raise OverflowError("The indexing queue is full. Try again in a moment.")
            db.execute("INSERT INTO jobs VALUES (?, ?, 'queued', 'Queued for analysis', NULL, NULL)", (identifier, url))
            return identifier, True

    def update(self, identifier, status, stage, snapshot=None, error=None):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE jobs SET status=?, stage=?, snapshot=?, error=? WHERE id=?",
                       (status, stage, snapshot, error, identifier))

    def job(self, identifier):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise KeyError(identifier)
            return dict(row)

    def exists(self, identifier):
        with closing(self.connect()) as db:
            return db.execute("SELECT 1 FROM snapshots WHERE id=?", (identifier,)).fetchone() is not None

    def save(self, identifier, metadata, graph, sources):
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO snapshots VALUES (?, ?, ?)", (identifier, json.dumps(metadata), json.dumps(graph)))
            db.executemany("INSERT INTO files VALUES (?, ?, ?)",
                           ((identifier, f.relative_path, f.content) for f in sources))

    def snapshot(self, identifier, graph=False):
        column = "graph" if graph else "metadata"
        with closing(self.connect()) as db:
            row = db.execute(f"SELECT {column} FROM snapshots WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise KeyError(identifier)
        return json.loads(row[0])

    def source(self, identifier, path):
        with closing(self.connect()) as db:
            row = db.execute("SELECT content FROM files WHERE snapshot=? AND path=?", (identifier, path)).fetchone()
        if row is None:
            raise KeyError(path)
        return row["content"]


def build_snapshot(store, job_id, url, engine):
    def report(stage):
        store.update(job_id, "running", stage)

    report("Checking GitHub for the latest commit")
    head = git("ls-remote", "--exit-code", url + ".git", "HEAD").split()[0]
    if not re.fullmatch(r"[0-9a-f]{40,64}", head):
        raise ValueError("GitHub did not return a valid commit for this repository.")
    identifier = sha256(f"atlas-web-v1:{url}:{head}".encode()).hexdigest()
    if store.exists(identifier):
        return identifier

    report("Cloning the repository")
    with TemporaryDirectory(prefix="checkout-", dir=store.directory) as root:
        checkout = Path(root) / "repo"
        git("clone", "--depth=1", "--", url + ".git", str(checkout))
        commit = git("rev-parse", "HEAD", cwd=checkout)
        if commit != head:
            identifier = sha256(f"atlas-web-v1:{url}:{commit}".encode()).hexdigest()
            if store.exists(identifier):
                return identifier
        report("Scanning Python files")
        paths = scan_repository(checkout)
        if len(paths) > 2000 or sum(path.stat().st_size for path in paths) > 20_000_000:
            raise ValueError("This repository exceeds the limit of 2,000 Python files or 20 MB of Python source.")
        sources = read_files(paths, checkout)
    if not sources:
        raise ValueError("ATLAS found no readable Python files in this repository.")

    report("Parsing source and resolving dependencies")
    parsed = parse_repository(sources)
    resolution = resolve_repository(sources, parsed)
    symbols = SymbolTable(parsed)
    if not symbols.entities:
        raise ValueError("ATLAS found no Python classes or functions to index for AI chat.")
    key = "atlas-web:" + identifier
    report("Building the Neo4j knowledge graph")
    engine.graph(key, sources, parsed, resolution)
    report("Embedding code and indexing it in Qdrant")
    engine.vectors(key, parsed)

    files = [{"path": f.relative_path, "lines": f.line_count} for f in sources]
    nodes = {item["path"]: {"id": "file:" + item["path"], "name": item["path"], "kind": "file",
                           "path": item["path"], "line": 1} for item in files}
    nodes = {item["id"]: item for item in nodes.values()}
    nodes.update({k: {"id": k, "name": v.qualified_name, "kind": k.split(":", 1)[0],
                      "path": v.file_path, "line": v.start_line} for k, v in symbols.entities.items()})
    edges = [e.model_dump() for e in resolution.relationships
             if e.source_id in nodes and e.target_id in nodes and e.status in {"resolved", "inferred"}]
    metadata = {
        "id": identifier, "url": url, "name": url.split("github.com/", 1)[1], "commit": commit,
        "files": files, "symbols": list(nodes.values()) if len(nodes) < 2000 else list(nodes.values())[:2000],
        "stats": {"files": len(files), "symbols": len(symbols.entities), "relationships": len(edges),
                  "parse_errors": sum(bool(f.error) for f in parsed)},
    }
    store.save(identifier, metadata, {"nodes": nodes, "edges": edges}, sources)
    return identifier


def subgraph(graph, focus, direction, depth):
    nodes, edges = graph["nodes"], graph["edges"]
    if not focus:
        selected = {key: node for key, node in nodes.items() if node["kind"] == "file"}
        visible = dict(list(selected.items())[:65])
        if len(visible) < 65:
            for node in nodes.values():
                if node["id"] not in visible and node["kind"] != "file":
                    visible[node["id"]] = node
                    if len(visible) == 65:
                        break
        connected = [edge for edge in edges if edge["source_id"] in visible and edge["target_id"] in visible]
        return {"nodes": list(visible.values()), "edges": connected[:160],
                "truncated": len(visible) < len(nodes) or len(connected) > 160}
    if focus not in nodes:
        raise KeyError(focus)

    adjacent = defaultdict(list)
    for index, edge in enumerate(edges):
        if edge["relationship_type"] not in DEPENDENCIES:
            continue
        source, target = edge["source_id"], edge["target_id"]
        if direction != "in":
            adjacent[source].append((index, target, edge))
        if direction != "out":
            adjacent[target].append((index, source, edge))

    seen = {focus}
    result = {}
    queue = deque([(focus, 0)])
    truncated = False
    while queue:
        current, level = queue.popleft()
        if level >= depth:
            continue
        for index, neighbor, edge in adjacent[current]:
            if index in result:
                continue
            if (len(seen) >= 65 and neighbor not in seen) or len(result) >= 160:
                truncated = True
                continue
            result[index] = {**edge, "depth": level + 1}
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append((neighbor, level + 1))
    return {"nodes": [node for key, node in nodes.items() if key in seen],
            "edges": list(result.values()), "truncated": truncated}
