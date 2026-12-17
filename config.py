"""Shared settings: environment, Gemini client, model names, database URLs.

Every other module imports from here, e.g. `from config import client, MODEL`.
Nothing in this file connects to a database, so importing it is always cheap.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# --- Models -------------------------------------------------------------------
MODEL = os.getenv("MODEL", "gemini-3.5-flash-lite")  # answers + SQL generation
ROUTER_MODEL = os.getenv("ROUTER_MODEL", MODEL)  # classification
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))

# --- Databases ----------------------------------------------------------------
# Docs DB: pgvector database used by RAG (same variable name as before).
DATABASE_URL = os.environ["DATABASE_URL"]
# Shop DB: read-only `reader` user, used by NL2SQL.
SHOP_URL = os.getenv(
    "SHOP_URL", "postgresql+psycopg://reader:reader@localhost:5433/shop"
)

# --- RAG ----------------------------------------------------------------------
DOCS_DIR = Path(os.getenv("DOCS_DIR", BASE_DIR / "Knowledge"))
TOP_K = int(os.getenv("TOP_K", "3"))

# --- Shared Gemini client -----------------------------------------------------
client = genai.Client()  # reads GEMINI_API_KEY from the environment / .env
