"""The knowledge base: crawled page text, cut into chunks, embedded, stored in Chroma.

Phase 3 (email drafting) will SEARCH this by meaning ("what does this company do with
data pipelines?") and get back the most relevant chunks, each with its source URL. That
search-then-answer pattern is RAG (retrieval-augmented generation).

  chunk   = a small piece of a page (~800 characters), so a search returns the relevant
            paragraph, not a whole page.
  embed   = turn a chunk into a list of numbers (a vector) where similar meanings end up
            close together. Chroma compares vectors to find the closest chunks.
"""

from functools import lru_cache

import chromadb
from chromadb.utils import embedding_functions

from job_scout import config
from job_scout.research.crawl import Page

COLLECTION = "company_pages"
CHUNK_CHARS = 800  # the embedding model reads ~256 tokens (~1,000 chars); longer gets cut off
OVERLAP_CHARS = 150  # repeat the end of one chunk at the start of the next, so a fact
#                      that straddles a boundary still appears whole in one chunk


@lru_cache(maxsize=1)
def embedder():
    """THE place that decides the embedding model. Swap this one function to change it.

    Now: Chroma's built-in all-MiniLM-L6-v2, run locally via ONNX (no server, free;
    ~80 MB model downloaded once on first use). Later, with Ollama installed:
        embedding_functions.OllamaEmbeddingFunction(model_name="nomic-embed-text", url=...)
    NOTE: changing the model means re-embedding everything; vectors from two different
    models live in different "maps" and can't be compared.
    """
    return embedding_functions.DefaultEmbeddingFunction()


@lru_cache(maxsize=4)
def collection(name: str = COLLECTION):
    """`company_pages` = the real knowledge base (2a). The 2b agent uses its own scratch
    collection, `agent_pages`, so it can only search pages it fetched itself."""
    client = chromadb.PersistentClient(path=config.CHROMA_PATH)  # embedded, saved to a folder
    return client.get_or_create_collection(
        name,
        embedding_function=embedder(),
        metadata={"hnsw:space": "cosine"},  # compare by angle between vectors (standard for text)
    )


def chunk_text(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Split on line breaks (paragraphs) where possible, packing lines up to `size` chars.
    A single line longer than `size` is cut by characters. Neighbouring chunks overlap."""
    pieces: list[str] = []
    for line in text.split("\n"):
        while len(line) > size:  # very long paragraph: hard cut
            pieces.append(line[:size])
            line = line[size - overlap :]
        if line.strip():
            pieces.append(line)

    chunks, current = [], ""
    for piece in pieces:
        if current and len(current) + 1 + len(piece) > size:
            chunks.append(current)
            current = current[-overlap:]  # carry the tail over: the overlap
        current = f"{current}\n{piece}" if current else piece
    if current.strip():
        chunks.append(current)
    return chunks


def index_company(domain: str, company_name: str, pages: list[Page]) -> int:
    """Replace this company's chunks with fresh ones. Returns how many were stored.

    IDs are '<url>#<n>', so re-indexing the same page OVERWRITES its chunks: idempotent,
    same idea as the SQLite upsert. We delete the company's old chunks first, because a
    page that shrank would otherwise leave its old extra chunks behind.
    """
    col = collection()
    col.delete(where={"domain": domain})
    return sum(add_page(domain, company_name, page) for page in pages)


def add_page(domain: str, company_name: str, page: Page, collection_name: str = COLLECTION) -> int:
    """Chunk, embed and store ONE page. Returns how many chunks were stored."""
    ids, docs, metas = [], [], []
    for n, chunk in enumerate(chunk_text(page.text)):
        ids.append(f"{page.url}#{n}")
        # A small header in each chunk ("contextual chunk header"): a chunk saying
        # "we use Kafka" is much more useful when it also says WHOSE page it is.
        docs.append(f"{company_name} ({page.page_type} page): {chunk}")
        metas.append({"domain": domain, "company": company_name, "url": page.url, "page_type": page.page_type})
    if ids:
        collection(collection_name).upsert(ids=ids, documents=docs, metadatas=metas)  # Chroma embeds `documents`
    return len(ids)


def search(query: str, domain: str | None = None, k: int = 5, collection_name: str = COLLECTION) -> list[dict]:
    """Semantic search. `domain` limits it to one company (a metadata filter)."""
    res = collection(collection_name).query(
        query_texts=[query], n_results=k, where={"domain": domain} if domain else None
    )
    return [
        {"text": doc, "url": meta["url"], "company": meta["company"], "distance": round(dist, 3)}
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0])
    ]
