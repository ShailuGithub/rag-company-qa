from rag_pipeline import build_chunks, chunk_markdown


def chunks_of(doc_id):
    return [c for c in build_chunks() if c["metadata"]["doc_id"] == doc_id]


def test_every_document_is_chunked():
    assert len({c["metadata"]["doc_id"] for c in build_chunks()}) == 32


def test_heading_path_is_kept_for_docx_and_pdf():
    assert "Travel and Expense Policy > Meals" in [c["metadata"]["heading_path"] for c in chunks_of("hr_travel_policy")]
    assert "Q3 Revenue Report > Margin" in [c["metadata"]["heading_path"] for c in chunks_of("fin_q3_revenue")]


def test_tables_stay_whole():
    for doc_id, first, last in [("fin_q3_revenue", "Ledger Cloud", "Services"),
                                ("hr_travel_policy", "Metro", "Other"),
                                ("fin_procurement", "Up to $1,000", "Above $10,000")]:
        assert any(f"| {first} |" in c["text"] and f"| {last} |" in c["text"] for c in chunks_of(doc_id))


def test_long_table_is_not_split():
    table = "| a | b |\n|---|---|\n" + "| 1 | 2 |\n" * 50
    chunks = chunk_markdown(f"# T\n\n## S\n\nintro\n\n{table.strip()}", max_chars=100)
    assert sum("| a | b |" in c["text"] for c in chunks) == 1
    assert chunks[-1]["text"].count("| 1 | 2 |") == 50


def test_document_without_rule_is_executive_only():
    meta = chunks_of("legal_unclassified_note")[0]["metadata"]
    assert meta["sensitivity"] == "restricted"
    assert [k for k, v in meta.items() if k.startswith("role_") and v] == ["role_executive"]


def test_intern_cannot_see_finance_revenue():
    assert not any(c["metadata"]["role_intern"] for c in chunks_of("fin_q3_revenue"))
