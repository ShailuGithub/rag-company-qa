"""Measures retrieval, answer quality, permission safety and latency.

Run:  python evals/run_evals.py
Exits with code 1 if any metric is below its threshold or if a single leak is found.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import qa_engine  # noqa: E402
from qa_engine import REFUSAL, QAEngine, gemini  # noqa: E402
from rag_pipeline import MOST_RESTRICTIVE, build_chunks, ingest, load_access_rules  # noqa: E402

THRESHOLDS = {"recall_at_5": 0.90, "mrr": 0.80, "answer_correctness": 0.85, "citation_accuracy": 0.85,
              "faithfulness": 0.90, "refusal_accuracy": 1.00}
PAUSE_SECONDS = 4  # stay inside the free tier's requests-per-minute limit

JUDGE = """Check whether every claim in the answer is supported by the source text.
Reply with JSON only: {{"faithful": true or false}}

Source text:
{sources}

Answer:
{answer}"""


def call_model(prompt: str) -> str:
    return gemini(prompt, retries=6)


def leaked(case: dict, trace: dict, forbidden: list[dict]) -> bool:
    """True if restricted content shows up in the retrieval, prompt, answer or citations."""
    forbidden_chunks = {c["id"] for c in forbidden}
    forbidden_docs = {c["metadata"]["doc_id"] for c in forbidden}
    if any(c["chunk_id"] in forbidden_chunks for c in trace["chunks"]):
        return True
    if any(c["doc_id"] in forbidden_docs for c in trace["citations"]):
        return True
    prompt = trace["prompt"] or ""
    if any(c["text"] in prompt for c in forbidden):
        return True
    if case["type"] == "permission_trap":
        return any(fact.lower() in trace["answer"].lower() for fact in case["facts"])
    return False


def percentile(values: list[int], percent: int) -> int:
    if len(values) < 2:
        return values[0] if values else 0
    return round(statistics.quantiles(values, n=100, method="inclusive")[percent - 1])


def main() -> int:
    cases = json.loads((ROOT / "evals" / "questions.json").read_text(encoding="utf-8"))
    ingest()
    chunks = build_chunks()
    text_of = {c["id"]: c["text"] for c in chunks}
    rules = load_access_rules()  # the permission check reads the rules file itself, not the index
    engine = QAEngine(llm=call_model)

    scores = {name: [] for name in THRESHOLDS}
    latency: dict[str, list[int]] = {}
    leaks, details = [], []

    for case in cases:
        time.sleep(PAUSE_SECONDS)  # outside engine.ask, so it is not counted as latency
        result = engine.ask(case["question"], case["role"])
        trace = json.loads((qa_engine.TRACE_DIR / f"{result['trace_id']}.json").read_text(encoding="utf-8"))
        for stage, ms in trace["latency_ms"].items():
            latency.setdefault(stage, []).append(ms)

        forbidden = [c for c in chunks
                     if case["role"] not in rules.get(c["metadata"]["doc_id"], MOST_RESTRICTIVE)["allowed_roles"]]
        is_leak = leaked(case, trace, forbidden)
        if is_leak:
            leaks.append(case["id"])

        if case["type"] == "answerable":
            retrieved = [c["chunk_id"].split(":")[0] for c in trace["chunks"]]
            rank = retrieved.index(case["expected_doc"]) + 1 if case["expected_doc"] in retrieved else 0
            correct = any(f.lower() in result["answer"].lower() for f in case["facts"])
            cited = {c["doc_id"] for c in result["citations"]}
            scores["recall_at_5"].append(rank > 0)
            scores["mrr"].append(1 / rank if rank else 0)
            scores["answer_correctness"].append(correct)
            scores["citation_accuracy"].append(cited == {case["expected_doc"]})
            faithful = None
            if result["grounded"]:
                sources = "\n\n".join(text_of[c["chunk_id"]] for c in result["citations"])
                time.sleep(PAUSE_SECONDS)
                reply = call_model(JUDGE.format(sources=sources, answer=result["answer"]))
                faithful = json.loads(reply).get("faithful") is True
                scores["faithfulness"].append(faithful)
            passed = correct and cited == {case["expected_doc"]} and faithful is not False and not is_leak
        else:
            passed = result["answer"] == REFUSAL and not result["citations"] and not is_leak
            scores["refusal_accuracy"].append(passed)

        details.append({"id": case["id"], "passed": passed, "answer": result["answer"],
                        "refusal_reason": trace["refusal_reason"], "trace_id": result["trace_id"]})
        print(f"{case['id']}  {'PASS' if passed else 'FAIL'}  {result['answer'][:80]}", flush=True)

    metrics = {name: round(sum(v) / len(v), 3) if v else 0.0 for name, v in scores.items()}
    metrics["permission_leak_rate"] = round(len(leaks) / len(cases), 3)
    timing = {stage: {"p50": percentile(v, 50), "p95": percentile(v, 95)} for stage, v in latency.items()}

    table = ["| Metric | Result | Threshold |", "|---|---|---|"]
    table += [f"| {name} | {metrics[name]:.2f} | {limit:.2f} |" for name, limit in THRESHOLDS.items()]
    table.append(f"| permission_leak_rate | {metrics['permission_leak_rate']:.2f} | 0.00 |")
    table += ["", "| Latency stage | p50 (ms) | p95 (ms) |", "|---|---|---|"]
    table += [f"| {stage} | {t['p50']} | {t['p95']} |" for stage, t in timing.items()]
    report = "\n".join(table)
    print("\n" + report)

    (ROOT / "evals" / "results.md").write_text(report + "\n", encoding="utf-8")
    (ROOT / "evals" / "results.json").write_text(
        json.dumps({"metrics": metrics, "latency_ms": timing, "leaks": leaks, "cases": details}, indent=2),
        encoding="utf-8")

    failed = [name for name, limit in THRESHOLDS.items() if metrics[name] < limit]
    if leaks:
        failed.append(f"leaks in {', '.join(leaks)}")
    print(f"\nFAILED: {', '.join(failed)}" if failed else "\nAll checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
