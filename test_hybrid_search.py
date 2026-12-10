from unittest.mock import patch

from qdrant_client import QdrantClient, models
from src.app.schemas.chunks import CodeChunk
from src.app.vector.connection import COLLECTION_NAME
from src.app.vector.indexer import index_chunks
from src.app.retrieval.pipeline import hybrid_search
from src.app.retrieval.graph_expander import neighbors
from test_vector_search import FakeEngine
from uuid import uuid4


def test_hybrid_search():
    repo = "repo-a"
    root = repo + "::checkout"
    child = repo + "::total"
    grandchild = repo + "::tax"

    def row(source, target, node):
        return dict(graph_node_id=node, entity_type="function",
                    qualified_name=node.split("::")[1], file_path="order.py",
                    start_line=1, end_line=2, source_code="def example(): pass",
                    docstring=None, source_id=source, target_id=target,
                    relationship="CALLS", status="resolved")

    graph = {
        root: [row(root, child, child), row(root, child, child)],
        child: [row(root, child, root), row(child, grandchild, grandchild)],
        grandchild: [row(child, grandchild, child)]
    }
    client = QdrantClient(":memory:")
    try:
        client.create_collection(COLLECTION_NAME, vectors_config=models.VectorParams(
            size=3, distance=models.Distance.COSINE))
        engine = FakeEngine()
        chunks = [
            CodeChunk(chunk_id=str(uuid4()), graph_node_id=r + "::checkout",
                      repository_url=r, entity_type="function", name="checkout",
                      qualified_name="checkout", file_path="order.py", start_line=1,
                      end_line=2, source_code="def checkout(): pass", content="checkout")
            for r in (repo, "repo-b")
        ]
        index_chunks(client, engine, chunks)
        with patch("src.app.retrieval.graph_expander.neighbors",
                   side_effect=lambda driver, repo_url, node_id, limit: graph.get(node_id, [])) as expand:
            result = hybrid_search(client, None, engine, repo, "checkout")
            assert [e.graph_node_id for e in result.entities] == [root, child, grandchild]
            assert [e.depth for e in result.entities] == [0, 1, 2]
            assert len(result.relationships) == 2
            assert expand.call_count == 2
            assert result.entities[1].semantic_score is None
            assert result.model_dump()["query"] == "checkout"
            shallow = hybrid_search(client, None, engine, repo, "checkout", max_depth=0)
            assert len(shallow.entities) == 1 and not shallow.relationships
            empty = hybrid_search(client, None, engine, "repo-c", "checkout")
            assert not empty.entities and not empty.relationships
            limited = hybrid_search(client, None, engine, repo, "checkout",
                                    seed_limit=1, context_limit=2)
            assert len(limited.entities) == 2 and len(limited.relationships) == 1
    finally:
        client.close()


def test_graph_query_scope():
    with patch("src.app.retrieval.graph_expander.run_query", return_value=[]) as query:
        neighbors(None, "repo-a", "repo-a::checkout", 8)
        args, kwargs = query.call_args
        assert "a.repository_id = $repository_id" in args[1]
        assert "b.repository_id = $repository_id" in args[1]
        assert kwargs["repository_id"] == "repo-a::repository"
        assert kwargs["limit"] == 8
