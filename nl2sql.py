"""Natural language -> SQL over the shop database.

Run on its own for the benchmark:  python nl2sql.py

Changes compared with the single-file version:
  1. answer_question() returns a pydantic NL2SQLResult (no tuples, no
     string-matching on "Failed after" to tell failures from cannot-answer).
  2. Read-only is enforced by Postgres (SET TRANSACTION READ ONLY), not only by a
     "starts with SELECT" check, which `WITH x AS (DELETE ...) SELECT ...` passes.
  3. The schema is read once and cached (lazily, so importing this module does
     not touch the database); composite foreign keys are printed in full.
  4. Results are capped at MAX_ROWS and converted to JSON-safe values.
"""

from datetime import date, datetime, time
from decimal import Decimal
from functools import lru_cache
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from config import MODEL, SHOP_URL, client

MAX_ROWS = 500  # rows returned to the caller
EXPLAIN_ROWS = 50  # rows shown to the model when writing the answer

QUESTIONS = [
    "How many customers are based in New York?",
    "What is the total quantity of items sold for each product category?",
    "Which customer spent the most money in March 2025?",
    "Which products have never been ordered by any customer?",
    (
        "For each month, what is the running total of revenue, and how much did"
        " revenue grow or drop compared to the previous month?"
    ),
]

engine = create_engine(
    SHOP_URL,
    connect_args={"options": "-c statement_timeout=5000"},
    pool_pre_ping=True,
)


# --- Models -------------------------------------------------------------------
class SqlDraft(BaseModel):
    cannot_answer: bool
    reason: str | None = None
    sql: str | None = None


class NL2SQLResult(BaseModel):
    """Everything the API / UI needs. Same keys on success and on failure."""

    cannot_answer: bool = False
    sql: str | None = None
    attempts: int = 0
    columns: list[str] = []
    rows: list[list[Any]] = []
    answer: str = ""
    error: str | None = None


# --- Schema (cached) ----------------------------------------------------------
@lru_cache(maxsize=1)
def get_schema() -> str:
    """Read tables, columns and foreign keys once; cached for the process."""
    insp = inspect(engine)
    tables = insp.get_table_names()
    lines = []
    for table in tables:
        cols = ", ".join(f"{c['name']} {c['type']}" for c in insp.get_columns(table))
        lines.append(f"{table}({cols})")
    for table in tables:
        for fk in insp.get_foreign_keys(table):
            src = ", ".join(fk["constrained_columns"])
            dst = ", ".join(fk["referred_columns"])
            lines.append(f"  {table}({src}) -> {fk['referred_table']}({dst})")
    return "\n".join(lines)


def refresh_schema() -> None:
    """Call after a migration if the app is already running."""
    get_schema.cache_clear()


# --- Helpers ------------------------------------------------------------------
def clean_sql(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else ""
        cleaned = cleaned.rsplit("```", 1)[0]
    return cleaned.strip().rstrip(";").strip()


def _jsonable(value: Any) -> Any:
    """Make DB values safe for JSON."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (bytes, memoryview)):
        return "<binary>"
    return value


# --- LLM: question -> SQL -----------------------------------------------------
def generate_sql(
    question: str,
    last_sql: str | None = None,
    error: str | None = None,
) -> SqlDraft:
    prompt = f"""You are a PostgreSQL expert. Write ONE read-only SELECT query that answers the question.
Use only these tables and columns:

{get_schema()}

Rules:
- PostgreSQL syntax only.
- Set cannot_answer=true ONLY if the needed data genuinely does not exist in these tables and cannot be derived via joins/aggregations.
- Otherwise set cannot_answer=false and provide a single read-only SELECT or WITH query in sql.

Question: {question}"""

    if error:
        prompt += f"""

Your previous query failed.
Previous SQL:
{last_sql}

Database error (including any HINT):
{error}

Do not repeat the exact same failing SQL. Check any HINT in the error and table foreign keys/columns above, and write a corrected query."""

    response = client.interactions.create(
        model=MODEL,
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": SqlDraft.model_json_schema(),
        },
        store=False,
    )
    return SqlDraft.model_validate_json(response.output_text)


# --- Execute (read-only) ------------------------------------------------------
def run_sql(sql: str) -> tuple[list[str], list[list[Any]]]:
    normalized = sql.strip().lower()
    if not normalized.startswith(("select", "with")):
        raise ValueError(f"Blocked non-read-only query: {sql}")

    with engine.connect() as conn:
        # First statement of the transaction: Postgres itself now rejects any
        # INSERT/UPDATE/DELETE/DDL, including ones hidden inside a CTE.
        conn.execute(text("SET TRANSACTION READ ONLY"))
        result = conn.execute(text(sql))
        columns = list(result.keys())
        rows = [[_jsonable(v) for v in r] for r in result.fetchmany(MAX_ROWS)]
        conn.rollback()
    return columns, rows


# --- LLM: rows -> sentence ----------------------------------------------------
def explain(question: str, columns: list[str], rows: list[list[Any]]) -> str:
    preview = [dict(zip(columns, r)) for r in rows[:EXPLAIN_ROWS]]
    prompt = f"""Question: {question}
SQL result (columns: {columns}, {len(rows)} rows, first {len(preview)} shown):
{preview}
Answer the question in one or two plain-English sentences using only this result.
If the result is empty, say no matching data was found."""

    response = client.interactions.create(model=MODEL, input=prompt, store=False)
    return response.output_text.strip()


# --- Pipeline -----------------------------------------------------------------
def answer_question(question: str, max_tries: int = 3) -> NL2SQLResult:
    last_sql, error = None, None
    for attempt in range(1, max_tries + 1):
        draft = generate_sql(question, last_sql, error)
        if draft.cannot_answer:
            reason = draft.reason or "the data is not in the shop database"
            return NL2SQLResult(
                cannot_answer=True,
                attempts=attempt,
                answer=f"I can't answer that from the shop database ({reason}).",
            )

        sql = clean_sql(draft.sql or "")
        if not sql:
            last_sql, error = None, "Model returned empty SQL with cannot_answer=false."
            print(f"  [Attempt {attempt} failed] {error}")
            continue

        try:
            columns, rows = run_sql(sql)
        except (DBAPIError, ValueError) as e:
            err_msg = str(getattr(e, "orig", e))
            print(f"  [Attempt {attempt} failed] {err_msg}")
            last_sql, error = sql, err_msg
            continue

        return NL2SQLResult(
            sql=sql,
            attempts=attempt,
            columns=columns,
            rows=rows,
            answer=explain(question, columns, rows),
        )

    return NL2SQLResult(
        sql=last_sql,
        attempts=max_tries,
        answer="Sorry, I couldn't build a working query for that question.",
        error=f"Failed after {max_tries} attempts: {error}",
    )


# --- Benchmark ----------------------------------------------------------------
def run_benchmark(questions: list[str] = QUESTIONS) -> None:
    for idx, q in enumerate(questions, start=1):
        print(f"\n=== Question {idx}: {q} ===")
        res = answer_question(q)
        print(f"Attempts: {res.attempts}")
        print(f"Final SQL:\n{res.sql}")
        print(f"Rows: {len(res.rows)}")
        print(f"Answer: {res.answer}")
        if res.error:
            print(f"Error: {res.error}")


if __name__ == "__main__":
    run_benchmark()
