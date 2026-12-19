"""Domain-aware Vue 3 + FastAPI + PostgreSQL + standalone preview.html generator.

Used automatically by LocalPreviewModel when OLLAMA_BASE_URL is blank so the
full six-agent workflow and sandboxed live preview can be tested locally before
pulling qwen2.5-coder:7b.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any


def _to_pascal(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", " ", raw).strip()
    if not cleaned:
        return "Item"
    return "".join(part[:1].upper() + part[1:].lower() for part in cleaned.split())


def _to_snake(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_").lower() or "items"


def _detect_domain(prompt: str) -> str:
    lower = prompt.lower()
    if re.search(r"(product|catalog|store|shop|e-?commerce|inventory|price)", lower):
        return "catalog"
    if re.search(r"(expense|budget|finance|ledger|spending|invoice|transaction)", lower):
        return "expense"
    if re.search(r"(feedback|feature request|roadmap|upvote|suggestion|board)", lower):
        return "feedback"
    if re.search(r"(book|reading|library|author|novel|article)", lower):
        return "reading"
    if re.search(r"(task|todo|to-do|kanban|checklist|project|sprint|habit)", lower):
        return "task"
    return "custom"


def _derive_custom_title(prompt: str) -> str:
    stripped = re.sub(
        r"^(build|create|make|design|develop)\s+(a|an|the|me\s+a|me\s+an)?\s*",
        "",
        prompt.strip(),
        flags=re.IGNORECASE,
    )
    stripped = re.sub(r"\b(with|where|that|using|for)\b.*$", "", stripped, flags=re.IGNORECASE)
    stripped = stripped.rstrip(".,!?;: ").strip()
    if 3 <= len(stripped) <= 42:
        return " ".join(w[:1].upper() + w[1:] for w in stripped.split()[:5])
    return "Workspace Studio"


def _build_spec(prompt: str) -> dict[str, Any]:
    kind = _detect_domain(prompt)
    if kind == "catalog":
        return {
            "kind": kind,
            "title": "Atelier Catalog",
            "subtitle": "Curated goods inventory with live category filtering and pricing controls.",
            "entity_singular": "Product",
            "entity_plural": "Products",
            "resource_path": "/products",
            "accent": "#1e3a34",
            "bg": "#f7f6f2",
            "primary_key": "name",
            "primary_label": "Product name",
            "secondary_key": "price",
            "secondary_label": "Price (USD)",
            "filter_key": "category",
            "filter_label": "Category",
            "filter_options": ["Homeware", "Lighting", "Desk", "Textiles"],
            "note_key": "description",
            "note_label": "Short note",
            "seed": [
                {"id": 1, "name": "Ceramic Pour-Over Carafe", "price": 68, "category": "Homeware", "description": "Wheel-thrown matte stoneware."},
                {"id": 2, "name": "Brushed Brass Desk Lamp", "price": 185, "category": "Lighting", "description": "Adjustable arm with warm 2700K beam."},
                {"id": 3, "name": "Solid Walnut Monitor Stand", "price": 129, "category": "Desk", "description": "Satin oil finish with under-shelf bay."},
                {"id": 4, "name": "Belgian Linen Throw", "price": 96, "category": "Textiles", "description": "Heavyweight stone-washed weave."},
            ],
        }
    if kind == "expense":
        return {
            "kind": kind,
            "title": "ClearLedger",
            "subtitle": "Track daily spending, inspect category totals, and export CSV snapshots.",
            "entity_singular": "Expense",
            "entity_plural": "Expenses",
            "resource_path": "/expenses",
            "accent": "#0f4c81",
            "bg": "#f4f6f8",
            "primary_key": "title",
            "primary_label": "Description",
            "secondary_key": "amount",
            "secondary_label": "Amount (USD)",
            "filter_key": "category",
            "filter_label": "Category",
            "filter_options": ["Software", "Operations", "Travel", "Meals"],
            "note_key": "notes",
            "note_label": "Receipt note",
            "seed": [
                {"id": 1, "title": "Local Server Hosting", "amount": 142.8, "category": "Software", "notes": "Development workstation backup."},
                {"id": 2, "title": "PostgreSQL Storage Volume", "amount": 88.0, "category": "Software", "notes": "Local automated daily backups."},
                {"id": 3, "title": "Client Rail Tickets", "amount": 64.5, "category": "Travel", "notes": "Round-trip regional fare."},
                {"id": 4, "title": "Team Working Lunch", "amount": 93.25, "category": "Meals", "notes": "Sprint review meeting."},
            ],
        }
    if kind == "feedback":
        return {
            "kind": kind,
            "title": "Pulse Board",
            "subtitle": "Collect product feedback, prioritize by votes, and track delivery status.",
            "entity_singular": "Feedback",
            "entity_plural": "Feedback items",
            "resource_path": "/feedback",
            "accent": "#3b3f8c",
            "bg": "#f8f9fb",
            "primary_key": "message",
            "primary_label": "Feedback summary",
            "secondary_key": "votes",
            "secondary_label": "Votes",
            "filter_key": "status",
            "filter_label": "Status",
            "filter_options": ["Open", "Planned", "In Progress", "Shipped"],
            "note_key": "details",
            "note_label": "Context",
            "seed": [
                {"id": 1, "message": "Keyboard shortcuts for fast triage", "votes": 42, "status": "Planned", "details": "Support J/K navigation."},
                {"id": 2, "message": "Dark mode contrast refinement", "votes": 31, "status": "In Progress", "details": "Sharper borders on 1080p screens."},
                {"id": 3, "message": "Webhook retry history view", "votes": 27, "status": "Open", "details": "Inspect failed delivery payloads."},
            ],
        }
    if kind == "reading":
        return {
            "kind": kind,
            "title": "Folio Shelf",
            "subtitle": "Organize books and essays by reading state with personal notes.",
            "entity_singular": "Entry",
            "entity_plural": "Entries",
            "resource_path": "/entries",
            "accent": "#7c3f2c",
            "bg": "#f6f3ee",
            "primary_key": "title",
            "primary_label": "Title",
            "secondary_key": "pages",
            "secondary_label": "Pages",
            "filter_key": "status",
            "filter_label": "Status",
            "filter_options": ["To Read", "Reading", "Finished"],
            "note_key": "author",
            "note_label": "Author",
            "seed": [
                {"id": 1, "title": "Designing Data-Intensive Applications", "pages": 611, "status": "Reading", "author": "Martin Kleppmann"},
                {"id": 2, "title": "The Elements of Typographic Style", "pages": 398, "status": "Finished", "author": "Robert Bringhurst"},
                {"id": 3, "title": "The Design of Everyday Things", "pages": 368, "status": "Finished", "author": "Don Norman"},
            ],
        }
    if kind == "task":
        return {
            "kind": kind,
            "title": "Northstar Tasks",
            "subtitle": "Plan daily execution with status filters and clean completion tracking.",
            "entity_singular": "Task",
            "entity_plural": "Tasks",
            "resource_path": "/tasks",
            "accent": "#1f2937",
            "bg": "#f5f6f8",
            "primary_key": "title",
            "primary_label": "Task title",
            "secondary_key": "estimate",
            "secondary_label": "Estimate (hrs)",
            "filter_key": "status",
            "filter_label": "State",
            "filter_options": ["Open", "In Progress", "Completed"],
            "note_key": "notes",
            "note_label": "Details",
            "seed": [
                {"id": 1, "title": "Finalize Vue 3 CRUD validation", "estimate": 3, "status": "Completed", "notes": "Show inline errors."},
                {"id": 2, "title": "Connect FastAPI to PostgreSQL pool", "estimate": 4, "status": "In Progress", "notes": "Use SQLAlchemy sessions."},
                {"id": 3, "title": "Write pytest cases for invalid payloads", "estimate": 2, "status": "Open", "notes": "Verify 422 responses."},
            ],
        }
    custom_title = _derive_custom_title(prompt)
    return {
        "kind": "custom",
        "title": custom_title,
        "subtitle": f"Interactive workspace for: {prompt[:110]}",
        "entity_singular": "Record",
        "entity_plural": "Records",
        "resource_path": "/records",
        "accent": "#165c4b",
        "bg": "#f5f7f6",
        "primary_key": "title",
        "primary_label": "Title",
        "secondary_key": "score",
        "secondary_label": "Priority (1-5)",
        "filter_key": "status",
        "filter_label": "Status",
        "filter_options": ["Active", "Planned", "Archived"],
        "note_key": "notes",
        "note_label": "Notes",
        "seed": [
            {"id": 1, "title": f"{custom_title} — Core Launch Plan", "score": 5, "status": "Active", "notes": "Primary workflow ready."},
            {"id": 2, "title": "API Schema & Validation Contract", "score": 4, "status": "Planned", "notes": "Pydantic v2 + PostgreSQL."},
        ],
    }


def build_architecture_contract(prompt: str) -> dict[str, Any]:
    spec = _build_spec(prompt)
    entity_name = _to_pascal(spec["entity_singular"])
    return {
        "title": spec["title"],
        "summary": spec["subtitle"],
        "audience": "End users managing records through a responsive browser dashboard backed by FastAPI and PostgreSQL.",
        "pages": [
            f"{spec['entity_plural']} Workspace",
            f"Create / Edit {spec['entity_singular']} Modal",
            "Summary & Filter Bar",
        ],
        "entities": [
            {
                "name": entity_name,
                "fields": [
                    {"name": _to_snake(spec["primary_key"]), "type": "string", "required": True, "validation": "2-140 chars"},
                    {"name": _to_snake(spec["secondary_key"]), "type": "number", "required": True, "validation": ">= 0"},
                    {"name": _to_snake(spec["filter_key"]), "type": "string", "required": True, "validation": ", ".join(spec["filter_options"])},
                    {"name": _to_snake(spec["note_key"]), "type": "string", "required": False, "validation": "Max 500 chars"},
                ],
            }
        ],
        "api_operations": [
            {"method": "GET", "path": spec["resource_path"], "purpose": f"List {spec['entity_plural'].lower()}"},
            {"method": "POST", "path": spec["resource_path"], "purpose": f"Create a {spec['entity_singular'].lower()}"},
            {"method": "PUT", "path": f"{spec['resource_path']}/{{item_id}}", "purpose": f"Update a {spec['entity_singular'].lower()}"},
            {"method": "DELETE", "path": f"{spec['resource_path']}/{{item_id}}", "purpose": f"Delete a {spec['entity_singular'].lower()}"},
            {"method": "GET", "path": "/healthz", "purpose": "Readiness probe"},
        ],
        "acceptance_checks": [
            f"Create a valid {spec['entity_singular'].lower()} and verify it renders immediately.",
            f"Reload after API restart and confirm PostgreSQL persistence retains the {spec['entity_singular'].lower()}.",
            f"Filter by {spec['filter_label'].lower()} and search by {spec['primary_label'].lower()}.",
            "Reject invalid or empty input with HTTP 422 without inserting a row.",
        ],
        "assumptions": [
            "Target stack is fixed to Vue.js 3 (Vite), FastAPI, and PostgreSQL.",
            "Self-contained frontend/preview.html mirrors the UI for zero-build sandboxed preview.",
        ],
        "clarifying_questions": [
            f"Would you like extra fields on each {spec['entity_singular'].lower()} (such as priority badge, tags, or due date)?",
            "Which visual direction should we use: Clean Light SaaS, Warm Editorial, Deep Slate Dark, or Emerald Studio?",
            f"Would you like sorting controls or quick status toggle actions on {spec['entity_plural'].lower()}?",
        ],
    }


def _generate_preview_html(spec: dict[str, Any]) -> str:
    safe_title = html.escape(spec["title"])
    safe_subtitle = html.escape(spec["subtitle"])
    safe_entity = html.escape(spec["entity_singular"])
    spec_json = (
        json.dumps(spec)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <style>
    :root {{ --bg:{spec['bg']}; --surface:#fff; --border:#d9dee7; --text:#141821; --muted:#5b6472; --accent:{spec['accent']}; font-family:ui-sans-serif,system-ui,sans-serif; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:var(--bg); color:var(--text); line-height:1.5; }}
    header {{ background:var(--surface); border-bottom:1px solid var(--border); padding:0 24px; height:62px; display:flex; align-items:center; justify-content:space-between; }}
    .brand {{ font-weight:700; font-size:18px; }}
    .btn {{ background:var(--accent); color:#fff; border:0; padding:9px 16px; border-radius:8px; font-weight:600; cursor:pointer; }}
    .btn-ghost {{ background:var(--surface); color:var(--text); border:1px solid var(--border); padding:7px 12px; border-radius:7px; cursor:pointer; }}
    .btn-danger {{ background:none; color:#b42318; border:0; font-weight:600; cursor:pointer; }}
    main {{ max-width:1120px; margin:0 auto; padding:32px 24px 60px; }}
    h1 {{ margin:0 0 6px; font-size:32px; letter-spacing:-.025em; }}
    .sub {{ margin:0 0 24px; color:var(--muted); }}
    .toolbar {{ display:flex; gap:12px; justify-content:space-between; flex-wrap:wrap; margin-bottom:20px; }}
    .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:22px; }}
    .kpi {{ background:var(--surface); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }}
    .kpi-label {{ font-size:12px; color:var(--muted); }}
    .kpi-val {{ font-size:24px; font-weight:700; margin-top:4px; }}
    .empty {{ grid-column:1/-1; background:var(--surface); border:1px dashed var(--border); border-radius:10px; padding:32px; text-align:center; color:var(--muted); }}
    .filters {{ display:flex; gap:6px; flex-wrap:wrap; }}
    .filters button.active {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
    input[type=search] {{ padding:8px 12px; border:1px solid var(--border); border-radius:8px; min-width:220px; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:16px; }}
    .card {{ background:var(--surface); border:1px solid var(--border); border-radius:10px; padding:18px; display:flex; flex-direction:column; justify-content:space-between; gap:14px; }}
    .meta {{ font-size:12px; color:var(--muted); }}
    .card h3 {{ margin:4px 0 6px; font-size:17px; }}
    .foot {{ display:flex; justify-content:space-between; align-items:center; padding-top:12px; border-top:1px solid var(--border); }}
    .modal-bg {{ position:fixed; inset:0; background:rgba(15,23,42,.45); display:none; align-items:center; justify-content:center; padding:16px; }}
    .modal-bg.open {{ display:flex; }}
    .modal {{ width:100%; max-width:440px; background:#fff; border-radius:12px; padding:22px; display:grid; gap:12px; }}
    .modal input, .modal select, .modal textarea {{ width:100%; padding:9px 11px; border:1px solid var(--border); border-radius:7px; font:inherit; }}
    .err {{ color:#b42318; font-size:13px; margin:0; }}
  </style>
</head>
<body>
  <header><div class="brand">{safe_title}</div><button class="btn" id="add-btn">Add {safe_entity}</button></header>
  <main>
    <h1>{safe_title}</h1>
    <p class="sub">{safe_subtitle}</p>
    <section class="kpis" id="kpis"></section>
    <div class="toolbar"><div class="filters" id="filters"></div><input type="search" id="search" placeholder="Search..."></div>
    <section class="grid" id="grid"></section>
  </main>
  <div class="modal-bg" id="modal-bg">
    <form class="modal" id="form">
      <h2 id="m-title" style="margin:0">Add {safe_entity}</h2>
      <input id="f1" required placeholder="Name / Title">
      <input id="f2" type="number" step="any" min="0" required placeholder="Value">
      <select id="f3"></select>
      <textarea id="f4" rows="2" placeholder="Notes"></textarea>
      <p class="err" id="err"></p>
      <div style="display:flex;justify-content:flex-end;gap:8px">
        <button type="button" class="btn-ghost" id="cancel">Cancel</button>
        <button type="submit" class="btn">Save</button>
      </div>
    </form>
  </div>
  <script>
    const S = {spec_json};
    let items = S.seed.map(x => ({{...x}})), nextId = items.length + 1, filter = "All", q = "", editId = null;
    const grid = document.getElementById("grid"), filters = document.getElementById("filters"), kpis = document.getElementById("kpis"), bg = document.getElementById("modal-bg");
    function kpi(label, val) {{
      const d = document.createElement("div"); d.className = "kpi";
      const l = document.createElement("div"); l.className = "kpi-label"; l.textContent = label;
      const v = document.createElement("div"); v.className = "kpi-val"; v.textContent = String(val);
      d.append(l, v); return d;
    }}
    function render() {{
      filters.replaceChildren();
      ["All", ...S.filter_options].forEach(opt => {{
        const b = document.createElement("button"); b.className = "btn-ghost" + (filter===opt?" active":""); b.textContent = opt;
        b.onclick = () => {{ filter = opt; render(); }}; filters.appendChild(b);
      }});
      const rows = items.filter(it => (filter==="All" || it[S.filter_key]===filter) && (!q || String(it[S.primary_key]).toLowerCase().includes(q) || String(it[S.note_key]||"").toLowerCase().includes(q)));
      const totalMetric = rows.reduce((sum, it) => sum + (Number(it[S.secondary_key]) || 0), 0);
      const isCurrency = S.kind === "catalog" || S.kind === "expense";
      kpis.replaceChildren(
        kpi("Total " + S.entity_plural.toLowerCase(), items.length),
        kpi("Showing", rows.length),
        kpi(S.secondary_label, (isCurrency ? "$" : "") + totalMetric.toFixed(isCurrency ? 2 : 0))
      );
      grid.replaceChildren();
      if (rows.length === 0) {{
        const e = document.createElement("div"); e.className = "empty";
        e.textContent = items.length === 0 ? "No records yet. Click Add to create one." : "No matching records for the current filter or search.";
        grid.appendChild(e); return;
      }}
      rows.forEach(it => {{
        const c = document.createElement("article"); c.className = "card";
        const top = document.createElement("div");
        const m = document.createElement("div"); m.className="meta"; m.textContent = it[S.filter_key];
        const h = document.createElement("h3"); h.textContent = it[S.primary_key];
        const p = document.createElement("p"); p.className="meta"; p.style.margin="0"; p.textContent = it[S.note_key] || "";
        top.append(m, h, p);
        const f = document.createElement("div"); f.className="foot";
        const v = document.createElement("strong"); v.textContent = (isCurrency?"$":"") + it[S.secondary_key];
        const a = document.createElement("div");
        const eb = document.createElement("button"); eb.className="btn-ghost"; eb.textContent="Edit"; eb.onclick=()=>open(it); eb.style.marginRight="6px";
        const db = document.createElement("button"); db.className="btn-danger"; db.textContent="Delete"; db.onclick=()=>{{ items=items.filter(x=>x.id!==it.id); render(); }};
        a.append(eb, db); f.append(v, a); c.append(top, f); grid.appendChild(c);
      }});
    }}
    function open(it) {{
      editId = it ? it.id : null;
      document.getElementById("m-title").textContent = (it ? "Edit " : "Add ") + S.entity_singular;
      const sel = document.getElementById("f3"); sel.replaceChildren();
      S.filter_options.forEach(o => {{ const op=document.createElement("option"); op.value=o; op.textContent=o; sel.appendChild(op); }});
      document.getElementById("f1").value = it ? it[S.primary_key] : "";
      document.getElementById("f2").value = it ? it[S.secondary_key] : "";
      sel.value = it ? it[S.filter_key] : S.filter_options[0];
      document.getElementById("f4").value = it ? (it[S.note_key]||"") : "";
      document.getElementById("err").textContent = "";
      bg.classList.add("open");
    }}
    document.getElementById("add-btn").onclick = () => open(null);
    document.getElementById("cancel").onclick = () => bg.classList.remove("open");
    document.getElementById("search").oninput = (e) => {{ q = e.target.value.trim().toLowerCase(); render(); }};
    document.getElementById("form").onsubmit = (e) => {{
      e.preventDefault();
      const t = document.getElementById("f1").value.trim(), n = Number(document.getElementById("f2").value);
      if (t.length < 2 || !Number.isFinite(n) || n < 0) {{ document.getElementById("err").textContent = "Please enter valid values."; return; }}
      const obj = {{ [S.primary_key]: t, [S.secondary_key]: n, [S.filter_key]: document.getElementById("f3").value, [S.note_key]: document.getElementById("f4").value.trim() }};
      if (editId !== null) items = items.map(x => x.id===editId ? {{...x,...obj}} : x);
      else items.unshift({{id: nextId++, ...obj}});
      bg.classList.remove("open"); render();
    }};
    render();
  </script>
</body>
</html>
"""


def build_candidate_bundle(prompt: str, contract: dict[str, Any] | None = None) -> dict[str, Any]:
    spec = _build_spec(prompt)
    entity = _to_pascal(spec["entity_singular"])
    table = _to_snake(spec["entity_plural"])
    p_col = _to_snake(spec["primary_key"])
    s_col = _to_snake(spec["secondary_key"])
    f_col = _to_snake(spec["filter_key"])
    n_col = _to_snake(spec["note_key"])
    title = (contract or {}).get("title") or spec["title"]
    summary = (contract or {}).get("summary") or spec["subtitle"]
    allowed_opts = ", ".join(json.dumps(o) for o in spec["filter_options"])

    files = [
        {
            "path": "frontend/package.json",
            "operation": "upsert",
            "content": json.dumps(
                {
                    "name": table.replace("_", "-"),
                    "private": True,
                    "version": "0.1.0",
                    "type": "module",
                    "scripts": {"dev": "vite --host 0.0.0.0 --port 5173", "build": "vite build"},
                    "dependencies": {"vue": "^3.5.13"},
                    "devDependencies": {"@vitejs/plugin-vue": "^5.2.1", "vite": "^6.0.7"},
                },
                indent=2,
            ),
        },
        {
            "path": "frontend/index.html",
            "operation": "upsert",
            "content": f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title></head><body><div id="app"></div><script type="module" src="/src/main.js"></script></body></html>\n',
        },
        {
            "path": "frontend/vite.config.js",
            "operation": "upsert",
            "content": 'import { defineConfig } from "vite";\nimport vue from "@vitejs/plugin-vue";\n\nexport default defineConfig({ plugins: [vue()], server: { host: "0.0.0.0", port: 5173, proxy: { "/api": process.env.VITE_API_PROXY || "http://127.0.0.1:8000" } } });\n',
        },
        {
            "path": "frontend/src/main.js",
            "operation": "upsert",
            "content": 'import { createApp } from "vue";\nimport App from "./App.vue";\ncreateApp(App).mount("#app");\n',
        },
        {
            "path": "frontend/src/App.vue",
            "operation": "upsert",
            "content": f"""<script setup>
import {{ computed, onMounted, reactive, ref }} from "vue";

const filterOptions = {json.dumps(spec["filter_options"])};
const items = ref([]);
const activeFilter = ref("All");
const searchQuery = ref("");
const loading = ref(false);
const errorMsg = ref("");
const editingId = ref(null);
const form = reactive({{ {p_col}: "", {s_col}: 0, {f_col}: filterOptions[0], {n_col}: "" }});

const filteredItems = computed(() => {{
  const q = searchQuery.value.trim().toLowerCase();
  return items.value.filter((item) => {{
    const matchFilter = activeFilter.value === "All" || item.{f_col} === activeFilter.value;
    const matchSearch = !q || String(item.{p_col}).toLowerCase().includes(q) || String(item.{n_col} || "").toLowerCase().includes(q);
    return matchFilter && matchSearch;
  }});
}});

function resetForm() {{
  editingId.value = null;
  form.{p_col} = "";
  form.{s_col} = 0;
  form.{f_col} = filterOptions[0];
  form.{n_col} = "";
  errorMsg.value = "";
}}

function startEdit(item) {{
  editingId.value = item.id;
  form.{p_col} = item.{p_col};
  form.{s_col} = item.{s_col};
  form.{f_col} = item.{f_col};
  form.{n_col} = item.{n_col} || "";
  errorMsg.value = "";
}}

async function load() {{
  loading.value = true;
  errorMsg.value = "";
  try {{
    const res = await fetch("/api{spec['resource_path']}");
    if (!res.ok) throw new Error(`Load failed (HTTP ${{res.status}})`);
    items.value = await res.json();
  }} catch (err) {{
    errorMsg.value = err instanceof Error ? err.message : "Failed to load records.";
  }} finally {{
    loading.value = false;
  }}
}}

async function save() {{
  if (form.{p_col}.trim().length < 2 || Number(form.{s_col}) < 0) {{
    errorMsg.value = "Enter a valid title (2+ chars) and non-negative number.";
    return;
  }}
  errorMsg.value = "";
  const url = editingId.value ? `/api{spec['resource_path']}/${{editingId.value}}` : "/api{spec['resource_path']}";
  const method = editingId.value ? "PUT" : "POST";
  const res = await fetch(url, {{
    method,
    headers: {{ "Content-Type": "application/json" }},
    body: JSON.stringify({{ ...form, {p_col}: form.{p_col}.trim(), {n_col}: form.{n_col}.trim() }}),
  }});
  if (!res.ok) {{
    errorMsg.value = `Save failed (HTTP ${{res.status}}).`;
    return;
  }}
  resetForm();
  await load();
}}

async function remove(id) {{
  const res = await fetch(`/api{spec['resource_path']}/${{id}}`, {{ method: "DELETE" }});
  if (!res.ok && res.status !== 204) {{
    errorMsg.value = `Delete failed (HTTP ${{res.status}}).`;
    return;
  }}
  await load();
}}

onMounted(load);
</script>

<template>
  <div class="shell">
    <header class="header">
      <h1>{html.escape(title)}</h1>
      <p>{html.escape(summary)}</p>
    </header>

    <form class="form-card" @submit.prevent="save">
      <input v-model="form.{p_col}" required placeholder="{spec['primary_label']}" />
      <input v-model.number="form.{s_col}" type="number" step="any" min="0" required placeholder="{spec['secondary_label']}" />
      <select v-model="form.{f_col}">
        <option v-for="opt in filterOptions" :key="opt" :value="opt">{{{{ opt }}}}</option>
      </select>
      <input v-model="form.{n_col}" placeholder="{spec['note_label']}" />
      <div class="form-actions">
        <button type="submit" class="btn">{{{{ editingId ? "Update" : "Add" }}}} {spec['entity_singular']}</button>
        <button v-if="editingId" type="button" class="btn-ghost" @click="resetForm">Cancel</button>
      </div>
      <p v-if="errorMsg" class="error">{{{{ errorMsg }}}}</p>
    </form>

    <div class="toolbar">
      <div class="filters">
        <button
          v-for="opt in ['All', ...filterOptions]"
          :key="opt"
          type="button"
          :class="['btn-ghost', {{ active: activeFilter === opt }}]"
          @click="activeFilter = opt"
        >
          {{{{ opt }}}}
        </button>
      </div>
      <input v-model="searchQuery" type="search" placeholder="Search..." />
    </div>

    <p v-if="loading" class="muted">Loading records...</p>
    <p v-else-if="filteredItems.length === 0" class="muted">No records match the current view.</p>

    <section v-else class="grid">
      <article v-for="item in filteredItems" :key="item.id" class="card">
        <div class="meta">{{{{ item.{f_col} }}}}</div>
        <h3>{{{{ item.{p_col} }}}}</h3>
        <p class="muted">{{{{ item.{n_col} }}}}</p>
        <div class="foot">
          <strong>{{{{ item.{s_col} }}}}</strong>
          <div class="card-actions">
            <button type="button" class="btn-ghost" @click="startEdit(item)">Edit</button>
            <button type="button" class="btn-danger" @click="remove(item.id)">Delete</button>
          </div>
        </div>
      </article>
    </section>
  </div>
</template>

<style scoped>
.shell {{ --accent: {spec['accent']}; max-width: 1080px; margin: 0 auto; padding: 32px 24px 60px; font-family: ui-sans-serif, system-ui, sans-serif; color: #141821; }}
.header h1 {{ margin: 0 0 6px; font-size: 30px; }}
.header p {{ margin: 0 0 22px; color: #5b6472; }}
.form-card {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; padding: 16px; background: #fff; border: 1px solid #d9dee7; border-radius: 10px; margin-bottom: 18px; }}
input, select {{ padding: 9px 11px; border: 1px solid #d9dee7; border-radius: 7px; font: inherit; }}
.form-actions {{ display: flex; gap: 8px; align-items: center; }}
.toolbar {{ display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }}
.filters {{ display: flex; gap: 6px; flex-wrap: wrap; }}
.btn {{ background: var(--accent); color: #fff; border: 0; padding: 9px 16px; border-radius: 8px; font-weight: 600; cursor: pointer; }}
.btn-ghost {{ background: #fff; color: #141821; border: 1px solid #d9dee7; padding: 7px 12px; border-radius: 7px; cursor: pointer; }}
.btn-ghost.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
.btn-danger {{ background: none; color: #b42318; border: 0; font-weight: 600; cursor: pointer; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 14px; }}
.card {{ background: #fff; border: 1px solid #d9dee7; border-radius: 10px; padding: 16px; display: flex; flex-direction: column; gap: 8px; }}
.card h3 {{ margin: 0; font-size: 16px; }}
.meta, .muted {{ color: #5b6472; font-size: 13px; margin: 0; }}
.foot {{ display: flex; justify-content: space-between; align-items: center; margin-top: auto; padding-top: 10px; border-top: 1px solid #d9dee7; }}
.card-actions {{ display: flex; gap: 8px; }}
.error {{ grid-column: 1 / -1; color: #b42318; font-size: 13px; margin: 0; }}
</style>
""",
        },
        {
            "path": "frontend/preview.html",
            "operation": "upsert",
            "content": _generate_preview_html(spec),
        },
        {
            "path": "backend/requirements.txt",
            "operation": "upsert",
            "content": "fastapi>=0.115,<1\nuvicorn>=0.30,<1\npydantic>=2.8,<3\nsqlalchemy>=2.0,<3\nalembic>=1.13,<2\npsycopg[binary]>=3.2,<4\npytest>=8,<9\nhttpx>=0.27,<1\n",
        },
        {
            "path": "backend/app/schemas.py",
            "operation": "upsert",
            "content": f"""from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

AllowedFilter = Literal[{allowed_opts}]


class {entity}Base(BaseModel):
    {p_col}: str = Field(min_length=2, max_length=140)
    {s_col}: float = Field(ge=0)
    {f_col}: AllowedFilter
    {n_col}: str = Field(default="", max_length=500)


class {entity}Create({entity}Base):
    pass


class {entity}Update({entity}Base):
    pass


class {entity}Out({entity}Base):
    model_config = ConfigDict(from_attributes=True)
    id: int
""",
        },
        {
            "path": "backend/app/main.py",
            "operation": "upsert",
            "content": f"""from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Column, Float, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.schemas import {entity}Create, {entity}Out, {entity}Update

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/{table}")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class {entity}Row(Base):
    __tablename__ = "{table}"
    id = Column(Integer, primary_key=True, index=True)
    {p_col} = Column(String(140), nullable=False)
    {s_col} = Column(Float, nullable=False, default=0.0)
    {f_col} = Column(String(60), nullable=False, index=True)
    {n_col} = Column(String(500), nullable=False, default="")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app = FastAPI(title="{title} API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {{"status": "ok"}}


@app.get("/api{spec['resource_path']}", response_model=list[{entity}Out])
def list_items(
    {f_col}: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select({entity}Row).order_by({entity}Row.id.desc())
    if {f_col} and {f_col} != "All":
        stmt = stmt.where({entity}Row.{f_col} == {f_col})
    if q:
        stmt = stmt.where({entity}Row.{p_col}.ilike(f"%{{q.strip()}}%"))
    return list(db.scalars(stmt).all())


@app.post("/api{spec['resource_path']}", response_model={entity}Out, status_code=201)
def create_item(payload: {entity}Create, db: Session = Depends(get_db)):
    row = {entity}Row(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@app.put("/api{spec['resource_path']}/{{item_id}}", response_model={entity}Out)
def update_item(item_id: int, payload: {entity}Update, db: Session = Depends(get_db)):
    row = db.get({entity}Row, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="{entity} not found")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


@app.delete("/api{spec['resource_path']}/{{item_id}}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    row = db.get({entity}Row, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="{entity} not found")
    db.delete(row)
    db.commit()
""",
        },
        {
            "path": "backend/migrations/README.md",
            "operation": "upsert",
            "content": f"# PostgreSQL Migrations\n\n```sql\nCREATE TABLE IF NOT EXISTS {table} (\n  id SERIAL PRIMARY KEY,\n  {p_col} VARCHAR(140) NOT NULL,\n  {s_col} DOUBLE PRECISION NOT NULL CHECK ({s_col} >= 0),\n  {f_col} VARCHAR(60) NOT NULL,\n  {n_col} VARCHAR(500) NOT NULL DEFAULT ''\n);\n```\n",
        },
        {
            "path": "backend/seed.py",
            "operation": "upsert",
            "content": f"""from __future__ import annotations

from sqlalchemy import select
from app.main import Base, SessionLocal, engine, {entity}Row

SEED_ITEMS = {json.dumps([{p_col: r[spec['primary_key']], s_col: r[spec['secondary_key']], f_col: r[spec['filter_key']], n_col: r.get(spec['note_key'], '')} for r in spec['seed']], indent=2)}


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.scalars(select({entity}Row).limit(1)).first() is not None:
            return
        for item in SEED_ITEMS:
            db.add({entity}Row(**item))
        db.commit()


if __name__ == "__main__":
    seed()
""",
        },
        {
            "path": "backend/tests/test_api.py",
            "operation": "upsert",
            "content": f"""from __future__ import annotations

from fastapi.testclient import TestClient
from app.main import app


def test_healthz() -> None:
    client = TestClient(app)
    assert client.get("/healthz").status_code == 200


def test_rejects_invalid_payload() -> None:
    client = TestClient(app)
    response = client.post("/api{spec['resource_path']}", json={{"{p_col}": "x", "{s_col}": -1, "{f_col}": "Invalid"}})
    assert response.status_code == 422
""",
        },
        {
            "path": "README.md",
            "operation": "upsert",
            "content": f"# {title}\n\n{summary}\n\nStack: Vue.js 3 (Vite) + FastAPI + PostgreSQL.\n",
        },
    ]
    return {"summary": f"Generated {title} Vue 3 + FastAPI + PostgreSQL candidate with preview.html.", "files": files}
