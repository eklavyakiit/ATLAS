import os

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()


def get_driver():

    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")

    if not all([uri, username, password]):
        raise ValueError("Missing Neo4j credentials")

    driver = GraphDatabase.driver(
        uri,
        auth=(username, password)
    )

    return driver