# QuickNotes — explicit Demo Mode

This application is a deterministic, versioned fixture supplied by WebX Studio.
No agent response or inference result is claimed. Architecture and candidate approval
remain explicit user actions; Build and Daytona results come from actual execution.

Vue 3 frontend, FastAPI API and SQLAlchemy PostgreSQL support. Set DATABASE_URL to
your own PostgreSQL URL (postgresql+psycopg://...) to deploy with PostgreSQL.
Never supply the platform database or service credentials to generated applications.
The existing Daytona preview runner uses isolated SQLite; preview persistence proves
only that sandbox's SQLite persistence. No PostgreSQL live acceptance is claimed.

Run backend: install backend/requirements.txt and run uvicorn app.main:app in backend.
Run frontend: npm install and npm exec vite in frontend. Vite proxies /api to FastAPI.
Create, edit and delete notes through the API. Backend tests cover CRUD and validation.
frontend/preview.html is a standalone browser-memory illustration, clearly labelled.
The actual Daytona preview serves the Vue app and FastAPI API.
