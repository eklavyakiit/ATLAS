from pathlib import Path
from time import sleep

from fastapi.testclient import TestClient

from web import indexing
from web.api import create_app

SHA = "1234567890abcdef1234567890abcdef12345678"


class FakeEngine:
    def __init__(self):
        self.graph_builds = 0
        self.vector_builds = 0

    def missing_settings(self):
        return []

    def graph(self, key, sources, parsed, resolution):
        self.graph_builds += 1
        assert any(edge.relationship_type == "CALLS" for edge in resolution.relationships)

    def vectors(self, key, parsed):
        self.vector_builds += 1
        assert any(f.functions for f in parsed)

    def ask(self, key, question, context):
        return {"answer": "run calls helper. [S1]", "insufficient_context": False,
                "citations": [{"source_id": "S1", "file_path": "sample.py", "qualified_name": "run",
                               "start_line": 4, "end_line": 5}]}


def fake_git(command, *args, cwd=None):
    if command == "ls-remote":
        return SHA + "\tHEAD"
    if command == "rev-parse":
        return SHA
    if command == "clone":
        directory = Path(args[-1])
        directory.mkdir()
        (directory / "sample.py").write_text(
            "def helper():\n    return 42\n\ndef run():\n    return helper()\n", encoding="utf-8"
        )
    return ""


def wait_ready(client, job):
    for _ in range(100):
        status = client.get("/api/jobs/" + job["id"]).json()
        if status["status"] in {"ready", "failed"}:
            assert status["status"] == "ready", status
            return status["snapshot"]
        sleep(.01)
    raise AssertionError("Indexing job timed out")


def test_repository_to_chat(tmp_path, monkeypatch):
    monkeypatch.setattr(indexing, "git", fake_git)
    engine = FakeEngine()
    with TestClient(create_app(tmp_path, engine)) as client:
        response = client.post("/api/repositories", json={"url": "https://github.com/Example/Repo.git"})
        assert response.status_code == 202
        snapshot = wait_ready(client, response.json())
        base = "/api/repositories/" + snapshot
        repo = client.get(base).json()
        assert repo["commit"] == SHA
        assert repo["stats"]["symbols"] == 2
        answer = client.post(base + "/chat", json={"question": "What does run call?"}).json()
        assert "[S1]" in answer["answer"]
        citation = answer["citations"][0]
        source = client.get(base + "/source", params={"path": citation["file_path"]})
        assert source.json()["content"].splitlines()[citation["start_line"] - 1] == "def run():"
        symbols = {item["name"]: item["id"] for item in repo["symbols"]}
        graph = client.get(base + "/graph", params={"focus": symbols["helper"], "direction": "in", "depth": 1}).json()
        assert [edge["source_id"] for edge in graph["edges"]] == [symbols["run"]]

    with TestClient(create_app(tmp_path, engine)) as client:
        cached = client.post("/api/repositories", json={"url": "https://github.com/example/repo"}).json()
        assert wait_ready(client, cached) == snapshot
        assert engine.graph_builds == engine.vector_builds == 1


def test_invalid_imports(tmp_path):
    with TestClient(create_app(tmp_path, FakeEngine())) as client:
        data = {"url": "https://example.com/owner/repo"}
        assert client.post("/api/repositories", json=data).status_code == 422
        assert client.post("/api/repositories", data="abc").status_code == 415
        assert client.post("/api/repositories", json=data, headers={"Origin": "https://elsewhere.example"}).status_code == 403
        assert client.post("/api/repositories", json={"url": "x" * 25000}).status_code == 413
