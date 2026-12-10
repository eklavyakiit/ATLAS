import os

from neo4j import Driver
from .schema import NodeLabel


def initialize_constraints(driver: Driver):

    database = os.getenv("NEO4J_DATABASE") or None

    for label in NodeLabel:

        query = f"""
        CREATE CONSTRAINT {label.value.lower()}_id_unique
        IF NOT EXISTS
        FOR (n:{label.value})
        REQUIRE n.id IS UNIQUE
        """

        driver.execute_query(
            query,
            database_=database
        )

        print(f"Constraint initialized: {label.value}")

    for label in (NodeLabel.FUNCTION, NodeLabel.CLASS):
        for prop in ("name", "qualified_name"):
            driver.execute_query(
                f"CREATE INDEX {label.value.lower()}_repo_{prop} IF NOT EXISTS "
                f"FOR (n:{label.value}) ON (n.repository_id, n.{prop})",
                database_=database,
            )