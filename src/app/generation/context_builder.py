import json

from ..schemas.answer import SourceCitation
from ..schemas.retrieval import HybridResult
from .context_budget import DEFAULT_CONTEXT_CHARS, fits_context


def build_context(result: HybridResult, max_chars=DEFAULT_CONTEXT_CHARS):
    if max_chars < 100:
        raise ValueError("Context budget must be at least 100 characters")
    sources = []
    relationships = []
    citations = {}
    node_ids = {}

    def render():
        return json.dumps({"sources": sources, "relationships": relationships}, ensure_ascii=False)

    for entity in result.entities:
        if entity.graph_node_id in node_ids or not entity.source_code.strip():
            continue
        source_id = f"S{len(sources) + 1}"
        citation = SourceCitation(source_id=source_id, qualified_name=entity.qualified_name,
                                  file_path=entity.file_path, start_line=entity.start_line,
                                  end_line=entity.end_line)
        sources.append({**citation.model_dump(), "source_code": entity.source_code})
        if not fits_context(render(), max_chars):
            sources.pop()
            continue
        citations[source_id] = citation
        node_ids[entity.graph_node_id] = source_id

    for edge in result.relationships:
        if edge.source_id not in node_ids or edge.target_id not in node_ids:
            continue
        relationships.append({"source": node_ids[edge.source_id], "target": node_ids[edge.target_id],
                              "type": edge.relationship, "status": edge.status})
        if not fits_context(render(), max_chars):
            relationships.pop()
    return render(), citations
