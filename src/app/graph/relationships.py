import os
import json

from collections import defaultdict
from neo4j import Driver

from .schema import NodeLabel, RelationshipType
from .nodes import scoped_id
from ..schemas.relationships import ResolutionResult


def get_node_label(local_id: str):

    if local_id == "repository":
        return NodeLabel.REPOSITORY

    prefix = local_id.split(":", 1)[0]

    labels = {
        "file": NodeLabel.FILE,
        "class": NodeLabel.CLASS,
        "function": NodeLabel.FUNCTION
    }

    return labels.get(prefix)


def create_relationships(
    driver: Driver,
    repo_url: str,
    resolution: ResolutionResult
):

    groups = defaultdict(list)

    skipped = 0
    processed = 0

    for relationship in resolution.relationships:

        source_label = get_node_label(
            relationship.source_id
        )

        target_label = get_node_label(
            relationship.target_id
        )

        if (
            source_label is None
            or target_label is None
            or relationship.status not in ("resolved", "inferred")
        ):
            skipped += 1
            continue

        relationship_type = RelationshipType(
            relationship.relationship_type
        )

        row = relationship.model_dump()

        row["source_id"] = scoped_id(
            repo_url, relationship.source_id
        )

        row["target_id"] = scoped_id(
            repo_url, relationship.target_id
        )

        # Identify each relationship using its source location
        row["edge_id"] = json.dumps([
            row["source_id"],
            row["target_id"],
            row["relationship_type"],
            row["file_path"],
            row["line_number"],
            row["column"]
        ])

        key = (
            source_label,
            relationship_type,
            target_label
        )

        groups[key].append(row)

    for (source, rel_type, target), rows in groups.items():

        query = f"""
        UNWIND $rows AS row

        MATCH (a:{source.value} {{id: row.source_id}})

        MATCH (b:{target.value} {{id: row.target_id}})

        MERGE (a)-[r:{rel_type.value}
            {{id: row.edge_id}}]->(b)

        SET r.file_path = row.file_path,
            r.line_number = row.line_number,
            r.column = row.column,
            r.status = row.status

        RETURN count(r) AS processed
        """

        records, _, _ = driver.execute_query(
            query,
            rows=rows,
            database_=os.getenv("NEO4J_DATABASE") or None
        )

        count = records[0]["processed"]

        processed += count
        skipped += len(rows) - count

        print(f"Processed {count} {rel_type.value} relationships")

    print(f"\nTotal relationships processed: {processed}")
    print(f"Skipped relationships: {skipped}")