"""QuickNotes deterministic demo fixture. No platform credentials or LLM calls."""
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.schemas import NoteInput, NoteView

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./quicknotes.db")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


class Note(Base):
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    content: Mapped[str] = mapped_column(Text, default="")


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="QuickNotes · Demo fixture", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"])


def get_db():
    with SessionLocal() as session:
        yield session


@app.get("/health")
def health():
    return {"status": "ok", "mode": "deterministic-demo"}


@app.get("/api/v1/notes", response_model=list[NoteView])
def list_notes(db: Session = Depends(get_db)):
    return list(db.scalars(select(Note).order_by(Note.id.desc())))


@app.post("/api/v1/notes", response_model=NoteView, status_code=201)
def create_note(body: NoteInput, db: Session = Depends(get_db)):
    note = Note(**body.model_dump())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@app.put("/api/v1/notes/{note_id}", response_model=NoteView)
def update_note(note_id: int, body: NoteInput, db: Session = Depends(get_db)):
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(404, "Note not found")
    note.title, note.content = body.title, body.content
    db.commit()
    db.refresh(note)
    return note


@app.delete("/api/v1/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db)):
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(404, "Note not found")
    db.delete(note)
    db.commit()
    return {"deleted": True}
