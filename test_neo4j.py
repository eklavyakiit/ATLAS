from pathlib import Path

from src.app.ingestion.pipeline import ingest_repository
from src.app.parsing.pipeline import parse_repository
from src.app.resolution.pipeline import resolve_repository

from src.app.graph.connection import get_driver
from src.app.graph.constraints import initialize_constraints
from src.app.graph.nodes import create_nodes
from src.app.graph.relationships import create_relationships


def main():

    repo_url = "https://github.com/eklavyakiit/mini_commerce.git"

    destination = Path("workspace") / "mini_commerce"

    # Module 1
    source_files = ingest_repository(
        repo_url, destination
    )

    # Module 2
    parsed_files = parse_repository(source_files)

    # Module 3
    resolution = resolve_repository(
        source_files, parsed_files
    )

    # Module 4
    with get_driver() as driver:

        driver.verify_connectivity()

        initialize_constraints(driver)

        create_nodes(
            driver,
            repo_url,
            source_files,
            parsed_files
        )

        create_relationships(
            driver,
            repo_url,
            resolution
        )

    print("\nKnowledge graph created successfully!")


if __name__ == "__main__":
    main()