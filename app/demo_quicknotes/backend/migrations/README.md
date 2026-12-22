# QuickNotes demo schema

Set DATABASE_URL to your own PostgreSQL database URL using the psycopg driver.
The application initializes its notes table through SQLAlchemy metadata on startup.
It never uses the platform PostgreSQL database or any platform credentials.
The existing Daytona preview runner overrides DATABASE_URL with isolated SQLite;
preview success does not establish PostgreSQL integration or persistence.
For a deployed PostgreSQL app, start with an empty database and introduce reviewed
Alembic migrations before evolving this demo schema.
