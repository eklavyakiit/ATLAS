from qdrant_client import QdrantClient, models
from src.app.schemas.chunks import CodeChunk
from src.app.vector.connection import COLLECTION_NAME
from src.app.vector.indexer import index_chunks
from src.app.vector.search import search_code
from uuid import uuid4


class FakeEngine:
    dimension = 3

    def embed_chunks(self, chunks):
        return [[1.0, 0.0, 0.0] for _ in chunks]

    def embed_query(self, query):
        return [1.0, 0.0, 0.0]


def test_repository_scoped_search():
    client = QdrantClient(":memory:")
    try:
        client.create_collection(COLLECTION_NAME, vectors_config=models.VectorParams(
            size=3, distance=models.Distance.COSINE))
        chunks = [
            CodeChunk(chunk_id=str(uuid4()), graph_node_id=f"{repo}::node",
                      repository_url=repo, entity_type="function", name="total",
                      qualified_name="total", file_path="order.py", start_line=1,
                      end_line=2, source_code="def total(): return 1",
                      content="calculate total")
            for repo in ("repo-a", "repo-b")
        ]
        engine = FakeEngine()
        assert index_chunks(client, engine, chunks) == 2
        assert index_chunks(client, engine, chunks) == 2
        assert client.count(COLLECTION_NAME, exact=True).count == 2
        hits = search_code(client, engine, "repo-a", "total")
        assert len(hits) == 1
        assert hits[0]["chunk"] == chunks[0]
        assert hits[0]["score"] > 0.99
        assert search_code(client, engine, "repo-c", "total") == []
    finally:
        client.close()
