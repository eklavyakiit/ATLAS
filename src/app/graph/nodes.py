import os

from neo4j import Driver

from .schema import NodeLabel
from ..resolution.symbol_table import SymbolTable, file_id


def scoped_id(repo_url: str, local_id: str) -> str:

    return f"{repo_url}::{local_id}"


def insert_nodes(
    driver: Driver,
    label: NodeLabel,
    nodes: list[dict]
):

    if not nodes:
        return

    query = f"""
    UNWIND $nodes AS node

    MERGE (n:{label.value} {{id: node.id}})

    SET n += node
    """

    driver.execute_query(
        query,
        nodes=nodes,
        database_=os.getenv("NEO4J_DATABASE") or None
    )

    print(f"Processed {len(nodes)} {label.value} nodes")


def create_nodes(
    driver: Driver,
    repo_url: str,
    source_files,
    parsed_files
):

    repository_id = scoped_id(repo_url, "repository")

    repository_nodes = [
        {
            "id": repository_id,
            "name": repo_url.rstrip("/").split("/")[-1].removesuffix(".git"),
            "url": repo_url
        }
    ]

    file_nodes = []
    class_nodes = []
    function_nodes = []

    # Prepare file nodes
    for file in source_files:

        file_nodes.append({
            "id": scoped_id(
                repo_url,
                file_id(file.relative_path)
            ),
            "repository_id": repository_id,
            **file.model_dump(exclude={"content"})
        })

    # Reuse Module 3's symbol table
    symbol_table = SymbolTable(parsed_files)

    # Prepare class and function nodes
    for local_id, entity in symbol_table.entities.items():

        node = {
            "id": scoped_id(repo_url, local_id),
            "repository_id": repository_id,
            **entity.model_dump()
        }

        if local_id.startswith("class:"):
            class_nodes.append(node)

        elif local_id.startswith("function:"):
            function_nodes.append(node)

    # Insert all four categories
    insert_nodes(
        driver, NodeLabel.REPOSITORY, repository_nodes
    )

    insert_nodes(
        driver, NodeLabel.FILE, file_nodes
    )

    insert_nodes(
        driver, NodeLabel.CLASS, class_nodes
    )

    insert_nodes(
        driver, NodeLabel.FUNCTION, function_nodes
    )