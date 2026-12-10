from evaluate_rag import retrieval_metrics, summarize


def test_retrieval():
    assert retrieval_metrics(["x", "a", "b"], ["a", "b", "c"], 3) == {
        "recall": 2/3, "precision": 2/3, "mrr": 1/2}
    assert retrieval_metrics(["a", "a"], ["a"], 2)["precision"] == 0.5
    assert retrieval_metrics([], [], 3) is None
    assert retrieval_metrics([], ["a"], 3)["recall"] == 0


def test_summary():
    rows = [{"vector":{"metrics":{"recall":0.5,"precision":0.25,"mrr":1}},
             "hybrid":{"metrics":{"recall":1,"precision":0.5,"mrr":1}}},
            {"vector":{"error":"Timeout"},"hybrid":{"metrics":None,"abstention_flag":True}}]
    s = summarize(rows)
    assert s["vector"]["errors"] == 1
    assert s["hybrid"]["recall"] == 1
    assert s["hybrid"]["abstention_flag"] == 1

def test_evaluate_both_modes(monkeypatch):
    import evaluate_rag as ev
    from src.app.schemas.retrieval import ContextEntity, HybridResult
    e = ContextEntity(graph_node_id="a", entity_type="function", qualified_name="f",
                      file_path="x.py", start_line=1, end_line=1, source_code="def f(): pass")
    monkeypatch.setattr(ev, "retrieve_seeds", lambda *args: [e])
    monkeypatch.setattr(ev, "hybrid_search", lambda *args, **kwargs:
                        HybridResult(repository_url=ev.REPO, query="q", entities=[e], relationships=[]))
    rows = ev.evaluate([{"id":"q","question":"q","expected":["x.py:f"],"reference":"f"}],
                       None, None, None, 2)
    assert rows[0]["vector"]["metrics"]["precision"] == 0.5
    assert rows[0]["hybrid"]["metrics"]["recall"] == 1
