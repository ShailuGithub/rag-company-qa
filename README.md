# Production RAG Q&A over Company Documents

Ask questions about company documents and get cited answers, limited to what your role may read.
The company ("Meridian Software") and all documents are made up.

## Setup

Python 3.12 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file with your Gemini key (never commit it):

```
GEMINI_API_KEY=your_key
```

## Ingest the documents

```bash
python data/make_documents.py   # only needed to regenerate the sample files
python rag_pipeline.py
```

## Ask a question

```bash
python qa_engine.py "What is the daily meal limit when travelling?" employee
python app.py                   # web page at http://127.0.0.1:8000
```

Roles: `intern`, `employee`, `engineer`, `hr_manager`, `finance_manager`, `legal_counsel`, `executive`.

## How it works

1. **Load** PDF, DOCX, Markdown and text files (using the Milestone 1 file system tools).
2. **Chunk by structure.** One chunk per section with its heading path; tables are never cut.
3. **Access rules** from `data/access_rules.json` are stored on every chunk. A document with no rule is readable by `executive` only.
4. **Hybrid search**: embeddings (`all-MiniLM-L6-v2`, ChromaDB) and BM25, merged with reciprocal rank fusion, top 5.
   The role filter is applied inside both searches.
5. **Answer** with Gemini. The code rejects the answer unless every sentence cites a source that was provided.
6. **Trace** each question to `traces/<trace_id>.json`: filters, chunks and scores, prompt, answer, latency.

A refusal never says whether a restricted document exists.

### Chunk metadata

`doc_id`, `chunk_id`, `title`, `heading_path`, `source_path`, `department`, `sensitivity`, and one `role_<name>` flag per role.

## Tests and evaluation

```bash
pytest                          # no API key needed
python evals/run_evals.py       # 32 questions; needs the key
```

The evaluation fails if any metric is below its threshold or a single leak is found.
`.github/workflows/evals.yml` runs both on every pull request (add `GEMINI_API_KEY` as a repository secret).

## Results

22 answerable questions, 7 permission traps, 3 unanswerable questions.

| Metric | Result | Threshold |
|---|---|---|
| Recall@5 | 1.00 | 0.90 |
| MRR | 1.00 | 0.80 |
| Answer correctness | 1.00 | 0.85 |
| Citation accuracy | 1.00 | 0.85 |
| Faithfulness (model as judge) | 0.95 to 1.00 | 0.90 |
| Refusal accuracy | 1.00 | 1.00 |
| Permission leak rate | 0.00 | 0.00 |

| Latency stage | p50 (ms) | p95 (ms) |
|---|---|---|
| Retrieval | 22 | 28 |
| Generation | 1250 | 7582 |
| Total | 1256 | 7347 |

Experiments (chunking, search modes, one failure and its fix) are in `notebooks/experiments.ipynb`.

## Limitations

- The corpus is small and clean, so these scores say little about large, messy document sets.
- PDF headings are detected by font size, which suits these files but not every PDF.
- The citation check confirms a source is cited; whether it supports the sentence is only measured in the evaluation.
- Faithfulness varies between runs: one multi-source question is sometimes answered with only one of the two sources it needs.
- Correctness is checked by looking for the expected fact in the answer.
- The web page lets you choose a role for demonstration. A real system would take the role from a signed-in user.

Practice line.
