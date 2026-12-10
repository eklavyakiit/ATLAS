from neo4j import Driver

from .connection import get_driver
from .constraints import initialize_constraints
from .nodes import create_nodes, scoped_id
from .relationships import create_relationships
from .queries import run_query
from ..schemas.relationships import ResolutionResult
from ..schemas.entities import ParsedFile
from ..ingestion.file_reader import SourceFile


def graph_summary(driver: Driver, repo_url: str):
    repository_id = scoped_id(repo_url, "repository")
    node_counts = run_query(
        driver,
        """
        MATCH (n)
        WHERE n.id = $repository_id OR n.repository_id = $repository_id
        RETURN labels(n) AS labels, count(n) AS total
        ORDER BY labels
        """,
        repository_id=repository_id
    )
    relationship_counts = run_query(
        driver,
        """
        MATCH (a)-[r]->(b)
        WHERE (a.id = $repository_id OR a.repository_id = $repository_id)
          AND (b.id = $repository_id OR b.repository_id = $repository_id)
        RETURN type(r) AS relationship, count(r) AS total
        ORDER BY relationship
        """,
        repository_id=repository_id
    )
    return {"nodes": node_counts, "relationships": relationship_counts}


def build_graph(
    repo_url: str,
    source_files: list[SourceFile],
    parsed_files: list[ParsedFile],
    resolution: ResolutionResult
):
    with get_driver() as driver:
        driver.verify_connectivity()
        initialize_constraints(driver)
        create_nodes(driver, repo_url, source_files, parsed_files)
        create_relationships(driver, repo_url, resolution)
        return graph_summary(driver, repo_url)
