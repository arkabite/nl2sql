"""What the assistant can answer from: shop tables and indexed documents.

Used by GET /overview (the Streamlit sidebar) and the "help" route of /ask,
so a question like "what data do you have?" gets a real rundown instead of
NL2SQL's cannot-answer reply.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from config import MODEL, client
from nl2sql import engine as shop_engine
from rag import Chunks, Document

SNIPPETS_PER_DOC = 12  # paragraph openings shown to the LLM per document
SNIPPET_CHARS = 90


class TableInfo(BaseModel):
    name: str
    rows: int
    columns: list[str]
    links: list[str]  # foreign keys, e.g. "customer_id -> customers.id"


class DocInfo(BaseModel):
    name: str
    chunks: int
    snippets: list[str]  # opening words of each paragraph


class Overview(BaseModel):
    tables: list[TableInfo]
    documents: list[DocInfo]
    examples: list[str]


class _Examples(BaseModel):
    questions: list[str]


# --- Collect facts (no LLM) ---------------------------------------------------
def describe_tables() -> list[TableInfo]:
    insp = inspect(shop_engine)
    tables = []
    with shop_engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        for name in sorted(insp.get_table_names()):
            links = [
                f"{', '.join(fk['constrained_columns'])} -> "
                f"{fk['referred_table']}.{', '.join(fk['referred_columns'])}"
                for fk in insp.get_foreign_keys(name)
            ]
            # Table names come from the database itself, not from the user.
            rows = conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar_one()
            tables.append(
                TableInfo(
                    name=name,
                    rows=rows,
                    columns=[c["name"] for c in insp.get_columns(name)],
                    links=links,
                )
            )
        conn.rollback()
    return tables


def describe_documents(session: Session) -> list[DocInfo]:
    docs = []
    for doc in session.exec(select(Document).order_by(Document.path)).all():
        texts = session.exec(
            select(Chunks.text).where(Chunks.document_id == doc.id).order_by(Chunks.id)
        ).all()
        docs.append(
            DocInfo(
                name=Path(doc.path).name,
                chunks=len(texts),
                snippets=[t[:SNIPPET_CHARS] for t in texts[:SNIPPETS_PER_DOC]],
            )
        )
    return docs


def to_context(tables: list[TableInfo], docs: list[DocInfo]) -> str:
    """Plain-text summary handed to the LLM."""
    lines = ["Shop database tables:"]
    for t in tables:
        lines.append(f"- {t.name} ({t.rows} rows): {', '.join(t.columns)}")
        lines.extend(f"    link: {t.name}.{link}" for link in t.links)
    lines.append("\nCompany documents (opening words of each paragraph):")
    for d in docs:
        lines.append(f"- {d.name}:")
        lines.extend(f"    {s}..." for s in d.snippets)
    return "\n".join(lines)


# --- LLM parts ------------------------------------------------------------------
@lru_cache(maxsize=8)
def example_questions(context: str) -> tuple[str, ...]:
    """Cached per context, so it only re-runs when tables or documents change."""
    prompt = f"""{context}

Write 6 short example questions a user could ask this assistant:
3 that can be answered with SQL over the shop tables above, and
3 that are answered by the company documents above.
Only use tables, columns and topics shown above."""
    response = client.interactions.create(
        model=MODEL,
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": _Examples.model_json_schema(),
        },
        store=False,
    )
    return tuple(_Examples.model_validate_json(response.output_text).questions)


def get_overview(session: Session) -> Overview:
    tables, docs = describe_tables(), describe_documents(session)
    return Overview(
        tables=tables,
        documents=docs,
        examples=list(example_questions(to_context(tables, docs))),
    )


def answer_help(question: str, session: Session) -> dict:
    """Answer "what can you do / what data is there" questions from the overview."""
    tables, docs = describe_tables(), describe_documents(session)
    prompt = f"""You are a company assistant. You answer questions from two sources:
a shop database (via SQL) and a set of company documents.
The user is asking what you can help with or what data is available.

{to_context(tables, docs)}

Using only the overview above, reply briefly in markdown:
1. What the shop database holds: each table in plain words and how they link.
2. What topics the documents cover.
3. 3-5 example questions they could ask.

User question: {question}"""
    response = client.interactions.create(model=MODEL, input=prompt, store=False)
    return {"answer": response.output_text.strip()}
