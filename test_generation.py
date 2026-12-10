import json
import pytest

from src.app.generation.context_builder import build_context
from src.app.generation.pipeline import generate_answer
from src.app.schemas.retrieval import ContextEntity, GraphEdge, HybridResult


def fixture():
    def entity(id, code):
        return ContextEntity(graph_node_id=id, entity_type="function", qualified_name=id,
                             file_path="example.py", start_line=1, end_line=2, source_code=code)
    return HybridResult(repository_url="example", query="How does it work?",
                        entities=[entity("a", "def a(): return b()"), entity("b", "def b(): return 1")],
                        relationships=[GraphEdge(source_id="a", target_id="b", relationship="CALLS")])


class FakeLLM:
    def __init__(self, answer=None):
        self.answer = answer or {"answer": "a calls b [S1] [S2]", "citation_ids": ["S1", "S2"], "insufficient_context": False}
        self.calls = 0

    def generate(self, messages):
        self.calls += 1
        return json.dumps(self.answer)


def test_context_edges_and_sources():
    context, sources = build_context(fixture())
    assert list(sources) == ["S1", "S2"]
    assert json.loads(context)["relationships"][0]["target"] == "S2"


def test_budget_and_no_dangling_edges():
    context, sources = build_context(fixture(), 250)
    assert len(context) <= 250
    assert len(sources) == 1
    assert json.loads(context)["relationships"] == []


def test_answer_citations():
    answer = generate_answer(fixture(), FakeLLM())
    assert answer.citations[0].file_path == "example.py"
    assert len(answer.citations) == 2


def test_empty_context_skips_api():
    llm = FakeLLM()
    result = fixture().model_copy(update={"entities": []})
    assert generate_answer(result, llm).insufficient_context
    assert llm.calls == 0


def test_invalid_citation():
    llm = FakeLLM({"answer": "Invented [S9]", "citation_ids": ["S9"], "insufficient_context": False})
    with pytest.raises(ValueError, match="citations"):
        generate_answer(fixture(), llm)


def test_missing_inline_citation():
    llm = FakeLLM({"answer": "Unsupported", "citation_ids": ["S1"], "insufficient_context": False})
    with pytest.raises(ValueError, match="citations"):
        generate_answer(fixture(), llm)



def test_grouped_citations():
    llm = FakeLLM({"answer": "a calls b [S1, S2]", "citation_ids": ["S1", "S2"], "insufficient_context": False})
    assert len(generate_answer(fixture(), llm).citations) == 2
    assert llm.calls == 1


def test_retry_recovers():
    class RetryLLM(FakeLLM):
        def generate(self, messages):
            self.calls += 1
            if self.calls == 1:
                return '{invalid json'
            return json.dumps(self.answer)
    llm = RetryLLM()
    assert len(generate_answer(fixture(), llm).citations) == 2
    assert llm.calls == 2


def test_redundant_citation_list_does_not_override_inline():
    llm = FakeLLM({"answer": "a calls b [S1] [S2]", "citation_ids": ["S1"], "insufficient_context": False})
    assert [c.source_id for c in generate_answer(fixture(), llm).citations] == ["S1", "S2"]
    assert llm.calls == 1


def test_no_redundant_citation_list_required():
    llm = FakeLLM({"answer": "a calls b [ S1, S2 ]", "insufficient_context": False})
    assert len(generate_answer(fixture(), llm).citations) == 2


def test_unknown_inline_id_rejected_even_without_declared_ids():
    llm = FakeLLM({"answer": "a calls b [S1, S9]", "insufficient_context": False})
    with pytest.raises(ValueError, match="citations"):
        generate_answer(fixture(), llm)
