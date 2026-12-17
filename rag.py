"""RAG over company documents (pgvector).

Documents are the .txt files in DOCS_DIR, one chunk per paragraph.
ask() returns {"answer", "sources"}; sync_session() returns change counts.
"""

import hashlib
from collections.abc import Iterator
from pathlib import Path, PureWindowsPath

from google.genai import types
from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, Index, text
from sqlmodel import Field, Session, SQLModel, create_engine, select

from config import DATABASE_URL, DOCS_DIR, EMBED_DIM, EMBED_MODEL, MODEL, TOP_K, client

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


# --- Models -------------------------------------------------------------------
class Document(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True, description="Document id")
    # File name inside DOCS_DIR (e.g. "product_guide.txt"), not a full path, so
    # a local run and a container (/app/Knowledge) can share the same index.
    path: str = Field(..., unique=True, description="File name in DOCS_DIR")
    file_hash: str = Field(..., description="The hash value of the file")
    embed_model: str = Field(..., description="The embedding model used for this file")


class Chunks(SQLModel, table=True):
    __table_args__ = (
        Index(
            "chunks_vector_hnsw",
            "vector",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"vector": "vector_cosine_ops"},
        ),
    )
    id: int | None = Field(default=None, primary_key=True, description="Chunk id")
    document_id: int = Field(
        foreign_key="document.id", index=True, description="Chunk foreign key"
    )
    text: str = Field(..., description="Chunk text")
    vector: list[float] = Field(sa_column=Column(Vector(EMBED_DIM)))


def init_db() -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with Session(engine) as session:
        yield session


# --- Helpers ------------------------------------------------------------------
def file_hash(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def delete_chunks(doc_id: int, session: Session) -> None:
    for c in session.exec(select(Chunks).where(Chunks.document_id == doc_id)).all():
        session.delete(c)


def embed(texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    result = client.models.embed_content(
        model=EMBED_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type=task, output_dimensionality=EMBED_DIM
        ),
    )
    return [e.values for e in result.embeddings]


def read_chunks(path: Path) -> list[str]:
    """One chunk per paragraph (blank-line separated)."""
    document = path.read_text(encoding="utf-8")
    return [p.strip() for p in document.split("\n\n") if p.strip()]


# --- Indexing -----------------------------------------------------------------
def build_doc(path: Path, session: Session) -> str:
    """(Re)index one file. Returns "unchanged", "updated" or "added"."""
    new_hash = file_hash(path)
    doc = session.exec(select(Document).where(Document.path == path.name)).first()
    if doc and doc.file_hash == new_hash and doc.embed_model == EMBED_MODEL:
        return "unchanged"

    chunks = read_chunks(path)
    vectors = embed(chunks) if chunks else []

    if doc:
        print(f"{path.name} has changed, re-embedding")
        status = "updated"
        doc.file_hash = new_hash
        doc.embed_model = EMBED_MODEL
        delete_chunks(doc.id, session)
    else:
        print(f"{path.name} is new, creating document")
        status = "added"
        doc = Document(path=path.name, file_hash=new_hash, embed_model=EMBED_MODEL)
        session.add(doc)
        session.flush()  # get doc.id

    for chunk_text, vec in zip(chunks, vectors):
        session.add(Chunks(document_id=doc.id, text=chunk_text, vector=vec))
    session.commit()
    return status


def sync_session(session: Session, docs_dir: Path = DOCS_DIR) -> dict:
    """Drop documents no longer on disk, then add/update the .txt files that are."""
    docs_on_disk = {p.name: p for p in docs_dir.glob("*.txt")}
    counts = {"added": 0, "updated": 0, "unchanged": 0, "removed": 0}

    for doc in session.exec(select(Document)).all():
        # Older rows stored a full path (Windows or /app/...). PureWindowsPath
        # understands both separators, so this gets the file name either way.
        name = PureWindowsPath(doc.path).name
        if name not in docs_on_disk:
            delete_chunks(doc.id, session)
            session.delete(doc)
            counts["removed"] += 1
        elif doc.path != name:
            doc.path = name  # keep its chunks; the hash check below decides
    session.commit()

    for path in docs_on_disk.values():
        counts[build_doc(path, session)] += 1
    return counts


# --- Ask (now with sources) ---------------------------------------------------
def ask(question: str, session: Session, k: int = TOP_K) -> dict:
    """Returns {"answer": str, "sources": [file names of the top chunks]}."""
    q_vec = embed([question], task="RETRIEVAL_QUERY")[0]

    # Join Chunks -> Document on document_id to get each chunk's file name.
    stmt = (
        select(Chunks.text, Document.path)
        .join(Document, Chunks.document_id == Document.id)
        .order_by(Chunks.vector.cosine_distance(q_vec))
        .limit(k)
    )
    hits = session.exec(stmt).all()
    if not hits:
        return {
            "answer": "I don't know - there are no indexed documents.",
            "sources": [],
        }

    context = "\n\n".join(f"[{name}]\n{chunk}" for chunk, name in hits)
    prompt = f"""Answer using only the context below.
If the answer isn't in the context, say "I don't know".

Context:
{context}

Question: {question}"""
    response = client.interactions.create(model=MODEL, input=prompt, store=False)

    sources = list(dict.fromkeys(name for _, name in hits))  # unique, rank order
    return {"answer": response.output_text.strip(), "sources": sources}
