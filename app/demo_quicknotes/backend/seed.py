"""Optional seed, executed only by the application operator."""
from sqlalchemy import select
from app.main import Base, Note, SessionLocal, engine

if __name__ == "__main__":
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        if session.scalar(select(Note.id).limit(1)) is None:
            session.add(Note(title="Welcome to QuickNotes", content="Deterministic fixture demonstration."))
            session.commit()
