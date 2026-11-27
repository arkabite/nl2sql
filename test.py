from fastapi import FastAPI,Depends
from dotenv import load_dotenv
from pathlib import Path
from google import genai
from google.genai import types
from sqlmodel import SQLModel,Field,Session,create_engine,select
from contextlib import asynccontextmanager
from typing import List,Optional
import numpy as np


MODEL="gemini-3.5-flash-lite"
DATABASE_URL="sqlite:///rag.db"
EMBED_MODEL="gemini-embedding-001"

class Chat(SQLModel,table=True):
    id:int=Field(default=None,primary_key=True,description="Chat id")
    user:str=Field(...,description="User input")
    model:str=Field(...,description="model response")

class Query(SQLModel):
    prompt:str=Field(...,description="User prompt")

engine=create_engine(DATABASE_URL)

def get_session():
    with Session(engine) as session:
        yield session

@asynccontextmanager
async def lifespan(lifespan:FastAPI):
    SQLModel.metadata.create_all(engine)
    yield

load_dotenv(Path(__file__).with_name(".env"))
client=genai.Client()
app=FastAPI(lifespan=lifespan)

def cosine(a, b):
    a, b = np.array(a), np.array(b)
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

def chunkNotes():
    with open("notes.txt","r",encoding="utf-8") as f:
        document=f.read()

    chunks=[i.strip() for i in document.split("\n\n") if i.strip()]
    return chunks

def embed(chunks):

    embededDocument=client.models.embed_content(
        model=EMBED_MODEL,
        contents=chunks,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT",output_dimensionality=768)
    )

    vectors=[(e.values) for e in embededDocument.embeddings]
    return vectors

def add_chat(prompt,response,session:Session):
    newChat=Chat(user=prompt,model=response)
    session.add(newChat)
    session.commit()
    session.refresh(newChat)

chunks=chunkNotes()
chunk_vecs=embed(chunks)

final_chunk=list(zip(chunks,chunk_vecs))

@app.get("/")
def root():
    return {"message":"Hello This is the first api"}

@app.get("/chat",response_model=List[Chat])
def get_chat_hitsory(session:Session=Depends(get_session)):
    statement=select(Chat)
    chats=session.exec(statement)

    return chats

@app.post("/chat")
def chat(query:Query,session:Session=Depends(get_session)):

    embed_quest=client.models.embed_content(
        model=EMBED_MODEL,
        contents=[query.prompt],
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY",output_dimensionality=768)
    )

    q_vec=embed_quest.embeddings[0].values
    scores=[(cosine(q_vec,v),c) for c,v in final_chunk]
    top=[chunk for score,chunk in sorted(scores,key=lambda item:item[0],reverse=True)[:3]]
    finalContext=("\n\n").join(top)
    
    prompt=f"""If the question has a relevant answer w.r.t the material use it

    Question:
    {query.prompt}

    Context:
    {finalContext}
    """

    response=client.interactions.create(
        model=MODEL,
        input=prompt,
        store=False
    )

    add_chat(query.prompt,response.output_text,session)
    return {"response":response.output_text}