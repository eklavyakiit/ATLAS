import os

from neo4j import Driver
from .nodes import scoped_id


def run_query(driver: Driver, query: str, **parameters):

    records, _, _ = driver.execute_query(
        query,
        parameters_=parameters,
        database_=os.getenv("NEO4J_DATABASE") or None,
        routing_="r"
    )

    return [record.data() for record in records]


def get_functions(driver: Driver, repo_url: str):

    query = """
    MATCH (f:Function)
    WHERE f.repository_id = $repository_id

    RETURN f.id AS id,
           f.name AS name,
           f.file_path AS file_path
    """

    return run_query(
        driver,
        query,
        repository_id=scoped_id(repo_url, "repository")
    )


def get_dependencies(driver: Driver, entity_id: str):

    query = """
    MATCH (a {id: $entity_id})-[r]->(b)

    RETURN b.id AS id,
           coalesce(b.name, b.filename) AS name,
           type(r) AS relationship,
           r.status AS status
    """

    return run_query(
        driver,
        query,
        entity_id=entity_id
    )


def get_dependents(driver: Driver, entity_id: str):

    query = """
    MATCH (a)-[r]->(b {id: $entity_id})

    RETURN a.id AS id,
           coalesce(a.name, a.filename) AS name,
           type(r) AS relationship,
           r.status AS status
    """

    return run_query(
        driver,
        query,
        entity_id=entity_id
    )


def get_call_chain(driver: Driver, function_id: str):

    query = """
    MATCH p = (f:Function {id: $function_id})
    -[:CALLS*1..3]->(target:Function)

    RETURN DISTINCT
        [node IN nodes(p) | node.qualified_name] AS chain,
        length(p) AS depth

    LIMIT 100
    """

    return run_query(
        driver,
        query,
        function_id=function_id
    )