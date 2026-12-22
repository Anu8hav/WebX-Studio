"""Explicit deterministic demonstration; never called as an inference fallback."""
import json
from pathlib import Path

from app.schemas import ArchitectureContract, BatchFileBundle, QualityReview, SupervisorOutput, TestAgentOutput

DEMO_PREFIX = "[WEBX_DEMO_QUICKNOTES_V1] "


def is_demo(prompt):
    return prompt.startswith(DEMO_PREFIX)


def fixture_files():
    root = Path(__file__).with_name("demo_quicknotes")
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


class DemoFixtureModel:
    mode = "deterministic_fixture"
    model_name = "quicknotes-fixture-v1 (no inference)"

    async def generate(self, role, instructions, context, schema):
        files = fixture_files()
        if schema is SupervisorOutput:
            data = dict(summary="DEMO MODE: deterministic QuickNotes fixture, no AI inference or agent evaluation.", clarifying_questions=[])
        elif schema is ArchitectureContract:
            paths = list(files)
            data = dict(title="QuickNotes — Demo fixture", summary=(
                "DEMO MODE: fixed Vue/FastAPI/PostgreSQL-ready QuickNotes source. No AI inference. "
                "Actual Build/Daytona checks run after plan approval. Existing preview uses isolated SQLite. "
                "Fixture content is fixed; plan revision feedback does not modify it."), audience="Demo reviewers",
                pages=["Notes"], entities=[dict(name="Note", fields=[dict(name="title", type="string", required=True), dict(name="content", type="string", required=False)])],
                api_operations=[dict(method=m, path=p, purpose=purpose) for m,p,purpose in [
                    ("GET", "/api/v1/notes", "List notes"), ("POST", "/api/v1/notes", "Create a note"),
                    ("PUT", "/api/v1/notes/{note_id}", "Edit a note"), ("DELETE", "/api/v1/notes/{note_id}", "Delete a note")]],
                acceptance_checks=["User explicitly approves architecture and candidate", "Vue build and backend CRUD tests pass in Daytona", "Notes persist through the sandbox API", "Fixture mode remains visibly labelled"],
                assumptions=["No inference occurs", "PostgreSQL source is supported; Daytona preview uses SQLite"],
                clarifying_questions=[], batches=[dict(id="quicknotes_fixture", label="QuickNotes deterministic fixture", paths=paths, notes="Return the versioned fixture files unchanged.")])
        elif schema is BatchFileBundle:
            batch = json.loads(context).get("batch")
            if not batch:
                raise ValueError("Demo fixture revisions require a new explicit demo run")
            data = dict(summary="DEMO fixture source copied; no inference.", files=[dict(path=p, content=files[p]) for p in batch["paths"]])
        elif schema is TestAgentOutput:
            data = dict(manual_checks=[dict(action="In actual Daytona preview add, edit, reload and delete a note", expected_result="API persists note changes; Demo Mode is labelled")])
        elif schema is QualityReview:
            data = dict(summary="DEMO fixture metadata only; no AI quality evaluation. Static policy and actual Build checks remain authoritative.",
                        findings=[dict(severity="info", path="README.md", line=1, finding="Deterministic demo fixture. PostgreSQL live validation is separate from the existing SQLite preview.")])
        else:
            raise ValueError("Unsupported deterministic demo operation")
        return schema.model_validate(data)
