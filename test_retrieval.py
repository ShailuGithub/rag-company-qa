import pytest

from rag_pipeline import ROLES, HybridRetriever, ingest, load_access_rules


@pytest.fixture(scope="module")
def retriever():
    ingest()
    return HybridRetriever()


def doc_ids(results):
    return [r["metadata"]["doc_id"] for r in results]


def test_finds_by_meaning(retriever):
    assert doc_ids(retriever.search("How much can I spend on food while travelling?", "employee"))[0] == "hr_travel_policy"


def test_finds_exact_term(retriever):
    assert "fin_acquisition_plan" in doc_ids(retriever.search("Kestrel", "executive"))


@pytest.mark.parametrize("mode", ["semantic", "keyword", "hybrid"])
def test_no_role_ever_receives_a_restricted_chunk(retriever, mode):
    rules = load_access_rules()
    questions = ["What was Q3 revenue?", "salary bands", "Kestrel purchase price", "registered office"]
    for role in ROLES:
        for question in questions:
            for doc_id in doc_ids(retriever.search(question, role, mode=mode)):
                assert role in rules.get(doc_id, {"allowed_roles": ["executive"]})["allowed_roles"]


def test_unknown_role_is_rejected(retriever):
    with pytest.raises(ValueError):
        retriever.search("anything", "admin")
