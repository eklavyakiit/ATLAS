import os

from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PayloadSchemaType


load_dotenv()

COLLECTION_NAME = "atlas_code_minilm_v1"


def get_client() -> QdrantClient:

    url = os.getenv("QDRANT_URL")
    api_key = os.getenv("QDRANT_API_KEY")

    if not url or not api_key:
        raise ValueError("Qdrant credentials are missing")

    client = QdrantClient(
        url=url,
        api_key=api_key,
        timeout=30
    )

    client.get_collections()

    print("Successfully connected to Qdrant Cloud!")

    return client


def ensure_collection(
    client: QdrantClient,
    dimension: int
) -> None:

    if client.collection_exists(COLLECTION_NAME):

        config = client.get_collection(
            COLLECTION_NAME
        ).config.params.vectors

        if (
            not isinstance(config, VectorParams)
            or config.size != dimension
            or config.distance != Distance.COSINE
        ):
            raise ValueError(
                "Incompatible collection configuration"
            )

        print("Qdrant collection already exists!")

    else:

        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=dimension,
                distance=Distance.COSINE
            )
        )

        print("Qdrant collection created successfully!")
    info = client.get_collection(COLLECTION_NAME)
    if "repository_url" not in info.payload_schema:
        client.create_payload_index(
            collection_name=COLLECTION_NAME,
            field_name="repository_url",
            field_schema=PayloadSchemaType.KEYWORD,
            wait=True
        )
