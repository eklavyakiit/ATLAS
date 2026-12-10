from src.app.vector.connection import (
    get_client,
    ensure_collection,
    COLLECTION_NAME
)


def main():

    client = get_client()

    try:

        ensure_collection(client, dimension=384)

        info = client.get_collection(COLLECTION_NAME)

        print("\nCollection Summary")

        print(f"Collection: {COLLECTION_NAME}")
        print(f"Total Points: {info.points_count}")
        print(f"Configuration: {info.config.params.vectors}")

    finally:

        client.close()


if __name__ == "__main__":
    main()