"""Turns a folder of company documents into a searchable, access-controlled index.

Steps: load -> convert to Markdown -> chunk by section -> attach access rules -> embed -> store.

Run:  python rag_pipeline.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import fs_tools

ROOT = Path(__file__).parent
DOCS_DIR = "data/documents"
RULES_FILE = ROOT / "data" / "access_rules.json"
DB_DIR = ROOT / "chroma_db"
COLLECTION = "company_docs"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MAX_CHUNK_CHARS = 1200

ROLES = ["intern", "employee", "engineer", "hr_manager", "finance_manager", "legal_counsel", "executive"]

# Used when a document has no declared rule: deny by default.
MOST_RESTRICTIVE = {"department": "unknown", "sensitivity": "restricted", "allowed_roles": ["executive"]}


# ---------------------------------------------------------------- loading

def _table_to_markdown(rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return "\n".join(lines)


def _docx_to_markdown(path: Path) -> str:
    from docx import Document
    from docx.table import Table

    blocks = []
    for item in Document(str(path)).iter_inner_content():  # paragraphs and tables, in order
        if isinstance(item, Table):
            blocks.append(_table_to_markdown([[c.text.strip() for c in r.cells] for r in item.rows]))
        elif item.text.strip():
            style = item.style.name if item.style is not None else ""
            level = int(style.split()[-1]) if style.startswith("Heading") else 0
            blocks.append(f"{'#' * level} {item.text}".strip())
    return "\n\n".join(blocks)


def _pdf_to_markdown(path: Path) -> str:
    """PDFs have no heading tags, so headings are found by font size and tables by shared rows."""
    from pypdf import PdfReader

    blocks: list[str] = []
    paragraph: list[str] = []
    table: list[list[str]] = []

    def flush():
        if paragraph:
            blocks.append(" ".join(paragraph))
            paragraph.clear()
        if table:
            blocks.append(_table_to_markdown(table))
            table.clear()

    for page in PdfReader(str(path)).pages:
        rows: dict[int, list[tuple[float, float, str]]] = {}

        def visit(text, cm, tm, _font, size):
            if text.strip():
                x = tm[4] * cm[0] + cm[4]
                y = tm[5] * cm[3] + cm[5]
                rows.setdefault(round(y), []).append((x, size, text.strip()))

        page.extract_text(visitor_text=visit)

        for y in sorted(rows, reverse=True):  # top of the page first
            cells = sorted(rows[y])
            size = cells[0][1]
            if size >= 13:  # heading
                flush()
                level = 1 if size >= 17 else 2
                blocks.append(f"{'#' * level} {' '.join(c[2] for c in cells)}")
            elif len(cells) > 1:  # several columns on one line: a table row
                if paragraph:
                    flush()
                table.append([c[2] for c in cells])
            else:
                if table:
                    flush()
                paragraph.append(cells[0][2])
    flush()
    return "\n\n".join(blocks)


def load_documents(directory: str = DOCS_DIR) -> list[dict]:
    """Load every supported file, using the Milestone 1 file system tools."""
    files = fs_tools.list_files(directory)
    if isinstance(files, dict):
        raise FileNotFoundError(files["error"])

    documents = []
    for info in files:
        result = fs_tools.read_file(info["path"])
        if not result["success"]:
            print(f"Skipping {info['name']}: {result['error']}")
            continue
        path = fs_tools.BASE_DIR / info["path"]
        if path.suffix.lower() == ".pdf":
            markdown = _pdf_to_markdown(path)
        elif path.suffix.lower() == ".docx":
            markdown = _docx_to_markdown(path)
        else:
            markdown = path.read_text(encoding="utf-8")
        documents.append({"doc_id": path.stem, "source_path": info["path"], "markdown": markdown})
    return documents


# ---------------------------------------------------------------- chunking

def chunk_markdown(markdown: str, max_chars: int = MAX_CHUNK_CHARS) -> list[dict]:
    """One chunk per section. Long sections split between blocks; a table is never cut."""
    chunks: list[dict] = []
    headings: list[tuple[int, str]] = []
    blocks: list[str] = []

    def emit():
        heading_path = " > ".join(title for _, title in headings)
        current = ""
        for block in blocks:
            if current and len(current) + len(block) > max_chars:
                chunks.append({"heading_path": heading_path, "text": current})
                current = ""
            current = f"{current}\n\n{block}".strip()
        if current:
            chunks.append({"heading_path": heading_path, "text": current})
        blocks.clear()

    for block in markdown.split("\n\n"):
        block = block.strip()
        if block.startswith("#"):
            emit()
            level = len(block) - len(block.lstrip("#"))
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, block.lstrip("#").strip()))
        elif block:
            blocks.append(block)
    emit()
    return chunks


# ---------------------------------------------------------------- metadata and access control

def load_access_rules() -> dict:
    return json.loads(RULES_FILE.read_text(encoding="utf-8"))


def build_chunks(directory: str = DOCS_DIR) -> list[dict]:
    rules = load_access_rules()
    chunks = []
    for doc in load_documents(directory):
        rule = rules.get(doc["doc_id"], MOST_RESTRICTIVE)
        parts = chunk_markdown(doc["markdown"])
        title = parts[0]["heading_path"].split(" > ")[0] if parts else doc["doc_id"]
        for index, part in enumerate(parts):
            metadata = {
                "doc_id": doc["doc_id"],
                "chunk_id": f"{doc['doc_id']}:{index}",
                "title": title,
                "heading_path": part["heading_path"],
                "source_path": doc["source_path"],
                "department": rule["department"],
                "sensitivity": rule["sensitivity"],
            }
            # One true/false flag per role, so the vector database can filter during the search.
            metadata.update({f"role_{role}": role in rule["allowed_roles"] for role in ROLES})
            chunks.append({"id": metadata["chunk_id"], "text": part["text"], "metadata": metadata})
    return chunks


# ---------------------------------------------------------------- embeddings and storage

def get_embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)


def get_collection():
    import chromadb

    client = chromadb.PersistentClient(path=str(DB_DIR))
    return client.get_or_create_collection(
        COLLECTION, embedding_function=None, metadata={"hnsw:space": "cosine"}
    )


def ingest() -> int:
    chunks = build_chunks()
    # The heading path is embedded with the text, so "Meals" is known to belong to the travel policy.
    texts = [f"{c['metadata']['heading_path']}\n{c['text']}" for c in chunks]
    vectors = get_embedder().encode(texts, normalize_embeddings=True).tolist()
    # Update in place instead of deleting the collection, so a running app keeps working.
    collection = get_collection()
    stale = set(collection.get(include=[])["ids"]) - {c["id"] for c in chunks}
    if stale:
        collection.delete(ids=list(stale))
    collection.upsert(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        embeddings=vectors,
        metadatas=[c["metadata"] for c in chunks],
    )
    return collection.count()


# ---------------------------------------------------------------- hybrid search

TOP_K = 5
RRF_K = 60  # standard constant for reciprocal rank fusion
STOP_WORDS = set("a an and are be by can do does for from how i in is it many much of on or our the to "
                 "was we what when which who will with".split())


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS]


class HybridRetriever:
    """Keyword (BM25) and semantic search, both restricted to what the role may read."""

    def __init__(self, collection=None, embedder=None):
        self.collection = collection or get_collection()
        self.embedder = embedder or get_embedder()

    def semantic(self, question: str, role: str, limit: int = 20) -> list[tuple[str, float]]:
        vector = self.embedder.encode([question], normalize_embeddings=True).tolist()
        found = self.collection.query(query_embeddings=vector, n_results=limit, where=self._filter(role))
        return [(i, 1 - distance) for i, distance in zip(found["ids"][0], found["distances"][0])]

    def keyword(self, question: str, role: str, limit: int = 20) -> list[tuple[str, float]]:
        from rank_bm25 import BM25Okapi

        # The index is built only from allowed chunks, so restricted text is never even scored.
        allowed = self.collection.get(where=self._filter(role))
        if not allowed["ids"]:
            return []
        index = BM25Okapi([tokenize(f"{m['heading_path']} {d}")
                           for d, m in zip(allowed["documents"], allowed["metadatas"])])
        words = tokenize(question)
        scores = index.get_scores(words)
        ranked = sorted(zip(allowed["ids"], scores), key=lambda pair: pair[1], reverse=True)
        return [(i, float(score)) for i, score in ranked[:limit] if score > 0]

    def search(self, question: str, role: str, top_k: int = TOP_K, mode: str = "hybrid") -> list[dict]:
        """Return the best chunks. mode is 'hybrid', 'semantic' or 'keyword'."""
        semantic = self.semantic(question, role) if mode != "keyword" else []
        keyword = self.keyword(question, role) if mode != "semantic" else []

        # Reciprocal rank fusion: a chunk scores by its position in each list, not by raw score.
        fused: dict[str, float] = {}
        for ranking in (semantic, keyword):
            for rank, (chunk_id, _) in enumerate(ranking, start=1):
                fused[chunk_id] = fused.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
        best = sorted(fused, key=lambda i: fused[i], reverse=True)[:top_k]
        if not best:
            return []

        stored = self.collection.get(ids=best)
        by_id = {i: (d, m) for i, d, m in zip(stored["ids"], stored["documents"], stored["metadatas"])}
        return [{"chunk_id": i, "text": by_id[i][0], "metadata": by_id[i][1],
                 "semantic_score": dict(semantic).get(i), "keyword_score": dict(keyword).get(i),
                 "score": fused[i]} for i in best]

    @staticmethod
    def _filter(role: str) -> dict:
        if role not in ROLES:
            raise ValueError(f"Unknown role '{role}'")
        return {f"role_{role}": True}


if __name__ == "__main__":
    print(f"Indexed {ingest()} chunks")
