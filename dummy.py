import os
import numpy as np
from google import genai
from google.genai import types
import json
import hashlib
from sqlmodel import SQLModel,select,create_engine,Field,Session
from typing import Optional,List
from sqlalchemy import Column,JSON,Index
from fastapi import FastAPI,Depends,HTTPException,UploadFile,File
from pathlib import Path
from contextlib import asynccontextmanager
import shutil
from pgvector.sqlalchemy import Vector
from dotenv import load_dotenv


load_dotenv(Path(__file__).with_name(".env"))
client=genai.Client()
MODEL="gemini-3.5-flash-lite"
EMBED_MODEL="gemini-embedding-001"
STORE_PATH="vectors.json"
DATABASE_URL=os.environ["DATABASE_URL"]
UPLOAD_DIR=Path(__file__).parent/"Knowledge"

class Document(SQLModel,table=True):
    id: Optional[int]=Field(default=None,primary_key=True,description="Document id")
    path: str=Field(...,unique=True,description="File path")
    file_hash: str=Field(...,description="The hash value of the file")
    embed_model: str=Field(...,description="The embedding model used for this file")

class Chunks(SQLModel,table=True):
    __table_args__ = (
        Index(
            "chunks_vector_hnsw",
            "vector",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"vector": "vector_cosine_ops"},
        ),
    )
    id: Optional[int]=Field(default=None,primary_key=True,description="Chunk id")
    document_id: int=Field(foreign_key="document.id",index=True,description="Chunk foreign key")
    text: str=Field(...,description="Chunk text")
    vector: list[float]=Field(sa_column=Column(Vector(768)))

class Query(SQLModel):
    prompt: str=Field(...,description="User query")

engine=create_engine(DATABASE_URL)

def get_session():
    with Session(engine) as session:
        yield session

def file_hash(path):
    with open(path,"rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def cosine(a,b):
    a,b=np.array(a),np.array(b)
    return np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b))

def delete_chunks(id:int,session:Session):
    statement=select(Chunks).where(Chunks.document_id==id)
    chunks=session.exec(statement).all()
    for c in chunks:
        session.delete(c)

def embed_chunks(chunks):

    embed_doc=client.models.embed_content(
        model=EMBED_MODEL,
        contents=chunks,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT",output_dimensionality=768),
    )

    vectors=[e.values for e in embed_doc.embeddings]
    return vectors

def load_chunks(session:Session):
    statement=select(Chunks)
    chunks=session.exec(statement).all()
    return chunks

def read_chunks(path:Path):
    document=path.read_text(encoding="utf-8")
    chunks=[i.strip() for i in document.split("\n\n") if i.strip()]
    return chunks

def build_doc(path:Path,session:Session):
    new_hash=file_hash(path)
    statement=select(Document).where(Document.path==str(path))
    doc=session.exec(statement).first()
    if doc and (doc.file_hash==new_hash) and (doc.embed_model==EMBED_MODEL):
        return 
    
    chunks=read_chunks(path)
    vectors=embed_chunks(chunks) if chunks else []

    if doc:
        print("document has changed, re-embedding")
        doc.file_hash=new_hash
        doc.embed_model=EMBED_MODEL
        delete_chunks(doc.id,session)

    else:
        print("Document does not exist in db, creating document...")
        doc=Document(path=str(path),file_hash=file_hash(path),embed_model=EMBED_MODEL)
        session.add(doc)
        session.flush()

    for text,vec in zip(chunks,vectors):
        session.add(Chunks(document_id=doc.id,text=text,vector=vec))
    session.commit()

def sync_session(session:Session):
    docs_on_disk={str(p):p for p in UPLOAD_DIR.glob("*.txt")}

    #Deleting docs which no longer exist on disk
    docs=session.exec(select(Document)).all()
    for doc in docs:
        if doc.path not in docs_on_disk:
            delete_chunks(doc.id,session)
            session.delete(doc)
    session.commit()

    #Adding new docs
    for i in docs_on_disk.values():
        build_doc(i,session)


def ask(question,session:Session):
    quest=[question]
    chunks=load_chunks(session)

    embedQuest=client.models.embed_content(
    model=EMBED_MODEL,
    contents=quest,
    config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY",output_dimensionality=768)
    )

    q_vec=embedQuest.embeddings[0].values

    statement=(
        select(Chunks)
        .order_by(Chunks.vector.cosine_distance(q_vec))
        .limit(3)
        )

    topFew=session.exec(statement).all()
    finalContext=("\n\n").join(c.text for c in topFew)
    prompt = f"""Answer using only the context below.
    If the answer isn't in the context, say "I don't know".

    Context:
    {finalContext}

    Question: {quest[0]}"""

    res=client.interactions.create(
        model=MODEL,
        input=prompt,
        store=False
    )

    return res.output_text

@asynccontextmanager
async def lifespan(app:FastAPI):
    UPLOAD_DIR.mkdir(parents=True,exist_ok=True)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        sync_session(session)
    yield
    
app=FastAPI(lifespan=lifespan)

@app.get("/Documents")
def get_tables(session:Session=Depends(get_session)):
    statement1=select(Document)
    table=session.exec(statement1).all()
    return table

@app.get("/Chunks")
def get_tables(session:Session=Depends(get_session)):
    statement1=select(Chunks)
    table=session.exec(statement1).all()
    return table

@app.post("/knowledge",response_model=List[Document])
def upload(file:UploadFile=File(...),session:Session=Depends(get_session)):
    filename=Path(file.filename).name
    if not filename.endswith(".txt"):
        raise HTTPException(status_code=400,detail="we only accept txt files")
    
    file_path=UPLOAD_DIR/filename
    if file_path.exists():
        raise HTTPException(status_code=400,detail=f"file with {filename} already exists")

    with file_path.open("wb") as out:
        shutil.copyfileobj(file.file,out)

    try:
        build_doc(file_path,session)
    except Exception:
        file_path.unlink()
        raise HTTPException(status_code=502,detail="Embedding failed, please try again")

    return session.exec(select(Document)).all()

@app.delete("/knowledge/{name}")
def remove(name:str,session:Session=Depends(get_session)):
    path=UPLOAD_DIR/Path(name).name

    if not path.exists():
        raise HTTPException(status_code=404,detail=f"file {name} could not be found")
    path.unlink()
    sync_session(session)
    return {"deleted":name}

@app.post("/ask")
def chat(query:Query,session:Session=Depends(get_session)):
    answer=ask(query.prompt,session)
    return answer