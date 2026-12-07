"""Tests for the answer rules. A fake model is used, so no API key is needed."""
import json

import pytest

import qa_engine
from qa_engine import REFUSAL, QAEngine, verify
from rag_pipeline import HybridRetriever, ingest

CHUNKS = [{"chunk_id": f"doc{n}:0", "text": f"fact {n}", "metadata": {"doc_id": f"doc{n}", "title": f"Doc {n}"}}
          for n in (1, 2)]


def reply(answer, supported=True):
    return json.dumps({"supported": supported, "answer": answer})


def test_cited_answer_is_renumbered():
    answer, citations, _ = verify(reply("The limit is $4.5 million. [2]"), CHUNKS)
    assert answer == "The limit is $4.5 million [1]."
    assert [c["doc_id"] for c in citations] == ["doc2"]


@pytest.mark.parametrize("bad", [
    reply("Cited [1]. Not cited."),
    reply("Made up source [9]."),
    reply("anything [1].", supported=False),
    "not json",
])
def test_unsafe_replies_become_refusals(bad):
    answer, citations, _ = verify(bad, CHUNKS)
    assert answer == REFUSAL and citations == []


def test_restricted_text_never_reaches_the_model(tmp_path, monkeypatch):
    monkeypatch.setattr(qa_engine, "TRACE_DIR", tmp_path)
    ingest()
    prompts = []

    def fake_llm(prompt):
        prompts.append(prompt)
        return reply("", supported=False)

    result = QAEngine(HybridRetriever(), llm=fake_llm).ask("What was Q3 revenue?", "intern")
    assert result["answer"] == REFUSAL and result["grounded"] is False and result["citations"] == []
    assert not any("4.2 million" in p or "Q3 Revenue Report" in p for p in prompts)
    trace = json.loads((tmp_path / f"{result['trace_id']}.json").read_text(encoding="utf-8"))
    assert trace["access_filter"] == {"role_intern": True} and "total" in trace["latency_ms"]
