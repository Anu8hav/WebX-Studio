import type { ComplianceProfile } from "./compliance.js";
import type { ApiOperation, ArchitectureContract, CodeBundle, EntityContract } from "./schemas.js";

const DISCLAIMER =
  "Automated starter template — not legal advice. " +
  "Review notices, retention periods, and officer contacts with a qualified privacy professional before production.";

function normalizeRegion(profile?: ComplianceProfile | null): "india" | "europe" | "both" | "global" {
  const r = String(profile?.region ?? "global").toLowerCase();
  if (r === "india" || r === "europe" || r === "both") return r;
  return "global";
}

function regionLabel(region: "india" | "europe" | "both" | "global"): string {
  switch (region) {
    case "india":
      return "India (DPDP Act 2023) + WCAG 2.1 AA";
    case "europe":
      return "Europe (GDPR) + WCAG 2.1 AA";
    case "both":
      return "India (DPDP Act 2023) + Europe (GDPR) + WCAG 2.1 AA";
    default:
      return "Global (WCAG 2.1 AA Accessibility)";
  }
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function escapeJsonForScript(value: unknown): string {
  return JSON.stringify(value)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026");
}

function toPascal(raw: string): string {
  const cleaned = raw.replace(/[^A-Za-z0-9]+/g, " ").trim();
  if (!cleaned) return "Item";
  const words = cleaned.split(/\s+/);
  return words.map((w) => w[0].toUpperCase() + w.slice(1).toLowerCase()).join("");
}

function toSnake(raw: string): string {
  return raw
    .replace(/[^A-Za-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .toLowerCase() || "items";
}

export type DomainKind =
  | "catalog"
  | "task"
  | "feedback"
  | "reading"
  | "expense"
  | "custom";

interface DomainSpec {
  kind: DomainKind;
  title: string;
  subtitle: string;
  entitySingular: string;
  entityPlural: string;
  resourcePath: string;
  theme: {
    bg: string;
    surface: string;
    surfaceAlt: string;
    border: string;
    text: string;
    muted: string;
    accent: string;
    accentHover: string;
    accentText: string;
    accentSoft: string;
  };
  primaryField: { key: string; label: string; placeholder: string; type: "text" | "number" };
  secondaryField: { key: string; label: string; placeholder: string; type: "text" | "number" };
  filterField: { key: string; label: string; options: string[] };
  noteField: { key: string; label: string; placeholder: string };
  metricLabel: string;
  seed: Array<Record<string, string | number | boolean>>;
}

function detectDomain(prompt: string): DomainKind {
  const lower = prompt.toLowerCase();
  if (/(product|catalog|store|shop|e-?commerce|inventory|item|price)/.test(lower)) return "catalog";
  if (/(expense|budget|finance|ledger|spending|invoice|transaction|money)/.test(lower)) return "expense";
  if (/(feedback|feature request|roadmap|upvote|suggestion|board|issue)/.test(lower)) return "feedback";
  if (/(book|reading|library|author|novel|article|reading list)/.test(lower)) return "reading";
  if (/(task|todo|to-do|kanban|checklist|project|sprint|habit)/.test(lower)) return "task";
  return "custom";
}

function deriveCustomTitle(prompt: string): string {
  const stripped = prompt
    .replace(/^(build|create|make|design|develop)\s+(a|an|the|me\s+a|me\s+an)?\s*/i, "")
    .replace(/\b(with|where|that|using|for)\b.*$/i, "")
    .replace(/[.,!?;:]+$/g, "")
    .trim();
  if (stripped.length >= 3 && stripped.length <= 42) {
    return stripped
      .split(/\s+/)
      .slice(0, 5)
      .map((w) => w[0].toUpperCase() + w.slice(1))
      .join(" ");
  }
  return "Workspace Studio";
}

function buildDomainSpec(prompt: string): DomainSpec {
  const kind = detectDomain(prompt);

  if (kind === "catalog") {
    return {
      kind,
      title: "Atelier Catalog",
      subtitle: "Curated goods inventory with live category filtering and instant pricing controls.",
      entitySingular: "Product",
      entityPlural: "Products",
      resourcePath: "/products",
      theme: {
        bg: "#f7f6f2",
        surface: "#ffffff",
        surfaceAlt: "#efede6",
        border: "#e2dfd5",
        text: "#181816",
        muted: "#656259",
        accent: "#1e3a34",
        accentHover: "#152b26",
        accentText: "#ffffff",
        accentSoft: "#e7efec",
      },
      primaryField: { key: "name", label: "Product name", placeholder: "Stoneware Pour-Over Kettle", type: "text" },
      secondaryField: { key: "price", label: "Price (USD)", placeholder: "84.00", type: "number" },
      filterField: { key: "category", label: "Category", options: ["Homeware", "Lighting", "Desk", "Textiles"] },
      noteField: { key: "description", label: "Short note", placeholder: "Matte glaze finish, handcrafted in small batches." },
      metricLabel: "Catalog value",
      seed: [
        { id: 1, name: "Ceramic Pour-Over Carafe", price: 68, category: "Homeware", description: "Wheel-thrown matte stoneware with thermal base.", status: "In stock" },
        { id: 2, name: "Brushed Brass Desk Lamp", price: 185, category: "Lighting", description: "Adjustable arm with warm 2700K diffused beam.", status: "In stock" },
        { id: 3, name: "Solid Walnut Monitor Stand", price: 129, category: "Desk", description: "Satin oil finish with under-shelf storage bay.", status: "Low stock" },
        { id: 4, name: "Belgian Linen Throw", price: 96, category: "Textiles", description: "Stone-washed heavyweight weave in natural oat.", status: "In stock" },
        { id: 5, name: "Fluted Glass Tumbler Set", price: 42, category: "Homeware", description: "Set of four mouth-blown borosilicate glasses.", status: "In stock" },
        { id: 6, name: "Anodized Aluminum Tray", price: 54, category: "Desk", description: "Precision-milled catchall for pens and keys.", status: "In stock" },
      ],
    };
  }

  if (kind === "expense") {
    return {
      kind,
      title: "ClearLedger",
      subtitle: "Track daily spending, inspect category distribution, and export monthly records.",
      entitySingular: "Expense",
      entityPlural: "Expenses",
      resourcePath: "/expenses",
      theme: {
        bg: "#f4f6f8",
        surface: "#ffffff",
        surfaceAlt: "#eaeff4",
        border: "#d7e0e8",
        text: "#0f172a",
        muted: "#526071",
        accent: "#0f4c81",
        accentHover: "#0b3963",
        accentText: "#ffffff",
        accentSoft: "#e6eff8",
      },
      primaryField: { key: "title", label: "Description", placeholder: "Cloud hosting renewal", type: "text" },
      secondaryField: { key: "amount", label: "Amount (USD)", placeholder: "120.50", type: "number" },
      filterField: { key: "category", label: "Category", options: ["Software", "Operations", "Travel", "Meals"] },
      noteField: { key: "notes", label: "Receipt note", placeholder: "Monthly team subscription, invoice #481." },
      metricLabel: "Total spend",
      seed: [
        { id: 1, title: "Local Server Hosting", amount: 142.8, category: "Software", notes: "Development workstation backup.", date: "2026-12-18" },
        { id: 2, title: "PostgreSQL Storage Volume", amount: 88.0, category: "Software", notes: "Local automated daily backups enabled.", date: "2026-12-16" },
        { id: 3, title: "Client Kickoff Train Tickets", amount: 64.5, category: "Travel", notes: "Round-trip regional rail fare.", date: "2026-12-14" },
        { id: 4, title: "Team Working Lunch", amount: 93.25, category: "Meals", notes: "Sprint review meeting downtown.", date: "2026-12-12" },
        { id: 5, title: "Office Ergonomic Lighting", amount: 215.0, category: "Operations", notes: "Two studio desk lamps.", date: "2026-12-10" },
        { id: 6, title: "Domain & TLS Renewal", amount: 36.0, category: "Software", notes: "Annual DNS management plan.", date: "2026-12-08" },
      ],
    };
  }

  if (kind === "feedback") {
    return {
      kind,
      title: "Pulse Board",
      subtitle: "Collect product feedback, prioritize by votes, and track delivery status.",
      entitySingular: "Feedback",
      entityPlural: "Feedback items",
      resourcePath: "/feedback",
      theme: {
        bg: "#f8f9fb",
        surface: "#ffffff",
        surfaceAlt: "#eef1f6",
        border: "#dde2eb",
        text: "#141821",
        muted: "#5b6475",
        accent: "#3b3f8c",
        accentHover: "#2e3170",
        accentText: "#ffffff",
        accentSoft: "#ecedf8",
      },
      primaryField: { key: "message", label: "Feedback summary", placeholder: "Add one-click CSV export for tables", type: "text" },
      secondaryField: { key: "votes", label: "Initial votes", placeholder: "1", type: "number" },
      filterField: { key: "status", label: "Status", options: ["Open", "Planned", "In Progress", "Shipped"] },
      noteField: { key: "details", label: "Context", placeholder: "Helps operations share weekly snapshots faster." },
      metricLabel: "Total votes",
      seed: [
        { id: 1, message: "Keyboard shortcuts for fast triage", votes: 42, status: "Planned", details: "Allow J/K navigation and E to mark resolved." },
        { id: 2, message: "Dark mode contrast refinement", votes: 31, status: "In Progress", details: "Increase subtle hairline contrast on 1080p panels." },
        { id: 3, message: "Webhook retry history view", votes: 27, status: "Open", details: "Inspect failed delivery payloads and retry manually." },
        { id: 4, message: "Role-based project templates", votes: 19, status: "Open", details: "Preconfigure read-only reviewers per workspace." },
        { id: 5, message: "Live preview mobile frame toggle", votes: 54, status: "Shipped", details: "Switch between desktop, tablet, and phone widths." },
      ],
    };
  }

  if (kind === "reading") {
    return {
      kind,
      title: "Folio Shelf",
      subtitle: "Organize books and essays by reading state with concise personal notes.",
      entitySingular: "Entry",
      entityPlural: "Entries",
      resourcePath: "/entries",
      theme: {
        bg: "#f6f3ee",
        surface: "#fffdf9",
        surfaceAlt: "#ede8df",
        border: "#dfd7ca",
        text: "#221e1a",
        muted: "#6b6156",
        accent: "#7c3f2c",
        accentHover: "#613021",
        accentText: "#ffffff",
        accentSoft: "#f4e9e4",
      },
      primaryField: { key: "title", label: "Title", placeholder: "Designing Data-Intensive Applications", type: "text" },
      secondaryField: { key: "pages", label: "Pages", placeholder: "320", type: "number" },
      filterField: { key: "status", label: "Status", options: ["To Read", "Reading", "Finished"] },
      noteField: { key: "author", label: "Author", placeholder: "Martin Kleppmann" },
      metricLabel: "Pages logged",
      seed: [
        { id: 1, title: "Designing Data-Intensive Applications", pages: 611, status: "Reading", author: "Martin Kleppmann" },
        { id: 2, title: "The Elements of Typographic Style", pages: 398, status: "Finished", author: "Robert Bringhurst" },
        { id: 3, title: "A Pattern Language", pages: 1171, status: "To Read", author: "Christopher Alexander" },
        { id: 4, title: "The Design of Everyday Things", pages: 368, status: "Finished", author: "Don Norman" },
        { id: 5, title: "Shape Up", pages: 138, status: "Reading", author: "Ryan Singer" },
      ],
    };
  }

  if (kind === "task") {
    return {
      kind,
      title: "Northstar Tasks",
      subtitle: "Plan focused daily execution with instant status filters and clean completion tracking.",
      entitySingular: "Task",
      entityPlural: "Tasks",
      resourcePath: "/tasks",
      theme: {
        bg: "#f5f6f8",
        surface: "#ffffff",
        surfaceAlt: "#ebedf2",
        border: "#d9dee7",
        text: "#111827",
        muted: "#5b6472",
        accent: "#1f2937",
        accentHover: "#0f172a",
        accentText: "#ffffff",
        accentSoft: "#e9edf3",
      },
      primaryField: { key: "title", label: "Task title", placeholder: "Verify PostgreSQL migration rollback", type: "text" },
      secondaryField: { key: "estimate", label: "Estimate (hrs)", placeholder: "2", type: "number" },
      filterField: { key: "status", label: "State", options: ["Open", "In Progress", "Completed"] },
      noteField: { key: "notes", label: "Details", placeholder: "Include integration test results in PR summary." },
      metricLabel: "Estimated hours",
      seed: [
        { id: 1, title: "Finalize Vue 3 CRUD form validation", estimate: 3, status: "Completed", notes: "Show field-level errors before submitting." },
        { id: 2, title: "Connect FastAPI routes to PostgreSQL pool", estimate: 4, status: "In Progress", notes: "Use parameterized SQLAlchemy sessions." },
        { id: 3, title: "Write pytest cases for invalid payloads", estimate: 2, status: "Open", notes: "Ensure 422 responses do not insert rows." },
        { id: 4, title: "Document local Ollama tuning steps", estimate: 1.5, status: "Open", notes: "Cover OLLAMA_NUM_CTX and timeout guidance." },
        { id: 5, title: "Verify Docker Compose health probe", estimate: 2, status: "Completed", notes: "Point readiness probe at GET /healthz." },
      ],
    };
  }

  const customTitle = deriveCustomTitle(prompt);
  return {
    kind: "custom",
    title: customTitle,
    subtitle: `Interactive workspace tailored for: ${prompt.slice(0, 120)}${prompt.length > 120 ? "..." : ""}`,
    entitySingular: "Record",
    entityPlural: "Records",
    resourcePath: "/records",
    theme: {
      bg: "#f5f7f6",
      surface: "#ffffff",
      surfaceAlt: "#e9eeec",
      border: "#d4ddd9",
      text: "#12201b",
      muted: "#52655e",
      accent: "#165c4b",
      accentHover: "#0e4336",
      accentText: "#ffffff",
      accentSoft: "#e4f0ec",
    },
    primaryField: { key: "title", label: "Title", placeholder: "Enter record title", type: "text" },
    secondaryField: { key: "score", label: "Priority (1-5)", placeholder: "3", type: "number" },
    filterField: { key: "status", label: "Status", options: ["Active", "Planned", "Archived"] },
    noteField: { key: "notes", label: "Notes", placeholder: "Add concise details for this item." },
    metricLabel: "Total records",
    seed: [
      { id: 1, title: `${customTitle} — Core Launch Plan`, score: 5, status: "Active", notes: "Primary user flow and responsive layout ready." },
      { id: 2, title: "API Schema & Validation Contract", score: 4, status: "Active", notes: "FastAPI Pydantic v2 models mapped to PostgreSQL." },
      { id: 3, title: "Seed Dataset & Demo Walkthrough", score: 3, status: "Planned", notes: "Populate sample entries for immediate preview." },
      { id: 4, title: "Mobile Viewport Polish", score: 4, status: "Planned", notes: "Confirm accessible touch targets and spacing." },
    ],
  };
}

export function buildArchitectureContract(
  prompt: string,
  complianceProfile?: ComplianceProfile | null
): ArchitectureContract {
  const spec = buildDomainSpec(prompt);
  const entityName = toPascal(spec.entitySingular);
  const region = normalizeRegion(complianceProfile);
  const hasDpdp = region === "india" || region === "both";
  const hasGdpr = region === "europe" || region === "both";
  const hasPrivacy = hasDpdp || hasGdpr;

  const entity: EntityContract = {
    name: entityName,
    fields: [
      {
        name: toSnake(spec.primaryField.key),
        type: "string",
        required: true,
        validation: "Non-empty trimmed text, 2-140 characters",
      },
      {
        name: toSnake(spec.secondaryField.key),
        type: spec.secondaryField.type === "number" ? "number" : "string",
        required: true,
        validation: spec.secondaryField.type === "number" ? "Must be >= 0" : "Max 120 characters",
      },
      {
        name: toSnake(spec.filterField.key),
        type: "string",
        required: true,
        validation: `One of: ${spec.filterField.options.join(", ")}`,
      },
      {
        name: toSnake(spec.noteField.key),
        type: "string",
        required: false,
        validation: "Optional text, max 500 characters",
      },
    ],
  };

  const pages = [
    `${spec.entityPlural} Workspace`,
    `Create / Edit ${spec.entitySingular} Drawer`,
    "Summary & Filter Bar",
  ];
  const entities: EntityContract[] = [entity];
  const apiOperations: ApiOperation[] = [
    { method: "GET", path: spec.resourcePath, purpose: `List ${spec.entityPlural.toLowerCase()} with optional ${spec.filterField.key} filter and search query` },
    { method: "POST", path: spec.resourcePath, purpose: `Validate and insert a new ${spec.entitySingular.toLowerCase()} row in PostgreSQL` },
    { method: "PUT", path: `${spec.resourcePath}/{item_id}`, purpose: `Update an existing ${spec.entitySingular.toLowerCase()} record` },
    { method: "DELETE", path: `${spec.resourcePath}/{item_id}`, purpose: `Remove a ${spec.entitySingular.toLowerCase()} record by ID` },
    { method: "GET", path: "/healthz", purpose: "Service readiness probe for local and Docker runs" },
  ];
  const acceptanceChecks = [
    `Create a valid ${spec.entitySingular.toLowerCase()} and confirm it appears immediately in the list.`,
    `Reload after an API restart and verify PostgreSQL persistence retains the ${spec.entitySingular.toLowerCase()}.`,
    `Filter by ${spec.filterField.label.toLowerCase()} and search by ${spec.primaryField.label.toLowerCase()}.`,
    `Update and delete a ${spec.entitySingular.toLowerCase()} record cleanly.`,
    "Reject invalid or empty input with HTTP 422 without inserting a row.",
    "WCAG 2.1 AA: keyboard navigation, skip link, semantic landmarks, visible labels, focus outlines, and reduced motion.",
  ];
  const assumptions = [
    "Target stack is fixed to Vue.js 3 (Vite), FastAPI, and PostgreSQL.",
    "Single-user local workspace mode; authentication can be layered later if needed.",
    "Self-contained frontend/preview.html mirrors the Vue UI for zero-build sandboxed preview.",
    `Active compliance target: ${regionLabel(region)}.`,
  ];

  if (hasPrivacy) {
    pages.push("Privacy Notice & Data Rights Modal");
    entities.push({
      name: "ConsentRecord",
      fields: [
        { name: "subject_id", type: "string", required: true, validation: "1-120 chars" },
        { name: "region", type: "string", required: true, validation: "india, europe, both" },
        { name: "purpose", type: "string", required: true, validation: "Max 120 chars" },
        { name: "granted", type: "boolean", required: true, validation: "Default false until explicit action" },
        { name: "notice_version", type: "string", required: true, validation: "e.g. 1.0" },
      ],
    });
    apiOperations.push(
      { method: "GET", path: "/api/privacy/notice", purpose: "Fetch active DPDP/GDPR privacy notice and officer contacts" },
      { method: "POST", path: "/api/privacy/consent", purpose: "Record explicit affirmative consent choice" },
      { method: "POST", path: "/api/privacy/consent/withdraw", purpose: "Withdraw previously granted consent" },
      { method: "GET", path: "/api/privacy/export", purpose: "Export stored records and consent log as JSON" },
      { method: "DELETE", path: "/api/privacy/erase", purpose: "Erase personal workspace entries and revoke consent" }
    );
    assumptions.push(DISCLAIMER);
  }
  if (hasDpdp) {
    acceptanceChecks.push(
      "DPDP Act 2023: form consent checkbox starts unchecked, Privacy Notice cites DPBI, and Grievance Officer + Withdraw Consent are accessible."
    );
    assumptions.push("Placeholder Grievance Officer contact: grievance@example.com (replace before launch).");
  }
  if (hasGdpr) {
    acceptanceChecks.push(
      "GDPR: cookie banner offers equal-weight Accept All / Reject All / Manage Preferences, non-essential toggles default OFF, and export/erase controls work."
    );
    assumptions.push("Placeholder DPO contact: dpo@example.com (replace before launch).");
  }

  return {
    title: spec.title,
    summary: spec.subtitle,
    audience: "End users managing records through a responsive, accessible browser dashboard backed by FastAPI and PostgreSQL.",
    pages,
    entities,
    api_operations: apiOperations,
    acceptance_checks: acceptanceChecks,
    assumptions,
    clarifying_questions: [
      `Would you like extra fields on each ${spec.entitySingular.toLowerCase()} (such as priority badge, tags, or due date)?`,
      "Which visual direction should we use: Clean Light SaaS, Warm Editorial, Deep Slate Dark, or Emerald Studio?",
      `Would you like sorting controls or quick status toggle actions on ${spec.entityPlural.toLowerCase()}?`,
    ],
  };
}

function generatePreviewHtml(
  spec: DomainSpec,
  complianceProfile?: ComplianceProfile | null
): string {
  const region = normalizeRegion(complianceProfile);
  const hasDpdp = region === "india" || region === "both";
  const hasGdpr = region === "europe" || region === "both";
  const hasPrivacy = hasDpdp || hasGdpr;

  const safeTitle = escapeHtml(spec.title);
  const safeSubtitle = escapeHtml(spec.subtitle);
  const safeEntity = escapeHtml(spec.entitySingular);
  const safePlural = escapeHtml(spec.entityPlural);
  const safeMetricLabel = escapeHtml(spec.metricLabel);
  const safePrimaryLabel = escapeHtml(spec.primaryField.label);
  const safeSecondaryLabel = escapeHtml(spec.secondaryField.label);
  const safeFilterLabel = escapeHtml(spec.filterField.label);
  const safeNoteLabel = escapeHtml(spec.noteField.label);
  const safeRegionLabel = escapeHtml(regionLabel(region));
  const safeDisclaimer = escapeHtml(DISCLAIMER);
  const specJson = escapeJsonForScript({ ...spec, region });

  const dpdpConsentHtml = hasDpdp
    ? `<div class="consent-box">
        <label class="consent-row" for="dpdp-consent">
          <input id="dpdp-consent" name="dpdp-consent" type="checkbox" required>
          <span>I give free, specific, and informed consent to store this entry in this demo workspace. <button type="button" class="link-btn" id="open-privacy-inline">Read Privacy Notice</button></span>
        </label>
      </div>`
    : "";

  const gdprBannerHtml = hasGdpr
    ? `<aside class="cookie-banner" id="gdpr-banner" role="region" aria-label="Cookie and privacy consent">
        <div class="cookie-copy">
          <strong>Privacy &amp; Cookie Preferences (GDPR)</strong>
          <span>Essential local storage keeps this demo working. Non-essential categories stay OFF unless you opt in.</span>
        </div>
        <div class="cookie-actions">
          <button type="button" class="btn-consent" id="gdpr-reject">Reject All</button>
          <button type="button" class="btn-consent" id="gdpr-manage">Manage Preferences</button>
          <button type="button" class="btn-consent" id="gdpr-accept">Accept All</button>
        </div>
      </aside>`
    : "";

  const footerButtons: string[] = [
    '<button type="button" class="link-btn" id="open-privacy-footer">Privacy Notice</button>',
  ];
  if (hasDpdp) {
    footerButtons.push('<button type="button" class="link-btn" id="withdraw-consent-btn">Withdraw Consent</button>');
    footerButtons.push('<button type="button" class="link-btn" id="open-grievance-btn">Grievance Officer</button>');
  }
  if (hasGdpr) {
    footerButtons.push('<button type="button" class="link-btn" id="open-cookie-btn">Cookie Settings</button>');
    footerButtons.push('<button type="button" class="link-btn" id="export-data-btn">Export Data (JSON)</button>');
  }
  if (hasPrivacy) {
    footerButtons.push('<button type="button" class="link-btn danger-link" id="erase-data-btn">Erase All Data</button>');
  }

  const dpdpNoticeItems = hasDpdp
    ? `<li><strong>DPDP Act 2023 (India):</strong> Consent is free, specific, informed, and withdrawable anytime via Withdraw Consent.</li>
       <li><strong>Complaint Path:</strong> Unresolved issues may be escalated to the Data Protection Board of India (DPBI).</li>
       <li><strong>Language &amp; Minors:</strong> Notice supports English and regional Eighth Schedule language translation; users under 18 require verifiable parental consent.</li>
       <li><strong>Grievance Officer (placeholder):</strong> grievance@example.com — use the Grievance Officer drawer for redressal requests.</li>
       <li><strong>Data Principal Rights:</strong> View summary, correct/edit, erase/delete, and designate a nominee.</li>`
    : "";

  const gdprNoticeItems = hasGdpr
    ? `<li><strong>GDPR (Europe):</strong> Lawful basis is explicit Consent (optional analytics/preferences) and Contract/Legitimate Interest (essential workspace state).</li>
       <li><strong>Recipients &amp; Transfers:</strong> Demo data remains in-browser with no third-party transfers.</li>
       <li><strong>Retention Period:</strong> Demo records are retained only for the active browser session (default production policy: 90 days unless erased earlier).</li>
       <li><strong>DPO Contact (placeholder):</strong> dpo@example.com (30-day response SLA for access, export, or erasure).</li>
       <li><strong>Data Subject Rights:</strong> Export Data (JSON), Withdraw Consent via Cookie Settings, and Erase All Data anytime.</li>`
    : "";

  const globalNoticeItems = !hasPrivacy
    ? `<li>This workspace uses local browser state only for demonstration and enforces WCAG 2.1 AA accessibility defaults.</li>
       <li>Select India (DPDP) or Europe (GDPR) in Site Studio to enable regional consent, grievance, and erasure controls.</li>`
    : "";

  const grievanceModalHtml = hasDpdp
    ? `<div class="modal-backdrop" id="grievance-backdrop" role="dialog" aria-modal="true" aria-labelledby="grievance-title">
        <form class="modal" id="grievance-form">
          <h2 id="grievance-title">Grievance Officer Redressal</h2>
          <p class="meta">Placeholder contact: <strong>grievance@example.com</strong> · Response SLA target: 7 business days. If unresolved, you may complain to the Data Protection Board of India (DPBI).</p>
          <div class="field">
            <label for="g-email">Your contact email</label>
            <input id="g-email" type="email" required placeholder="you@example.com">
          </div>
          <div class="field">
            <label for="g-msg">Grievance or data rights request (edit, erase, nominee)</label>
            <textarea id="g-msg" rows="3" required placeholder="Describe your request..."></textarea>
          </div>
          <div class="modal-actions">
            <button type="button" class="btn-secondary" id="close-grievance">Close</button>
            <button type="submit" class="btn-primary">Submit locally</button>
          </div>
        </form>
      </div>`
    : "";

  const cookieModalHtml = hasGdpr
    ? `<div class="modal-backdrop" id="cookie-backdrop" role="dialog" aria-modal="true" aria-labelledby="cookie-title">
        <div class="modal">
          <h2 id="cookie-title">Cookie &amp; Privacy Settings</h2>
          <p class="meta">Non-essential categories are OFF by default. Update your preferences anytime.</p>
          <label class="consent-row" for="ck-essential"><input id="ck-essential" type="checkbox" checked disabled><span><strong>Strictly Necessary</strong> — Always active for core workspace state.</span></label>
          <label class="consent-row" for="ck-prefs"><input id="ck-prefs" type="checkbox"><span><strong>Preferences</strong> — Remember filter and display settings.</span></label>
          <label class="consent-row" for="ck-analytics"><input id="ck-analytics" type="checkbox"><span><strong>Analytics</strong> — Local usage summaries (no third-party tracking).</span></label>
          <div class="modal-actions">
            <button type="button" class="btn-secondary" id="cookie-reject-all">Reject All</button>
            <button type="button" class="btn-secondary" id="cookie-save">Save Choices</button>
            <button type="button" class="btn-secondary" id="cookie-accept-all">Accept All</button>
          </div>
        </div>
      </div>`
    : "";

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${safeTitle}</title>
  <style>
    :root {
      --bg: ${spec.theme.bg};
      --surface: ${spec.theme.surface};
      --surface-alt: ${spec.theme.surfaceAlt};
      --border: ${spec.theme.border};
      --text: ${spec.theme.text};
      --muted: ${spec.theme.muted};
      --accent: ${spec.theme.accent};
      --accent-hover: ${spec.theme.accentHover};
      --accent-text: ${spec.theme.accentText};
      --accent-soft: ${spec.theme.accentSoft};
      --danger: #b42318;
      --danger-soft: #fef3f2;
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--text);
      background: var(--bg);
    }
    * { box-sizing: border-box; }
    body { margin: 0; background: var(--bg); color: var(--text); line-height: 1.5; min-height: 100vh; display: flex; flex-direction: column; -webkit-font-smoothing: antialiased; }
    button, input, select, textarea { font: inherit; color: inherit; }
    .skip-link { position: absolute; left: -9999px; top: 0; background: var(--accent); color: #fff; padding: 10px 14px; border-radius: 6px; z-index: 200; font-weight: 600; text-decoration: none; }
    .skip-link:focus { left: 12px; top: 12px; }
    .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
    button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, a:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
    .topbar {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 20;
    }
    .topbar-inner {
      max-width: 1180px;
      margin: 0 auto;
      padding: 0 24px;
      height: 64px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
    }
    .brand { font-size: 18px; font-weight: 700; letter-spacing: -0.02em; white-space: nowrap; }
    .nav-links { display: flex; gap: 22px; font-size: 14px; color: var(--muted); }
    .nav-links button { background: none; border: 0; padding: 6px 0; cursor: pointer; font-weight: 500; border-bottom: 2px solid transparent; }
    .nav-links button.active { color: var(--text); border-bottom-color: var(--accent); }
    .btn-primary {
      background: var(--accent);
      color: var(--accent-text);
      border: 1px solid var(--accent);
      padding: 9px 16px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: background 150ms ease, transform 150ms ease;
    }
    .btn-primary:hover { background: var(--accent-hover); transform: translateY(-1px); }
    .btn-secondary {
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
    }
    .btn-secondary:hover { background: var(--surface-alt); }
    .btn-danger {
      background: transparent;
      color: var(--danger);
      border: 1px solid transparent;
      padding: 6px 10px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    .btn-danger:hover { background: var(--danger-soft); }
    .btn-consent { background: var(--surface); color: var(--text); border: 1px solid #9aa4b2; padding: 8px 14px; border-radius: 8px; font-weight: 600; font-size: 13px; cursor: pointer; min-width: 126px; }
    .btn-consent:hover { background: var(--surface-alt); }
    .link-btn { background: none; border: 0; padding: 0; color: var(--accent); font: inherit; font-size: 12.5px; font-weight: 600; text-decoration: underline; cursor: pointer; }
    .danger-link { color: var(--danger); }
    .container { flex: 1 0 auto; width: 100%; max-width: 1180px; margin: 0 auto; padding: 36px 24px 64px; }
    .hero { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; margin-bottom: 28px; flex-wrap: wrap; }
    .hero h1 { margin: 0 0 8px; font-size: clamp(28px, 3.6vw, 40px); line-height: 1.12; letter-spacing: -0.03em; }
    .hero p { margin: 0; color: var(--muted); max-width: 62ch; font-size: 15px; }
    .metrics {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 28px;
    }
    .metric {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 18px 20px;
    }
    .metric-label { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
    .metric-value { font-size: 26px; font-weight: 700; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
    .toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      margin-bottom: 18px;
      flex-wrap: wrap;
    }
    .segmented {
      display: inline-flex;
      background: var(--surface-alt);
      padding: 4px;
      border-radius: 9px;
      gap: 2px;
      flex-wrap: wrap;
    }
    .segmented button {
      border: 0;
      background: transparent;
      padding: 7px 12px;
      border-radius: 6px;
      font-size: 13px;
      font-weight: 500;
      color: var(--muted);
      cursor: pointer;
    }
    .segmented button.active { background: var(--surface); color: var(--text); box-shadow: 0 1px 2px rgba(0,0,0,0.06); }
    .search-input {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 9px 12px;
      min-width: 240px;
      font-size: 13px;
      outline: none;
    }
    .search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
      gap: 16px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 16px;
      transition: transform 150ms ease, border-color 150ms ease;
    }
    .card:hover { transform: translateY(-2px); border-color: #b8c0cc; }
    .card-meta { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
    .card-title { margin: 0 0 8px; font-size: 17px; font-weight: 650; letter-spacing: -0.015em; }
    .card-note { margin: 0; font-size: 13.5px; color: var(--muted); }
    .card-footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-top: 14px;
      border-top: 1px solid var(--border);
      gap: 10px;
    }
    .card-number { font-size: 18px; font-weight: 700; font-variant-numeric: tabular-nums; }
    .card-actions { display: flex; align-items: center; gap: 6px; }
    .table-wrap {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow-x: auto;
    }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td { padding: 13px 16px; text-align: left; border-bottom: 1px solid var(--border); }
    th { font-size: 12px; font-weight: 600; color: var(--muted); background: var(--surface-alt); }
    tr:last-child td { border-bottom: 0; }
    .num { text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }
    .empty {
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: 10px;
      padding: 48px 24px;
      text-align: center;
      color: var(--muted);
    }
    .empty h3 { margin: 0 0 6px; color: var(--text); font-size: 16px; }
    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(15, 23, 42, 0.42);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
      z-index: 50;
    }
    .modal-backdrop.open { display: flex; }
    .modal {
      width: 100%;
      max-width: 480px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 24px;
      box-shadow: 0 24px 60px rgba(15, 23, 42, 0.22);
    }
    .modal h2 { margin: 0 0 18px; font-size: 19px; letter-spacing: -0.02em; }
    .field { margin-bottom: 14px; }
    .field label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; }
    .field input, .field select, .field textarea {
      width: 100%;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 14px;
      background: var(--surface);
      outline: none;
    }
    .field input:focus, .field select:focus, .field textarea:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px var(--accent-soft);
    }
    .error-text { color: var(--danger); font-size: 13px; margin: 8px 0 0; min-height: 18px; }
    .modal-actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 18px; }
    .breakdown {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 20px;
      margin-bottom: 24px;
      display: grid;
      gap: 12px;
    }
    .bar-row { display: grid; grid-template-columns: 110px 1fr 70px; align-items: center; gap: 12px; font-size: 13px; }
    .bar-track { height: 8px; background: var(--surface-alt); border-radius: 99px; overflow: hidden; }
    .bar-fill { height: 100%; background: var(--accent); border-radius: 99px; transition: width 220ms ease; }
    .toast {
      position: fixed;
      bottom: 20px;
      right: 20px;
      background: #141821;
      color: #ffffff;
      padding: 10px 16px;
      border-radius: 8px;
      font-size: 13px;
      opacity: 0;
      transform: translateY(8px);
      pointer-events: none;
      transition: opacity 180ms ease, transform 180ms ease;
      z-index: 60;
    }
    .toast.show { opacity: 1; transform: translateY(0); }
    .consent-box { background: var(--surface-alt); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin-bottom: 12px; }
    .consent-row { display: flex; align-items: flex-start; gap: 8px; font-size: 12.5px; color: var(--text); cursor: pointer; margin-bottom: 8px; }
    .consent-row input[type=checkbox] { margin-top: 3px; width: 16px; height: 16px; flex-shrink: 0; }
    .site-footer { background: var(--surface); border-top: 1px solid var(--border); padding: 18px 24px; font-size: 12.5px; color: var(--muted); }
    .footer-inner { max-width: 1180px; margin: 0 auto; display: flex; flex-direction: column; gap: 10px; }
    .footer-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
    .footer-links { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; }
    .cookie-banner { position: fixed; left: 16px; right: 16px; bottom: 16px; max-width: 1120px; margin: 0 auto; background: var(--surface); border: 1px solid #9aa4b2; border-radius: 12px; padding: 14px 18px; box-shadow: 0 16px 40px rgba(15,23,42,0.18); display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; z-index: 70; }
    .cookie-banner[hidden] { display: none; }
    .cookie-copy { display: grid; gap: 2px; font-size: 13px; max-width: 560px; }
    .cookie-copy span { color: var(--muted); font-size: 12.5px; }
    .cookie-actions { display: flex; gap: 8px; flex-wrap: wrap; }
    .notice-list { margin: 12px 0; padding-left: 18px; display: grid; gap: 8px; font-size: 13px; color: var(--text); }
    .disclaimer { font-size: 12px; color: var(--muted); background: var(--surface-alt); border-left: 3px solid var(--accent); padding: 8px 10px; margin: 10px 0 0; }
    @media (max-width: 720px) {
      .metrics { grid-template-columns: 1fr; }
      .nav-links { display: none; }
      .topbar-inner { padding: 0 16px; }
      .container { padding: 24px 16px 48px; }
      .search-input { width: 100%; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { animation-duration: 0.01ms !important; animation-iteration-count: 1 !important; transition-duration: 0.01ms !important; scroll-behavior: auto !important; }
    }
  </style>
</head>
<body>
  <a class="skip-link" href="#main-content">Skip to main content</a>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">${safeTitle}</div>
      <nav class="nav-links" aria-label="Primary">
        <button type="button" class="active" data-view="cards">${safePlural}</button>
        <button type="button" data-view="table">Table View</button>
        <button type="button" data-view="summary">Breakdown</button>
      </nav>
      <button type="button" class="btn-primary" id="open-create">Add ${safeEntity}</button>
    </div>
  </header>

  <main class="container" id="main-content" tabindex="-1">
    <section class="hero">
      <div>
        <h1>${safeTitle}</h1>
        <p>${safeSubtitle}</p>
      </div>
      <button type="button" class="btn-secondary" id="export-csv">Export CSV</button>
    </section>

    <section class="metrics" aria-label="Summary metrics">
      <div class="metric">
        <div class="metric-label">Total ${safePlural.toLowerCase()}</div>
        <div class="metric-value" id="metric-count">0</div>
      </div>
      <div class="metric">
        <div class="metric-label">${safeMetricLabel}</div>
        <div class="metric-value" id="metric-total">0</div>
      </div>
      <div class="metric">
        <div class="metric-label">Active ${safeFilterLabel.toLowerCase()}</div>
        <div class="metric-value" id="metric-filter">All</div>
      </div>
    </section>

    <section class="toolbar" aria-label="Filters">
      <div class="segmented" id="filter-bar"></div>
      <label class="sr-only" for="search-input">Search ${safePlural.toLowerCase()}</label>
      <input type="search" class="search-input" id="search-input" placeholder="Search ${safePlural.toLowerCase()}...">
    </section>

    <section id="content-area"></section>
  </main>

  <footer class="site-footer">
    <div class="footer-inner">
      <div class="footer-top">
        <span><strong>${safeTitle}</strong> · ${safeRegionLabel}</span>
        <span id="consent-status">Consent status: active demo session</span>
      </div>
      <div class="footer-links">${footerButtons.join(" ")}</div>
      <p style="margin:0;color:var(--muted)">${safeDisclaimer}</p>
    </div>
  </footer>

  ${gdprBannerHtml}

  <div class="modal-backdrop" id="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="modal-title">
    <form class="modal" id="item-form">
      <h2 id="modal-title">Add ${safeEntity}</h2>
      <div class="field">
        <label for="f-primary">${safePrimaryLabel}</label>
        <input id="f-primary" required placeholder="${escapeHtml(spec.primaryField.placeholder)}">
      </div>
      <div class="field">
        <label for="f-secondary">${safeSecondaryLabel}</label>
        <input id="f-secondary" type="${spec.secondaryField.type === "number" ? "number" : "text"}" step="any" required placeholder="${escapeHtml(spec.secondaryField.placeholder)}">
      </div>
      <div class="field">
        <label for="f-filter">${safeFilterLabel}</label>
        <select id="f-filter"></select>
      </div>
      <div class="field">
        <label for="f-note">${safeNoteLabel}</label>
        <textarea id="f-note" rows="2" placeholder="${escapeHtml(spec.noteField.placeholder)}"></textarea>
      </div>
      ${dpdpConsentHtml}
      <p class="error-text" id="form-error" role="alert"></p>
      <div class="modal-actions">
        <button type="button" class="btn-secondary" id="close-modal">Cancel</button>
        <button type="submit" class="btn-primary" id="save-btn">Save ${safeEntity}</button>
      </div>
    </form>
  </div>

  <div class="modal-backdrop" id="privacy-backdrop" role="dialog" aria-modal="true" aria-labelledby="privacy-title">
    <div class="modal">
      <h2 id="privacy-title">Privacy Notice</h2>
      <p style="margin:0;color:var(--muted);font-size:13px">Compliance profile: <strong>${safeRegionLabel}</strong></p>
      <ul class="notice-list">
        <li><strong>Purpose:</strong> Display and manage workspace entries inside this sandboxed demo preview.</li>
        <li><strong>Data stored:</strong> Only the fields you enter (title, value, status/category, note) and your consent choice.</li>
        ${dpdpNoticeItems}
        ${gdprNoticeItems}
        ${globalNoticeItems}
      </ul>
      <p class="disclaimer">${safeDisclaimer}</p>
      <div class="modal-actions">
        <button type="button" class="btn-secondary" id="close-privacy">Close</button>
      </div>
    </div>
  </div>

  ${grievanceModalHtml}
  ${cookieModalHtml}

  <div class="toast" id="toast" role="status" aria-live="polite"></div>

  <script>
    (function () {
      const SPEC = ${specJson};
      let items = SPEC.seed.map((row) => ({ ...row }));
      let nextId = items.reduce((m, r) => Math.max(m, Number(r.id) || 0), 0) + 1;
      let activeFilter = "All";
      let searchQuery = "";
      let activeView = "cards";
      let editingId = null;
      let lastFocus = null;
      let consentState = { decided: false, necessary: true, preferences: false, analytics: false, dpdpGranted: false };

      const contentArea = document.getElementById("content-area");
      const privacyBackdrop = document.getElementById("privacy-backdrop");
      const grievanceBackdrop = document.getElementById("grievance-backdrop");
      const cookieBackdrop = document.getElementById("cookie-backdrop");
      const gdprBanner = document.getElementById("gdpr-banner");
      const consentStatus = document.getElementById("consent-status");
      const filterBar = document.getElementById("filter-bar");
      const searchInput = document.getElementById("search-input");
      const metricCount = document.getElementById("metric-count");
      const metricTotal = document.getElementById("metric-total");
      const metricFilter = document.getElementById("metric-filter");
      const modalBackdrop = document.getElementById("modal-backdrop");
      const itemForm = document.getElementById("item-form");
      const modalTitle = document.getElementById("modal-title");
      const formError = document.getElementById("form-error");
      const fPrimary = document.getElementById("f-primary");
      const fSecondary = document.getElementById("f-secondary");
      const fFilter = document.getElementById("f-filter");
      const fNote = document.getElementById("f-note");
      const toast = document.getElementById("toast");

      function showToast(msg) {
        toast.textContent = msg;
        toast.classList.add("show");
        window.clearTimeout(showToast._t);
        showToast._t = window.setTimeout(() => toast.classList.remove("show"), 2200);
      }

      function formatValue(val) {
        const num = Number(val);
        if (!Number.isFinite(num)) return String(val ?? "");
        if (SPEC.kind === "catalog" || SPEC.kind === "expense") {
          return "$" + num.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        }
        return num.toLocaleString("en-US");
      }

      function esc(str) {
        const div = document.createElement("div");
        div.textContent = String(str ?? "");
        return div.innerHTML;
      }

      function getFiltered() {
        return items.filter((item) => {
          const matchesFilter = activeFilter === "All" || String(item[SPEC.filterField.key]) === activeFilter;
          const q = searchQuery.trim().toLowerCase();
          if (!q) return matchesFilter;
          const hay = [
            item[SPEC.primaryField.key],
            item[SPEC.filterField.key],
            item[SPEC.noteField.key]
          ].join(" ").toLowerCase();
          return matchesFilter && hay.includes(q);
        });
      }

      function renderFilters() {
        filterBar.replaceChildren();
        ["All", ...SPEC.filterField.options].forEach((opt) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.textContent = opt;
          btn.className = activeFilter === opt ? "active" : "";
          btn.addEventListener("click", () => {
            activeFilter = opt;
            render();
          });
          filterBar.appendChild(btn);
        });
      }

      function renderMetrics(filtered) {
        metricCount.textContent = String(filtered.length);
        const total = SPEC.kind === "custom"
          ? filtered.length
          : filtered.reduce((sum, item) => sum + (Number(item[SPEC.secondaryField.key]) || 0), 0);
        metricTotal.textContent = SPEC.kind === "custom" ? String(total) : formatValue(total);
        metricFilter.textContent = activeFilter;
      }

      function openModal(item) {
        formError.textContent = "";
        fFilter.replaceChildren();
        SPEC.filterField.options.forEach((opt) => {
          const o = document.createElement("option");
          o.value = opt;
          o.textContent = opt;
          fFilter.appendChild(o);
        });
        if (item) {
          editingId = item.id;
          modalTitle.textContent = "Edit " + SPEC.entitySingular;
          fPrimary.value = String(item[SPEC.primaryField.key] ?? "");
          fSecondary.value = String(item[SPEC.secondaryField.key] ?? "");
          fFilter.value = String(item[SPEC.filterField.key] ?? SPEC.filterField.options[0]);
          fNote.value = String(item[SPEC.noteField.key] ?? "");
        } else {
          editingId = null;
          modalTitle.textContent = "Add " + SPEC.entitySingular;
          fPrimary.value = "";
          fSecondary.value = SPEC.kind === "feedback" ? "1" : "";
          fFilter.value = SPEC.filterField.options[0];
          fNote.value = "";
        }
        const consentBox = document.getElementById("dpdp-consent");
        if (consentBox) consentBox.checked = false;
        fPrimary.setAttribute("aria-invalid", "false");
        lastFocus = document.activeElement;
        modalBackdrop.classList.add("open");
        fPrimary.focus();
      }

      function closeModal() {
        modalBackdrop.classList.remove("open");
        if (lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
      }

      function openDialog(el, focusEl) {
        if (!el) return;
        lastFocus = document.activeElement;
        el.classList.add("open");
        if (focusEl) focusEl.focus();
      }
      function closeDialog(el) {
        if (!el) return;
        el.classList.remove("open");
        if (lastFocus && typeof lastFocus.focus === "function") lastFocus.focus();
      }
      function updateConsentStatus(text) {
        if (consentStatus) consentStatus.textContent = "Consent status: " + text;
      }
      document.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (modalBackdrop.classList.contains("open")) closeModal();
        [privacyBackdrop, grievanceBackdrop, cookieBackdrop].forEach((d) => {
          if (d && d.classList.contains("open")) closeDialog(d);
        });
      });

      function removeItem(id) {
        items = items.filter((it) => it.id !== id);
        render();
        showToast(SPEC.entitySingular + " deleted");
      }

      function upvoteItem(id) {
        const target = items.find((it) => it.id === id);
        if (!target) return;
        target[SPEC.secondaryField.key] = (Number(target[SPEC.secondaryField.key]) || 0) + 1;
        render();
        showToast("Vote recorded");
      }

      function renderCards(filtered) {
        if (!filtered.length) {
          contentArea.innerHTML = '<div class="empty"><h3>No matching ' + esc(SPEC.entityPlural.toLowerCase()) + '</h3><p>Adjust your filters or add a new ' + esc(SPEC.entitySingular.toLowerCase()) + '.</p></div>';
          return;
        }
        const grid = document.createElement("div");
        grid.className = "grid";
        filtered.forEach((item) => {
          const card = document.createElement("article");
          card.className = "card";
          const secondaryText = SPEC.kind === "feedback"
            ? (Number(item[SPEC.secondaryField.key]) || 0) + " votes"
            : SPEC.kind === "reading"
              ? (Number(item[SPEC.secondaryField.key]) || 0) + " pages"
              : SPEC.kind === "task"
                ? (Number(item[SPEC.secondaryField.key]) || 0) + " hrs"
                : SPEC.kind === "custom"
                  ? "Priority " + item[SPEC.secondaryField.key]
                  : formatValue(item[SPEC.secondaryField.key]);

          const top = document.createElement("div");
          const meta = document.createElement("div");
          meta.className = "card-meta";
          meta.textContent = item[SPEC.filterField.key] + (item.date ? " · " + item.date : "");
          const title = document.createElement("h3");
          title.className = "card-title";
          title.textContent = String(item[SPEC.primaryField.key] ?? "");
          const note = document.createElement("p");
          note.className = "card-note";
          note.textContent = String(item[SPEC.noteField.key] ?? "");
          top.append(meta, title, note);

          const footer = document.createElement("div");
          footer.className = "card-footer";
          const num = document.createElement("span");
          num.className = "card-number";
          num.textContent = secondaryText;
          const actions = document.createElement("div");
          actions.className = "card-actions";
          if (SPEC.kind === "feedback") {
            const upBtn = document.createElement("button");
            upBtn.type = "button";
            upBtn.className = "btn-secondary";
            upBtn.textContent = "+1 Vote";
            upBtn.addEventListener("click", () => upvoteItem(item.id));
            actions.appendChild(upBtn);
          }
          const editBtn = document.createElement("button");
          editBtn.type = "button";
          editBtn.className = "btn-secondary";
          editBtn.textContent = "Edit";
          editBtn.addEventListener("click", () => openModal(item));
          const delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "btn-danger";
          delBtn.textContent = "Delete";
          delBtn.addEventListener("click", () => removeItem(item.id));
          actions.append(editBtn, delBtn);
          footer.append(num, actions);
          card.append(top, footer);
          grid.appendChild(card);
        });
        contentArea.replaceChildren(grid);
      }

      function renderTable(filtered) {
        if (!filtered.length) {
          renderCards(filtered);
          return;
        }
        const wrap = document.createElement("div");
        wrap.className = "table-wrap";
        const table = document.createElement("table");
        table.innerHTML = "<thead><tr><th>" + esc(SPEC.primaryField.label) + "</th><th>" + esc(SPEC.filterField.label) + "</th><th>" + esc(SPEC.noteField.label) + "</th><th class='num'>" + esc(SPEC.secondaryField.label) + "</th><th style='text-align:right'>Actions</th></tr></thead>";
        const tbody = document.createElement("tbody");
        filtered.forEach((item) => {
          const tr = document.createElement("tr");
          const c1 = document.createElement("td");
          c1.textContent = String(item[SPEC.primaryField.key] ?? "");
          const c2 = document.createElement("td");
          c2.textContent = String(item[SPEC.filterField.key] ?? "");
          const c3 = document.createElement("td");
          c3.textContent = String(item[SPEC.noteField.key] ?? "");
          c3.style.color = "var(--muted)";
          const c4 = document.createElement("td");
          c4.className = "num";
          c4.textContent = formatValue(item[SPEC.secondaryField.key]);
          const c5 = document.createElement("td");
          c5.style.textAlign = "right";
          const eBtn = document.createElement("button");
          eBtn.type = "button";
          eBtn.className = "btn-secondary";
          eBtn.textContent = "Edit";
          eBtn.style.marginRight = "6px";
          eBtn.addEventListener("click", () => openModal(item));
          const dBtn = document.createElement("button");
          dBtn.type = "button";
          dBtn.className = "btn-danger";
          dBtn.textContent = "Delete";
          dBtn.addEventListener("click", () => removeItem(item.id));
          c5.append(eBtn, dBtn);
          tr.append(c1, c2, c3, c4, c5);
          tbody.appendChild(tr);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        contentArea.replaceChildren(wrap);
      }

      function renderBreakdown(filtered) {
        const box = document.createElement("div");
        box.className = "breakdown";
        const totals = new Map();
        SPEC.filterField.options.forEach((opt) => totals.set(opt, 0));
        filtered.forEach((item) => {
          const key = String(item[SPEC.filterField.key]);
          const val = SPEC.kind === "custom" ? 1 : (Number(item[SPEC.secondaryField.key]) || 0);
          totals.set(key, (totals.get(key) || 0) + val);
        });
        const max = Math.max(1, ...totals.values());
        totals.forEach((val, key) => {
          const row = document.createElement("div");
          row.className = "bar-row";
          const label = document.createElement("span");
          label.textContent = key;
          const track = document.createElement("div");
          track.className = "bar-track";
          const fill = document.createElement("div");
          fill.className = "bar-fill";
          fill.style.width = Math.round((val / max) * 100) + "%";
          track.appendChild(fill);
          const num = document.createElement("span");
          num.className = "num";
          num.textContent = SPEC.kind === "catalog" || SPEC.kind === "expense" ? formatValue(val) : String(val);
          row.append(label, track, num);
          box.appendChild(row);
        });
        contentArea.replaceChildren(box);
      }

      function render() {
        const filtered = getFiltered();
        renderFilters();
        renderMetrics(filtered);
        if (activeView === "table") renderTable(filtered);
        else if (activeView === "summary") renderBreakdown(filtered);
        else renderCards(filtered);
      }

      document.getElementById("open-create").addEventListener("click", () => openModal(null));
      document.getElementById("close-modal").addEventListener("click", closeModal);
      modalBackdrop.addEventListener("click", (e) => {
        if (e.target === modalBackdrop) closeModal();
      });
      searchInput.addEventListener("input", (e) => {
        searchQuery = e.target.value;
        render();
      });
      document.querySelectorAll(".nav-links button").forEach((btn) => {
        btn.addEventListener("click", () => {
          activeView = btn.dataset.view;
          document.querySelectorAll(".nav-links button").forEach((b) => b.classList.toggle("active", b === btn));
          render();
        });
      });
      itemForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const primaryVal = fPrimary.value.trim();
        const secondaryVal = fSecondary.value.trim();
        if (primaryVal.length < 2) {
          fPrimary.setAttribute("aria-invalid", "true");
          formError.textContent = SPEC.primaryField.label + " must be at least 2 characters.";
          fPrimary.focus();
          return;
        }
        const numericVal = Number(secondaryVal);
        if (SPEC.secondaryField.type === "number" && (!Number.isFinite(numericVal) || numericVal < 0)) {
          formError.textContent = SPEC.secondaryField.label + " must be a non-negative number.";
          return;
        }
        const consentBox = document.getElementById("dpdp-consent");
        if (consentBox && !consentBox.checked) {
          formError.textContent = "Please confirm explicit consent before saving (DPDP Act 2023).";
          consentBox.focus();
          return;
        }
        if (consentBox && consentBox.checked) {
          consentState.dpdpGranted = true;
          updateConsentStatus("explicit DPDP consent recorded");
        }
        fPrimary.setAttribute("aria-invalid", "false");
        const payload = {
          [SPEC.primaryField.key]: primaryVal,
          [SPEC.secondaryField.key]: SPEC.secondaryField.type === "number" ? numericVal : secondaryVal,
          [SPEC.filterField.key]: fFilter.value,
          [SPEC.noteField.key]: fNote.value.trim(),
        };
        if (editingId !== null) {
          items = items.map((it) => (it.id === editingId ? { ...it, ...payload } : it));
          showToast(SPEC.entitySingular + " updated");
        } else {
          items.unshift({ id: nextId++, ...payload });
          showToast(SPEC.entitySingular + " created");
        }
        closeModal();
        render();
      });
      document.getElementById("export-csv").addEventListener("click", () => {
        const headers = [SPEC.primaryField.key, SPEC.secondaryField.key, SPEC.filterField.key, SPEC.noteField.key];
        const rows = [headers.join(",")];
        getFiltered().forEach((item) => {
          rows.push(headers.map((h) => '"' + String(item[h] ?? "").replace(/"/g, '""') + '"').join(","));
        });
        const blob = new Blob([rows.join("\\n")], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = SPEC.title.toLowerCase().replace(/[^a-z0-9]+/g, "-") + ".csv";
        a.click();
        URL.revokeObjectURL(url);
        showToast("CSV downloaded");
      });

      const openPrivacyFooter = document.getElementById("open-privacy-footer");
      if (openPrivacyFooter) openPrivacyFooter.addEventListener("click", () => openDialog(privacyBackdrop, document.getElementById("close-privacy")));
      const openPrivacyInline = document.getElementById("open-privacy-inline");
      if (openPrivacyInline) openPrivacyInline.addEventListener("click", () => openDialog(privacyBackdrop, document.getElementById("close-privacy")));
      const closePrivacyBtn = document.getElementById("close-privacy");
      if (closePrivacyBtn) closePrivacyBtn.addEventListener("click", () => closeDialog(privacyBackdrop));

      const withdrawBtn = document.getElementById("withdraw-consent-btn");
      if (withdrawBtn) {
        withdrawBtn.addEventListener("click", () => {
          consentState.dpdpGranted = false;
          consentState.preferences = false;
          consentState.analytics = false;
          updateConsentStatus("consent withdrawn");
          showToast("Consent withdrawn");
        });
      }
      const openGrievanceBtn = document.getElementById("open-grievance-btn");
      if (openGrievanceBtn) openGrievanceBtn.addEventListener("click", () => openDialog(grievanceBackdrop, document.getElementById("g-email")));
      const closeGrievanceBtn = document.getElementById("close-grievance");
      if (closeGrievanceBtn) closeGrievanceBtn.addEventListener("click", () => closeDialog(grievanceBackdrop));
      const grievanceForm = document.getElementById("grievance-form");
      if (grievanceForm) {
        grievanceForm.addEventListener("submit", (e) => {
          e.preventDefault();
          closeDialog(grievanceBackdrop);
          grievanceForm.reset();
          showToast("Grievance logged locally (grievance@example.com in production)");
        });
      }

      function applyGdpr(prefs, analytics, label) {
        consentState = { ...consentState, decided: true, preferences: prefs, analytics };
        if (gdprBanner) gdprBanner.hidden = true;
        const ckP = document.getElementById("ck-prefs");
        const ckA = document.getElementById("ck-analytics");
        if (ckP) ckP.checked = prefs;
        if (ckA) ckA.checked = analytics;
        updateConsentStatus(label);
        showToast("Saved: " + label);
      }
      const gAccept = document.getElementById("gdpr-accept");
      if (gAccept) gAccept.addEventListener("click", () => applyGdpr(true, true, "all categories accepted"));
      const gReject = document.getElementById("gdpr-reject");
      if (gReject) gReject.addEventListener("click", () => applyGdpr(false, false, "essential only"));
      const gManage = document.getElementById("gdpr-manage");
      if (gManage) gManage.addEventListener("click", () => openDialog(cookieBackdrop, document.getElementById("ck-prefs")));
      const openCookieBtn = document.getElementById("open-cookie-btn");
      if (openCookieBtn) openCookieBtn.addEventListener("click", () => openDialog(cookieBackdrop, document.getElementById("ck-prefs")));
      const ckRejectAll = document.getElementById("cookie-reject-all");
      if (ckRejectAll) ckRejectAll.addEventListener("click", () => { applyGdpr(false, false, "essential only"); closeDialog(cookieBackdrop); });
      const ckAcceptAll = document.getElementById("cookie-accept-all");
      if (ckAcceptAll) ckAcceptAll.addEventListener("click", () => { applyGdpr(true, true, "all categories accepted"); closeDialog(cookieBackdrop); });
      const ckSave = document.getElementById("cookie-save");
      if (ckSave) {
        ckSave.addEventListener("click", () => {
          const p = Boolean(document.getElementById("ck-prefs").checked);
          const a = Boolean(document.getElementById("ck-analytics").checked);
          applyGdpr(p, a, p || a ? "custom preferences saved" : "essential only");
          closeDialog(cookieBackdrop);
        });
      }

      const exportDataBtn = document.getElementById("export-data-btn");
      if (exportDataBtn) {
        exportDataBtn.addEventListener("click", () => {
          const payload = JSON.stringify({ exported_at: new Date().toISOString(), region: SPEC.region, consent: consentState, records: items }, null, 2);
          const blob = new Blob([payload], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "my-data-export.json";
          a.click();
          URL.revokeObjectURL(url);
          showToast("Data exported as JSON");
        });
      }
      const eraseDataBtn = document.getElementById("erase-data-btn");
      if (eraseDataBtn) {
        eraseDataBtn.addEventListener("click", () => {
          items = [];
          consentState = { decided: false, necessary: true, preferences: false, analytics: false, dpdpGranted: false };
          updateConsentStatus("all data erased and consent revoked");
          if (gdprBanner) gdprBanner.hidden = false;
          render();
          showToast("All workspace data erased");
        });
      }

      render();
    })();
  </script>
</body>
</html>
`;
}

export function buildCandidateBundle(
  prompt: string,
  contract?: ArchitectureContract,
  complianceProfile?: ComplianceProfile | null
): CodeBundle {
  const spec = buildDomainSpec(prompt);
  const region = normalizeRegion(complianceProfile);
  const hasDpdp = region === "india" || region === "both";
  const hasGdpr = region === "europe" || region === "both";
  const hasPrivacy = hasDpdp || hasGdpr;

  const entityName = toPascal(spec.entitySingular);
  const tableName = toSnake(spec.entityPlural);
  const primaryCol = toSnake(spec.primaryField.key);
  const secondaryCol = toSnake(spec.secondaryField.key);
  const filterCol = toSnake(spec.filterField.key);
  const noteCol = toSnake(spec.noteField.key);
  const displayTitle = contract?.title || spec.title;
  const displaySummary = contract?.summary || spec.subtitle;

  const packageJson = JSON.stringify(
    {
      name: tableName.replace(/_/g, "-"),
      private: true,
      version: "0.1.0",
      type: "module",
      scripts: {
        dev: "vite --host 0.0.0.0 --port 5173",
        build: "vite build",
        preview: "vite preview",
      },
      dependencies: {
        vue: "^3.5.13",
      },
      devDependencies: {
        "@vitejs/plugin-vue": "^5.2.1",
        vite: "^6.0.7",
      },
    },
    null,
    2
  );

  const indexHtml = `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>${displayTitle}</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
`;

  const viteConfig = `import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": process.env.VITE_API_PROXY || "http://127.0.0.1:8000",
    },
  },
});
`;

  const mainJs = `import { createApp } from "vue";
import App from "./App.vue";

createApp(App).mount("#app");
`;

  const appVue = `<script setup>
import { computed, onMounted, reactive, ref } from "vue";

const API_BASE = "/api${spec.resourcePath}";
const FILTERS = ${JSON.stringify(spec.filterField.options)};

const items = ref([]);
const loading = ref(false);
const error = ref("");
const activeFilter = ref("All");
const searchQuery = ref("");
const formError = ref("");
const editingId = ref(null);

const form = reactive({
  ${primaryCol}: "",
  ${secondaryCol}: 0,
  ${filterCol}: FILTERS[0],
  ${noteCol}: "",
});

const filteredItems = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();
  return items.value.filter((item) => {
    const matchesFilter = activeFilter.value === "All" || item.${filterCol} === activeFilter.value;
    const matchesSearch = !q || String(item.${primaryCol}).toLowerCase().includes(q) || String(item.${noteCol} || "").toLowerCase().includes(q);
    return matchesFilter && matchesSearch;
  });
});

async function fetchItems() {
  loading.value = true;
  error.value = "";
  try {
    const res = await fetch(API_BASE);
    if (!res.ok) throw new Error(\`Request failed (\${res.status})\`);
    items.value = await res.json();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "Failed to load records.";
  } finally {
    loading.value = false;
  }
}

async function submitForm() {
  formError.value = "";
  if (String(form.${primaryCol}).trim().length < 2) {
    formError.value = "Please enter at least 2 characters.";
    return;
  }
  const method = editingId.value ? "PUT" : "POST";
  const url = editingId.value ? \`\${API_BASE}/\${editingId.value}\` : API_BASE;
  const res = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...form }),
  });
  if (!res.ok) {
    formError.value = "Validation failed. Please review your fields.";
    return;
  }
  editingId.value = null;
  form.${primaryCol} = "";
  form.${secondaryCol} = 0;
  form.${noteCol} = "";
  await fetchItems();
}

async function deleteItem(id) {
  await fetch(\`\${API_BASE}/\${id}\`, { method: "DELETE" });
  await fetchItems();
}

onMounted(fetchItems);
</script>

<template>
  <div class="shell">
    <a class="skip-link" href="#main-content">Skip to main content</a>
    <header class="header">
      <div>
        <h1>${displayTitle}</h1>
        <p>${displaySummary}</p>
      </div>
    </header>

    <main id="main-content" tabindex="-1">
      <section class="controls">
        <div class="filters" role="group" aria-label="Filter by ${spec.filterField.label}">
          <button
            v-for="opt in ['All', ...FILTERS]"
            :key="opt"
            type="button"
            :aria-pressed="activeFilter === opt"
            :class="{ active: activeFilter === opt }"
            @click="activeFilter = opt"
          >
            {{ opt }}
          </button>
        </div>
        <label class="sr-only" for="vue-search">Search records</label>
        <input id="vue-search" v-model="searchQuery" type="search" placeholder="Search..." />
      </section>

      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p v-else-if="loading" class="muted" role="status" aria-live="polite">Loading records...</p>
      <p v-else-if="!filteredItems.length" class="muted" role="status" aria-live="polite">No records match the current filter.</p>

      <section v-else class="grid" aria-label="${spec.entityPlural}">
        <article v-for="item in filteredItems" :key="item.id" class="card">
          <div class="meta">{{ item.${filterCol} }}</div>
          <h2>{{ item.${primaryCol} }}</h2>
          <p>{{ item.${noteCol} }}</p>
          <div class="footer">
            <strong>{{ item.${secondaryCol} }}</strong>
            <button type="button" class="danger" @click="deleteItem(item.id)">Delete</button>
          </div>
        </article>
      </section>

      <form class="form" @submit.prevent="submitForm">
        <h3>{{ editingId ? "Edit" : "Add" }} ${spec.entitySingular}</h3>
        <label class="field">
          <span>${spec.primaryField.label}</span>
          <input v-model="form.${primaryCol}" required placeholder="${spec.primaryField.placeholder}" />
        </label>
        <label class="field">
          <span>${spec.secondaryField.label}</span>
          <input v-model.number="form.${secondaryCol}" type="number" step="any" min="0" required />
        </label>
        <label class="field">
          <span>${spec.filterField.label}</span>
          <select v-model="form.${filterCol}">
            <option v-for="opt in FILTERS" :key="opt" :value="opt">{{ opt }}</option>
          </select>
        </label>
        <label class="field">
          <span>${spec.noteField.label}</span>
          <textarea v-model="form.${noteCol}" rows="2" placeholder="${spec.noteField.placeholder}"></textarea>
        </label>
        <p v-if="formError" class="error" role="alert">{{ formError }}</p>
        <button type="submit">Save ${spec.entitySingular}</button>
      </form>
    </main>

    <footer class="site-footer">
      <p class="muted">${regionLabel(region)} · ${DISCLAIMER}</p>
    </footer>
  </div>
</template>

<style scoped>
.shell { max-width: 1120px; margin: 0 auto; padding: 32px 24px; font-family: system-ui, sans-serif; color: ${spec.theme.text}; }
.skip-link { position: absolute; left: -9999px; top: 0; background: ${spec.theme.accent}; color: #fff; padding: 8px 12px; border-radius: 6px; }
.skip-link:focus { left: 16px; top: 16px; z-index: 20; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0,0,0,0); }
:focus-visible { outline: 3px solid ${spec.theme.accent}; outline-offset: 2px; }
.header h1 { margin: 0 0 8px; font-size: 32px; }
.header p { margin: 0 0 24px; color: ${spec.theme.muted}; }
.controls { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
.filters { display: flex; gap: 6px; flex-wrap: wrap; }
.filters button { padding: 7px 12px; border: 1px solid ${spec.theme.border}; background: ${spec.theme.surface}; border-radius: 6px; cursor: pointer; }
.filters button.active { background: ${spec.theme.accent}; color: ${spec.theme.accentText}; border-color: ${spec.theme.accent}; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; margin-bottom: 28px; }
.card { border: 1px solid ${spec.theme.border}; border-radius: 10px; padding: 18px; background: ${spec.theme.surface}; }
.meta { font-size: 12px; color: ${spec.theme.muted}; }
.footer { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; }
.form { display: grid; gap: 10px; max-width: 480px; border: 1px solid ${spec.theme.border}; border-radius: 10px; padding: 18px; background: ${spec.theme.surface}; }
.field { display: grid; gap: 4px; font-size: 12.5px; font-weight: 600; }
.form input, .form select, .form textarea { padding: 9px 11px; border: 1px solid ${spec.theme.border}; border-radius: 6px; }
.form button { background: ${spec.theme.accent}; color: ${spec.theme.accentText}; border: 0; border-radius: 6px; padding: 10px 14px; font-weight: 600; cursor: pointer; }
.danger { color: #b42318; background: none; border: 0; cursor: pointer; font-weight: 600; }
.error { color: #b42318; font-size: 13px; }
.muted { color: ${spec.theme.muted}; }
.site-footer { margin-top: 32px; padding-top: 16px; border-top: 1px solid ${spec.theme.border}; }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}
</style>
`;

  const backendRequirements = [
    "fastapi>=0.115,<1",
    "uvicorn>=0.30,<1",
    "pydantic>=2.8,<3",
    "sqlalchemy>=2.0,<3",
    "alembic>=1.13,<2",
    "psycopg[binary]>=3.2,<4",
    "pytest>=8,<9",
    "httpx>=0.27,<1",
    "",
  ].join("\n");

  const backendSchemas = `from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

AllowedFilter = Literal[${spec.filterField.options.map((o) => `"${o}"`).join(", ")}]


class ${entityName}Base(BaseModel):
    ${primaryCol}: str = Field(min_length=2, max_length=140)
    ${secondaryCol}: float = Field(ge=0)
    ${filterCol}: AllowedFilter
    ${noteCol}: str = Field(default="", max_length=500)


class ${entityName}Create(${entityName}Base):
    pass


class ${entityName}Update(${entityName}Base):
    pass


class ${entityName}Out(${entityName}Base):
    model_config = ConfigDict(from_attributes=True)
    id: int
${
  hasPrivacy
    ? `

class ConsentInput(BaseModel):
    subject_id: str = Field(default="demo-user", min_length=1, max_length=120)
    purpose: str = Field(default="workspace_storage", min_length=2, max_length=120)
    granted: bool
    notice_version: str = Field(default="1.0", min_length=1, max_length=32)


class ConsentWithdrawInput(BaseModel):
    subject_id: str = Field(default="demo-user", min_length=1, max_length=120)
    purpose: str = Field(default="workspace_storage", min_length=2, max_length=120)
`
    : ""
}`;

  const backendMain = `from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Boolean, Column, Float, Integer, String, create_engine, delete, select
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.schemas import ${entityName}Create, ${entityName}Out, ${entityName}Update${
    hasPrivacy ? ", ConsentInput, ConsentWithdrawInput" : ""
  }

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/${tableName}",
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class ${entityName}Row(Base):
    __tablename__ = "${tableName}"

    id = Column(Integer, primary_key=True, index=True)
    ${primaryCol} = Column(String(140), nullable=False)
    ${secondaryCol} = Column(Float, nullable=False, default=0.0)
    ${filterCol} = Column(String(60), nullable=False, index=True)
    ${noteCol} = Column(String(500), nullable=False, default="")


class ConsentRecordRow(Base):
    __tablename__ = "consent_records"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(String(120), nullable=False, index=True)
    region = Column(String(32), nullable=False, default="${region}")
    purpose = Column(String(120), nullable=False)
    granted = Column(Boolean, nullable=False, default=False)
    notice_version = Column(String(32), nullable=False, default="1.0")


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


app = FastAPI(title="${displayTitle} API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api${spec.resourcePath}", response_model=list[${entityName}Out])
def list_items(
    ${filterCol}: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(${entityName}Row).order_by(${entityName}Row.id.desc())
    if ${filterCol} and ${filterCol} != "All":
        stmt = stmt.where(${entityName}Row.${filterCol} == ${filterCol})
    return list(db.scalars(stmt).all())


@app.post("/api${spec.resourcePath}", response_model=${entityName}Out, status_code=201)
def create_item(payload: ${entityName}Create, db: Session = Depends(get_db)):
    row = ${entityName}Row(**payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@app.put("/api${spec.resourcePath}/{item_id}", response_model=${entityName}Out)
def update_item(item_id: int, payload: ${entityName}Update, db: Session = Depends(get_db)):
    row = db.get(${entityName}Row, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="${entityName} not found")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row


@app.delete("/api${spec.resourcePath}/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    row = db.get(${entityName}Row, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="${entityName} not found")
    db.delete(row)
    db.commit()
${
  hasPrivacy
    ? `

@app.get("/api/privacy/notice")
def privacy_notice() -> dict[str, object]:
    return {
        "region": "${region}",
        "notice_version": "1.0",
        "disclaimer": "${DISCLAIMER}",
        "contacts": {
            "grievance_officer": "grievance@example.com",
            "dpo": "dpo@example.com",
        },
        "retention": "90 days (demo policy — customize before production)",
    }


@app.post("/api/privacy/consent", status_code=201)
def record_consent(payload: ConsentInput, db: Session = Depends(get_db)) -> dict[str, object]:
    row = ConsentRecordRow(
        subject_id=payload.subject_id,
        region="${region}",
        purpose=payload.purpose,
        granted=payload.granted,
        notice_version=payload.notice_version,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "granted": row.granted, "purpose": row.purpose}


@app.post("/api/privacy/consent/withdraw")
def withdraw_consent(payload: ConsentWithdrawInput, db: Session = Depends(get_db)) -> dict[str, object]:
    row = ConsentRecordRow(
        subject_id=payload.subject_id,
        region="${region}",
        purpose=payload.purpose,
        granted=False,
        notice_version="1.0",
    )
    db.add(row)
    db.commit()
    return {"subject_id": payload.subject_id, "purpose": payload.purpose, "granted": False}


@app.get("/api/privacy/export")
def export_privacy_data(db: Session = Depends(get_db)) -> dict[str, object]:
    records = [
        {
            "id": r.id,
            "${primaryCol}": r.${primaryCol},
            "${secondaryCol}": r.${secondaryCol},
            "${filterCol}": r.${filterCol},
            "${noteCol}": r.${noteCol},
        }
        for r in db.scalars(select(${entityName}Row).order_by(${entityName}Row.id.desc())).all()
    ]
    consents = [
        {"id": c.id, "subject_id": c.subject_id, "purpose": c.purpose, "granted": c.granted}
        for c in db.scalars(select(ConsentRecordRow).order_by(ConsentRecordRow.id.desc())).all()
    ]
    return {"region": "${region}", "records": records, "consents": consents}


@app.delete("/api/privacy/erase")
def erase_privacy_data(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(delete(${entityName}Row))
    db.execute(delete(ConsentRecordRow))
    db.commit()
    return {"status": "erased"}
`
    : ""
}`;

  const migrationsReadme = `# PostgreSQL Schema & Migrations

Create the database and table using Alembic or the reference DDL below:

\`\`\`sql
CREATE TABLE IF NOT EXISTS ${tableName} (
  id SERIAL PRIMARY KEY,
  ${primaryCol} VARCHAR(140) NOT NULL,
  ${secondaryCol} DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK (${secondaryCol} >= 0),
  ${filterCol} VARCHAR(60) NOT NULL,
  ${noteCol} VARCHAR(500) NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_${tableName}_${filterCol} ON ${tableName}(${filterCol});
\`\`\`

Configure \`DATABASE_URL\` in your environment (never commit real credentials):

\`\`\`env
DATABASE_URL=postgresql+psycopg://postgres:<password>@localhost:5432/${tableName}
\`\`\`
`;

  const seedLines = spec.seed
    .map(
      (row) =>
        `    {${JSON.stringify(primaryCol)}: ${JSON.stringify(String(row[spec.primaryField.key] ?? ""))}, ` +
        `${JSON.stringify(secondaryCol)}: ${Number(row[spec.secondaryField.key]) || 0}, ` +
        `${JSON.stringify(filterCol)}: ${JSON.stringify(String(row[spec.filterField.key] ?? spec.filterField.options[0]))}, ` +
        `${JSON.stringify(noteCol)}: ${JSON.stringify(String(row[spec.noteField.key] ?? ""))}},`
    )
    .join("\n");

  const seedPy = `from __future__ import annotations

from sqlalchemy import select
from app.main import Base, SessionLocal, engine, ${entityName}Row

SEED_ITEMS = [
${seedLines}
]


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        existing = db.scalars(select(${entityName}Row).limit(1)).first()
        if existing is not None:
            print("Database already seeded.")
            return
        for item in SEED_ITEMS:
            db.add(${entityName}Row(**item))
        db.commit()
        print(f"Inserted {len(SEED_ITEMS)} seed records.")


if __name__ == "__main__":
    seed()
`;

  const testApiPy = `from __future__ import annotations

from fastapi.testclient import TestClient
from app.main import app


def test_healthz() -> None:
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_rejects_invalid_payload() -> None:
    client = TestClient(app)
    response = client.post(
        "/api${spec.resourcePath}",
        json={"${primaryCol}": "x", "${secondaryCol}": -5, "${filterCol}": "InvalidOption"},
    )
    assert response.status_code == 422
`;

  const readme = `# ${displayTitle}

${displaySummary}

## Generated Stack
- **Frontend**: Vue.js 3 + Vite (\`frontend/\`)
- **Live Preview**: Zero-build interactive preview (\`frontend/preview.html\`)
- **Backend**: FastAPI + Pydantic v2 + SQLAlchemy (\`backend/\`)
- **Database**: PostgreSQL (\`backend/migrations/README.md\`)
- **Compliance & Accessibility**: ${regionLabel(region)}

## Quick Start (Local)
1. Start PostgreSQL and export \`DATABASE_URL\`.
2. Backend:
   \`\`\`bash
   cd backend
   python -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   python seed.py
   uvicorn app.main:app --reload --port 8000
   \`\`\`
3. Frontend:
   \`\`\`bash
   cd frontend
   npm install
   npm run dev
   \`\`\`

> ${DISCLAIMER}
> Note: This bundle passed static verification only. Run it inside an isolated container with Playwright/pytest before deploying to production.
`;

  return {
    summary: `Generated ${displayTitle} (${spec.kind}, ${regionLabel(region)}) Vue.js + FastAPI + PostgreSQL candidate with interactive preview.html.`,
    files: [
      { path: "frontend/package.json", operation: "upsert", content: packageJson },
      { path: "frontend/index.html", operation: "upsert", content: indexHtml },
      { path: "frontend/vite.config.js", operation: "upsert", content: viteConfig },
      { path: "frontend/src/main.js", operation: "upsert", content: mainJs },
      { path: "frontend/src/App.vue", operation: "upsert", content: appVue },
      { path: "frontend/preview.html", operation: "upsert", content: generatePreviewHtml(spec, complianceProfile) },
      { path: "backend/requirements.txt", operation: "upsert", content: backendRequirements },
      { path: "backend/app/main.py", operation: "upsert", content: backendMain },
      { path: "backend/app/schemas.py", operation: "upsert", content: backendSchemas },
      { path: "backend/migrations/README.md", operation: "upsert", content: migrationsReadme },
      { path: "backend/seed.py", operation: "upsert", content: seedPy },
      { path: "backend/tests/test_api.py", operation: "upsert", content: testApiPy },
      { path: "README.md", operation: "upsert", content: readme },
    ],
  };
}
