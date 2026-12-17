"""The only FastAPI app.  Run:  uvicorn app:app --reload

Endpoints
  POST /ask        router -> docs, data or help (the one the Streamlit UI uses)
  POST /rag/ask    RAG only
  POST /nl2sql     NL2SQL only
  POST /sync       re-index the Knowledge folder
  GET  /overview   tables, documents and example questions (Streamlit sidebar)
  GET  /health
"""

from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlmodel import Session

from nl2sql import NL2SQLResult, answer_question
from overview import Overview, answer_help, get_overview
from rag import ask as rag_answer
from rag import engine as docs_engine
from rag import get_session, init_db, sync_session
from router import RouteName, classify


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(docs_engine) as session:
        print("Docs sync:", sync_session(session))
    yield


app = FastAPI(title="Company assistant", lifespan=lifespan)


class QuestionRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    """One shape for every /ask reply, so the UI never has to check for missing keys."""

    route: RouteName
    answer: str
    sources: list[str] = []  # docs
    sql: str | None = None  # data
    columns: list[str] = []  # data
    rows: list[list[Any]] = []  # data
    attempts: int = 0  # data
    cannot_answer: bool = False
    error: str | None = None


@app.post("/ask", response_model=AskResponse)
def ask_anything(req: QuestionRequest, session: Session = Depends(get_session)):
    route: RouteName = "other"
    try:
        route = classify(req.question)
        if route == "docs":
            return AskResponse(route="docs", **rag_answer(req.question, session))
        if route == "data":
            return AskResponse(
                route="data", **answer_question(req.question).model_dump()
            )
        if route == "help":
            return AskResponse(route="help", **answer_help(req.question, session))
        return AskResponse(
            route="other",
            answer=(
                "I can answer questions about company documents or shop data. "
                'Ask "what data do you have?" for an overview.'
            ),
            cannot_answer=True,
        )
    except Exception as e:  # LLM or DB down: still reply with the same keys
        return AskResponse(
            route=route,
            answer="Sorry, something went wrong while answering.",
            error=f"{type(e).__name__}: {e}",
        )


@app.post("/rag/ask")
def rag_endpoint(req: QuestionRequest, session: Session = Depends(get_session)):
    return rag_answer(req.question, session)


@app.post("/nl2sql", response_model=NL2SQLResult)
def nl2sql_endpoint(req: QuestionRequest):
    return answer_question(req.question)


@app.post("/sync")
def sync_endpoint(session: Session = Depends(get_session)):
    return sync_session(session)


@app.get("/overview", response_model=Overview)
def overview_endpoint(session: Session = Depends(get_session)):
    return get_overview(session)


@app.get("/health")
def health():
    return {"status": "ok"}
