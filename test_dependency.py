from unittest.mock import patch
from src.app.retrieval.dependency import analyze_symbol, question_direction
from src.app.retrieval.graph_expander import neighbors
from src.app.schemas.retrieval import ContextEntity
from src.app.generation.pipeline import generate_answer
from test_generation import fixture, FakeLLM
import pytest


def entity(name):
    return ContextEntity(graph_node_id=name, entity_type="function", qualified_name=name,
                         file_path="order.py", start_line=1, end_line=2, source_code="def f(): pass")


def test_reverse_paths_and_cycle():
    def row(a, b, target):
        return dict(**entity(target).model_dump(), source_id=a, target_id=b,
                    relationship="CALLS", status="resolved")
    graph = {"charge": [row("pay", "charge", "pay")],
             "pay": [row("checkout", "pay", "checkout")],
             "checkout": [row("charge", "checkout", "charge")]}
    def lookup(driver, repo, node, limit, direction):
        assert direction == "in"
        return graph.get(node, [])
    with patch("src.app.retrieval.dependency.find_symbols", return_value=[entity("charge")]), \
         patch("src.app.retrieval.graph_expander.neighbors", side_effect=lookup):
        lines = analyze_symbol(None, "repo", "charge", "in")
    assert "Direct (1 hop)" in lines[1] and "pay" in lines[1]
    assert "Indirect (2 hop)" in lines[2] and "checkout" in lines[2]
    assert len(lines) == 4


def test_out_query():
    with patch("src.app.retrieval.graph_expander.run_query", return_value=[]) as run:
        neighbors(None, "repo", "x", 8, "out")
        assert "]->(b)" in run.call_args.args[1]
        assert "min(CASE" in run.call_args.args[1]
        neighbors(None, "repo", "x", 8, "in")
        assert "<-[r:" in run.call_args.args[1]


def test_direction():
    assert question_direction("What is payment dependent on?") == "out"
    assert question_direction("What breaks if I modify charge()?") == "in"
    assert question_direction("What is impacted by this?") == "in"
    assert question_direction("Who calls charge()?") == "in"
    assert question_direction("What is payment?") == "both"


def test_bad_citation():
    with pytest.raises(ValueError, match="citations"):
        generate_answer(fixture(), FakeLLM({"answer": "Evidence [S1] [S9, nonsense]", "insufficient_context": False}))



def test_modify_question_routes_reverse():
    assert question_direction("what if i modify payment function") == "in"


def test_directional_uncited_answer_falls_back_to_graph():
    result = fixture().model_copy(update={"traversal_direction": "in"})
    llm = FakeLLM({"answer": "Unsupported prediction", "insufficient_context": False})
    answer = generate_answer(result, llm)
    assert llm.calls == 2
    assert answer.insufficient_context
    assert "Unsupported prediction" not in answer.answer
    assert "a [S1]" in answer.answer and "b [S2]" in answer.answer
    assert len(answer.citations) == 2
