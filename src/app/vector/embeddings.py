from sentence_transformers import SentenceTransformer

from ..schemas.chunks import CodeChunk


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class EmbeddingEngine:

    def __init__(self, model_name: str = MODEL_NAME):

        self.model = SentenceTransformer(model_name)

        self.dimension = self.model.get_embedding_dimension()

    def embed_chunks(
        self,
        chunks: list[CodeChunk]
    ) -> list[list[float]]:

        if not chunks:
            return []

        contents = [chunk.content for chunk in chunks]

        embeddings = self.model.encode(
            contents,
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=True
        )

        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:

        embedding = self.model.encode(
            query,
            normalize_embeddings=True
        )

        return embedding.tolist()