# Company Assistant: RAG + NL2SQL with an LLM router

A learning project: a chat assistant for **Bluefern Ltd**, a fictional online retailer.
It answers questions from two kinds of sources:

- **Company documents** (policies, handbook, product guide): retrieval-augmented
  generation (RAG) over Postgres + pgvector.
- **The shop database** (customers, orders, returns, reviews…): natural language →
  SQL (NL2SQL), run read-only, with the result explained in plain English.

An LLM **router** decides which one a question needs. Everything (Postgres, API and
web UI) starts with one `docker compose up`, and an evaluation script checks
the answers against known values.

> All company documents and shop data are fictional sample data.

## How it works

```mermaid
flowchart LR
    User --> UI["Streamlit UI<br/>:8501"]
    UI -->|POST /ask| API["FastAPI<br/>:8000"]
    API --> Router{"LLM router"}
    Router -->|docs| RAG["RAG<br/>embed question → pgvector search → answer"]
    Router -->|data| NL2SQL["NL2SQL<br/>generate SQL → run read-only → explain"]
    Router -->|help| Help["Overview<br/>tables, documents, example questions"]
    Router -->|other| Other["Polite refusal"]
    RAG --> RagDB[("Postgres: rag<br/>documents + embeddings")]
    NL2SQL --> ShopDB[("Postgres: shop<br/>7 tables, sample data")]
    Help --> RagDB
    Help --> ShopDB
    Docs["Knowledge/*.txt"] -->|synced on startup| RagDB
```

| Route | What happens | Returned with the answer |
|---|---|---|
| `docs` | The question is embedded, the 3 closest paragraphs are found with pgvector, and Gemini answers using only those | `sources`: the document file names |
| `data` | Gemini writes one SELECT query from the live schema, Postgres runs it read-only (retrying up to 3 times on errors), and Gemini explains the rows | `sql`, `columns`, `rows`, `attempts` |
| `help` | Describes the tables, how they link, the documents, and example questions | – |
| `other` | Off-topic: says what the assistant can help with | – |

**Safety of generated SQL:** queries run as a `reader` role that only has `SELECT`,
inside a `READ ONLY` transaction, with a 5-second statement timeout and a 500-row cap.

## Quickstart (Docker)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or
Docker Engine with the compose plugin) and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/arkabite/nl2sql.git
cd nl2sql
cp .env.example .env        # Windows PowerShell: copy .env.example .env
```

Edit `.env` and set at least `GEMINI_API_KEY` and `POSTGRES_PASSWORD`. Then:

```bash
docker compose up --build
```

On the first start:

1. **db**: Postgres (with pgvector) creates the `rag` database, then runs
   `db-init/01_shop.sql`, which creates the `shop` database and loads `seed/shop_seed.sql`.
2. **api**: creates the RAG tables, embeds the documents in `Knowledge/` (the log
   shows `Docs sync: {'added': 4, ...}`), then serves on port 8000.
3. **ui**: Streamlit serves on port 8501.

Open **http://localhost:8501** and ask away. The sidebar lists the tables, the
documents and clickable example questions. Interactive API docs are at
http://localhost:8000/docs.

| Command | What it does |
|---|---|
| `docker compose up -d --build` | start everything in the background |
| `docker compose logs -f api` | follow the API logs |
| `docker compose down` | stop; data is kept in the `pgdata` volume |
| `docker compose down -v` | stop **and delete the data**; the next `up` re-seeds and re-embeds from scratch |

## Example questions

| Route | Question |
|---|---|
| docs | How long do customers have to return an item? |
| docs | How much is mileage reimbursed per mile? |
| data | Which customer spent the most money in March 2025? |
| data | What is the most common reason for returns? |
| data | What is the total revenue from UK customers and from US customers? |
| help | What data do you have and how are the tables related? |

## Evaluation

`eval/questions.yaml` has 22 questions with expected answers: 6 docs, 11 data,
2 help and 3 off-topic. `eval/run_eval.py` sends each one to `POST /ask` and scores:

- **Route accuracy**: did the router pick the expected route?
- **Data correctness**: do the returned SQL **rows** contain the expected values?
  (The rows are checked, not the LLM's sentence. Numbers must be within 0.01.)
- **Source hit rate**: is the expected document among the returned sources?

With the stack running:

```bash
pip install requests pyyaml            # or: pip install -r requirements.txt
python eval/run_eval.py                # --api-url http://host:port to target another API
```

Last run: **route accuracy 22/22, data correctness 11/11, source hit rate 6/6.**
LLM output isn't fully deterministic, so an occasional miss is possible.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/ask` | Routed question. Body `{"question": "..."}`. Always returns the same keys: `route, answer, sources, sql, columns, rows, attempts, cannot_answer, error` |
| POST | `/rag/ask` | Documents only |
| POST | `/nl2sql` | Shop database only |
| POST | `/sync` | Re-index `Knowledge/` (only new or changed files are embedded) |
| GET | `/overview` | Tables, documents and example questions (used by the UI sidebar) |
| GET | `/health` | Liveness check |

## Project layout

```
app.py              FastAPI app: the only place FastAPI() is created
config.py           settings from environment / .env, shared Gemini client
router.py           LLM router (docs | data | help | other); `python router.py` runs a small test
rag.py              document models, chunking, embedding, sync, ask() with sources
nl2sql.py           question → SQL → read-only run → explanation; `python nl2sql.py` runs a benchmark
overview.py         description of tables and documents for the help route and sidebar
streamlit_app.py    chat UI (calls POST /ask)
Knowledge/          company documents (.txt, one chunk per paragraph)
seed/
  generate_seed.py  generates shop_seed.sql (fixed random seed → same data every time)
  shop_seed.sql     schema + sample data + read-only `reader` role
db-init/
  01_shop.sql       first-start Postgres script: create `shop`, load the seed
eval/
  questions.yaml    evaluation questions with expected answers
  run_eval.py       evaluation runner
compose.yaml        db + api + ui
Dockerfile          image for api and ui
.env.example        every setting, with placeholders
```

## Changing the data

**Documents.** Add, edit or delete `.txt` files in `Knowledge/`. Separate paragraphs
with a blank line; each paragraph becomes one chunk. Then run
`curl -X POST http://localhost:8000/sync` or restart the api. Only new or changed
files are re-embedded. `Knowledge/` is mounted into the container, so no rebuild is needed.

**Shop data.** Edit `seed/generate_seed.py`, then:

```bash
python seed/generate_seed.py     # rewrites seed/shop_seed.sql
docker compose down -v           # the seed only runs on an empty volume
docker compose up --build
```

Changing the data changes the correct answers, so update the expected values in
`eval/questions.yaml` too.

## Running without Docker (development)

Requires Python 3.12.

```bash
python -m venv venv
venv/bin/pip install -r requirements.txt            # Windows: venv\Scripts\pip ...
docker compose up -d db                             # just Postgres, on localhost:5434
uvicorn app:app --reload --port 8000                # uses DATABASE_URL / SHOP_URL from .env
streamlit run streamlit_app.py
```

The URLs in `.env.example` already point at the compose database on port 5434.
Their password must match `POSTGRES_PASSWORD`.

## Configuration

| Variable | Default | Used for |
|---|---|---|
| `GEMINI_API_KEY` | – (required) | Gemini LLM and embeddings |
| `POSTGRES_PASSWORD` | – (required for compose) | Postgres superuser password |
| `DATABASE_URL` | – (required; set by compose) | docs database (`rag`) |
| `SHOP_URL` | `…reader:reader@localhost:5433/shop` | shop database, read-only role |
| `MODEL` / `ROUTER_MODEL` | `gemini-3.5-flash-lite` | answers + SQL / routing |
| `EMBED_MODEL` / `EMBED_DIM` | `gemini-embedding-001` / `768` | embeddings |
| `DOCS_DIR` | `./Knowledge` | documents folder |
| `TOP_K` | `3` | paragraphs retrieved per question |
| `API_URL` | `http://localhost:8000` | where the UI and eval find the API |

## Limitations

- **No authentication.** Don't expose it publicly as-is: every question costs Gemini API calls.
- The `reader` password (`reader`) is a demo value. Change it for any real deployment.
- Answers come from an LLM and can be wrong. Data answers show their SQL and rows so you can check.
- Small sample data; the documents are short `.txt` files split by paragraph.

## Tech stack

Python 3.12 · FastAPI · Streamlit · SQLModel / SQLAlchemy · PostgreSQL 17 + pgvector ·
Google Gemini (`google-genai`) · Docker Compose
