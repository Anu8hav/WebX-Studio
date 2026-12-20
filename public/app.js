"use strict";

(() => {
  const TERMINAL_STATES = new Set(["approved", "rejected", "failed", "cancelled"]);
  const STARTERS = [
    { label: "Product Catalog", prompt: "Build a product catalog where users can create products with a required name and price, then filter products by category." },
    { label: "Task Tracker", prompt: "Build a task list where users can create tasks with a required title and completion state, then filter by completion." },
    { label: "Expense Tracker", prompt: "Build an expense tracker where users can create expenses with a required amount and category, then filter by category." },
    { label: "Feedback Board", prompt: "Build a feedback board where users can create feedback with a required message and status, then filter by status." },
    { label: "Reading List", prompt: "Build a reading list where users can create entries with a required title and author, then filter by reading status." },
  ];

  let activeRunId = null;
  let runActive = false;
  let activeFiles = [];
  let selectedFilePath = null;
  let activePreviewHtml = "";
  let clockTimer = null;
  let startedAt = 0;
  let eventCount = 0;
  let streamController = null;
  let docsCache = [];
  let activeDocSlug = null;

  // Elements
  const runForm = document.getElementById("run-form");
  const promptInput = document.getElementById("prompt-input");
  const regionSelect = document.getElementById("region-select");
  const runBtn = document.getElementById("run-btn");
  const cancelBtn = document.getElementById("cancel-btn");
  const topExportBtn = document.getElementById("top-export-btn");
  const modelModeLabel = document.getElementById("model-mode-label");
  const keyConfig = document.getElementById("key-config");
  const apiKeyInput = document.getElementById("api-key-input");
  const starterRow = document.getElementById("starter-row");
  const runStatusText = document.getElementById("run-status-text");
  const runClock = document.getElementById("run-clock");
  const runIdLabel = document.getElementById("run-id-label");
  const eventCountEl = document.getElementById("event-count");
  const activityList = document.getElementById("activity-list");
  const planGate = document.getElementById("plan-gate");
  const planQuestionsWrap = document.getElementById("plan-questions-wrap");
  const planQuestionsList = document.getElementById("plan-questions-list");
  const planFeedbackInput = document.getElementById("plan-feedback-input");
  const reviewGate = document.getElementById("review-gate");
  const reviewSummary = document.getElementById("review-summary");
  const reviewFeedbackInput = document.getElementById("review-feedback-input");
  let selectedVisualStyle = "Clean Light SaaS";
  const previewEmpty = document.getElementById("preview-empty");
  const previewFrameWrap = document.getElementById("preview-frame-wrap");
  const previewIframe = document.getElementById("preview-iframe");
  const previewStage = document.getElementById("preview-stage");
  const previewControls = document.getElementById("preview-controls");
  const codeControls = document.getElementById("code-controls");
  const reloadPreviewBtn = document.getElementById("reload-preview-btn");
  const downloadPreviewBtn = document.getElementById("download-preview-btn");
  const fullscreenPreviewBtn = document.getElementById("fullscreen-preview-btn");
  const copyFileBtn = document.getElementById("copy-file-btn");
  const fileCountLabel = document.getElementById("file-count-label");
  const fileTree = document.getElementById("file-tree");
  const activeFilePathEl = document.getElementById("active-file-path");
  const activeFileMetaEl = document.getElementById("active-file-meta");
  const codePre = document.getElementById("code-pre");
  const planScroll = document.getElementById("plan-scroll");
  const toast = document.getElementById("toast");

  function showToast(msg) {
    toast.textContent = msg;
    toast.classList.add("show");
    window.clearTimeout(showToast._timer);
    showToast._timer = window.setTimeout(() => toast.classList.remove("show"), 2200);
  }

  function makeIdempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return "ui-" + Date.now() + "-" + Math.random().toString(16).slice(2);
  }

  function buildHeaders(hasJson) {
    const headers = {};
    const key = apiKeyInput.value.trim();
    if (key) headers["X-API-Key"] = key;
    if (hasJson) headers["Content-Type"] = "application/json";
    return headers;
  }

  async function apiJson(url, options) {
    const res = await fetch(url, {
      ...options,
      headers: {
        ...buildHeaders(Boolean(options && options.body)),
        ...((options && options.headers) || {}),
      },
    });
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      throw new Error(text || "Unreadable server response");
    }
    if (!res.ok) {
      throw new Error(data.detail || "HTTP " + res.status);
    }
    return data;
  }

  // Navigation
  function switchRoute(route) {
    document.querySelectorAll(".nav-link").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.route === route);
    });
    document.querySelectorAll(".view").forEach((view) => {
      const isMatch = view.id === "view-" + route;
      view.hidden = !isMatch;
      view.classList.toggle("active", isMatch);
    });
    if (route === "agents") loadAgentsView();
    if (route === "benchmark") loadBenchmarkView();
    if (route === "docs") loadDocsView();
  }

  function switchTab(tab) {
    document.querySelectorAll('[data-tab]').forEach((btn) => {
      const active = btn.dataset.tab === tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    document.getElementById("tab-preview").hidden = tab !== "preview";
    document.getElementById("tab-code").hidden = tab !== "code";
    document.getElementById("tab-plan").hidden = tab !== "plan";
    previewControls.hidden = tab !== "preview";
    codeControls.hidden = tab !== "code";
  }

  function setStatus(label, kind) {
    runStatusText.textContent = label;
    runStatusText.className = kind ? "status-" + kind : "";
  }

  function setAgent(id, stateLabel) {
    const row = document.querySelector('.agent-row[data-agent="' + id + '"]');
    if (!row) return;
    row.classList.remove("working", "waiting", "done", "skipped");
    if (stateLabel === "Working") row.classList.add("working");
    if (stateLabel === "Waiting") row.classList.add("waiting");
    if (stateLabel === "Done") row.classList.add("done");
    if (stateLabel === "Skipped") row.classList.add("skipped");
    row.querySelector(".agent-state").textContent = stateLabel;
  }

  function resetAgents() {
    document.querySelectorAll(".agent-row").forEach((row) => {
      row.classList.remove("working", "waiting", "done", "skipped");
      row.querySelector(".agent-state").textContent = "Queued";
    });
  }

  function addActivity(event) {
    const empty = activityList.querySelector(".activity-empty");
    if (empty) empty.remove();
    const li = document.createElement("li");
    li.className = "activity-item";
    const msg = document.createElement("p");
    msg.className = "activity-msg";
    msg.textContent = event.message || (event.stage + " · " + event.state);
    const time = document.createElement("time");
    time.className = "activity-time";
    const d = event.timestamp ? new Date(event.timestamp) : new Date();
    time.textContent = Number.isNaN(d.getTime())
      ? ""
      : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    li.append(msg, time);
    activityList.prepend(li);
    eventCount += 1;
    eventCountEl.textContent = eventCount + (eventCount === 1 ? " event" : " events");
  }

  function updateAgentFromEvent(event) {
    const { stage, state } = event;
    if (stage === "supervisor" && state === "planning") setAgent("supervisor", "Working");
    if (stage === "architecture" && state === "planning") {
      setAgent("supervisor", "Done");
      setAgent("architecture", "Working");
    }
    if (stage === "plan_approval" && state === "awaiting_plan") setAgent("architecture", "Waiting");
    if (stage === "plan_approval" && state === "planning") setAgent("architecture", "Working");
    if (stage === "plan_approval" && state === "generating") {
      setAgent("architecture", "Done");
      setAgent("code_generation", "Working");
    }
    if (stage === "plan_approval" && state === "rejected") setAgent("architecture", "Done");
    if (stage === "code_generation") {
      setAgent("architecture", "Done");
      setAgent("code_generation", "Working");
    }
    if (stage === "testing" && state === "verifying") {
      setAgent("code_generation", "Done");
      setAgent("debugging", "Done");
      setAgent("testing", "Working");
    }
    if (stage === "testing" && ["repairing", "quality_review"].includes(state)) {
      setAgent("testing", "Done");
      const dbg = document.querySelector('.agent-row[data-agent="debugging"] .agent-state').textContent;
      if (state === "quality_review" && dbg === "Queued") setAgent("debugging", "Skipped");
    }
    if (stage === "debugging") {
      setAgent("testing", "Done");
      setAgent("debugging", "Working");
    }
    if (stage === "code_quality") {
      setAgent("testing", "Done");
      setAgent("code_quality", "Working");
    }
    if (stage === "human_review" && state === "awaiting_review") setAgent("code_quality", "Waiting");
    if (stage === "human_review" && state === "generating") {
      setAgent("code_quality", "Queued");
      setAgent("testing", "Queued");
      setAgent("debugging", "Queued");
      setAgent("code_generation", "Working");
    }
    if (stage === "human_review" && ["approved", "rejected"].includes(state)) setAgent("code_quality", "Done");
  }

  function startClock() {
    window.clearInterval(clockTimer);
    startedAt = Date.now();
    runClock.textContent = "00:00";
    clockTimer = window.setInterval(() => {
      const secs = Math.floor((Date.now() - startedAt) / 1000);
      const m = String(Math.floor(secs / 60)).padStart(2, "0");
      const s = String(secs % 60).padStart(2, "0");
      runClock.textContent = m + ":" + s;
    }, 1000);
  }

  function stopClock() {
    window.clearInterval(clockTimer);
  }

  function setBusy(busy) {
    runBtn.disabled = busy;
    cancelBtn.hidden = !busy;
    runBtn.textContent = busy ? "Running..." : "Generate";
  }

  function selectFile(filePath) {
    selectedFilePath = filePath;
    const found = activeFiles.find((f) => f.path === filePath);
    fileTree.querySelectorAll(".file-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.path === filePath);
    });
    if (!found) {
      activeFilePathEl.textContent = "No file selected";
      activeFileMetaEl.textContent = "";
      codePre.textContent = "Select a generated file to inspect its source code.";
      copyFileBtn.disabled = true;
      return;
    }
    const content = found.content || "";
    activeFilePathEl.textContent = found.path;
    const lines = content.split(/\r?\n/).length;
    activeFileMetaEl.textContent = lines + " lines · " + content.length + " chars";
    codePre.textContent = content;
    copyFileBtn.disabled = false;
  }

  const PREVIEW_CSP =
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; form-action 'none'; base-uri 'none';";

  function withPreviewCsp(rawHtml) {
    const stripped = String(rawHtml || "").replace(
      /<meta[^>]+http-equiv\s*=\s*['"]?content-security-policy['"]?[^>]*>/gi,
      ""
    );
    const metaTag = '<meta http-equiv="Content-Security-Policy" content="' + PREVIEW_CSP + '">';
    if (/<head[^>]*>/i.test(stripped)) {
      return stripped.replace(/<head[^>]*>/i, (match) => match + "\n  " + metaTag);
    }
    return "<!doctype html><html><head>" + metaTag + "</head><body>" + stripped + "</body></html>";
  }

  function renderFiles(files, runStatus) {
    activeFiles = Array.isArray(files) ? files : [];
    fileCountLabel.textContent = activeFiles.length + (activeFiles.length === 1 ? " file" : " files");
    topExportBtn.disabled = !(activeFiles.length > 0 && runStatus === "approved");
    fileTree.replaceChildren();
    if (!activeFiles.length) {
      const empty = document.createElement("div");
      empty.className = "tree-empty";
      empty.textContent = "Generated files will appear here.";
      fileTree.appendChild(empty);
      selectFile(null);
      return;
    }
    activeFiles.forEach((file) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "file-btn";
      btn.dataset.path = file.path;
      btn.title = file.path;
      btn.textContent = file.path;
      btn.addEventListener("click", () => selectFile(file.path));
      fileTree.appendChild(btn);
    });
    const next = activeFiles.find((f) => f.path === selectedFilePath) ||
      activeFiles.find((f) => f.path === "frontend/src/App.vue") ||
      activeFiles[0];
    selectFile(next.path);

    // Update live preview if preview.html is present (always wrapped with strict CSP)
    const previewFile = activeFiles.find((f) => f.path === "frontend/preview.html");
    if (previewFile && previewFile.content && previewFile.content !== activePreviewHtml) {
      activePreviewHtml = previewFile.content;
      previewEmpty.hidden = true;
      previewFrameWrap.hidden = false;
      previewIframe.srcdoc = withPreviewCsp(activePreviewHtml);
      reloadPreviewBtn.disabled = false;
      downloadPreviewBtn.disabled = false;
      fullscreenPreviewBtn.disabled = false;
    }
  }

  function buildSectionCard(title, bodyEl) {
    const card = document.createElement("section");
    card.className = "card-flat";
    const h = document.createElement("h3");
    h.textContent = title;
    card.append(h, bodyEl);
    return card;
  }

  function makeList(items) {
    const ul = document.createElement("ul");
    ul.className = "clean-list";
    items.forEach((text) => {
      const li = document.createElement("li");
      li.textContent = text;
      ul.appendChild(li);
    });
    return ul;
  }

  function renderPlan(state) {
    if (!state.plan && !state.supervisor_summary && !state.compliance_profile) return;
    const stack = document.createElement("div");
    stack.className = "plan-stack";

    if (state.compliance_profile) {
      const cp = state.compliance_profile;
      const body = document.createElement("div");
      const metaRow = document.createElement("div");
      metaRow.className = "compliance-meta-row";
      const sourceText =
        cp.source === "manual"
          ? "Manual selection"
          : cp.source === "auto_detected"
            ? "Auto-detected from prompt"
            : "Default global (accessibility)";
      const labelSpan = document.createElement("span");
      const labelStrong = document.createElement("strong");
      labelStrong.textContent = "Target: ";
      labelSpan.append(labelStrong, document.createTextNode(cp.label || cp.region || "Global"));
      const srcSpan = document.createElement("span");
      srcSpan.className = "compliance-source";
      srcSpan.textContent = sourceText;
      metaRow.append(labelSpan, srcSpan);
      body.appendChild(metaRow);

      if (Array.isArray(cp.matched_signals) && cp.matched_signals.length) {
        const sig = document.createElement("p");
        sig.style.marginBottom = "8px";
        sig.textContent = "Matched signals: " + cp.matched_signals.join(", ");
        body.appendChild(sig);
      }

      if (Array.isArray(cp.required_controls) && cp.required_controls.length) {
        body.appendChild(makeList(cp.required_controls));
      }

      if (cp.disclaimer) {
        const disc = document.createElement("p");
        disc.className = "disclaimer-note";
        disc.textContent = cp.disclaimer;
        body.appendChild(disc);
      }
      stack.appendChild(buildSectionCard("Compliance & Accessibility Profile", body));
    }

    if (state.plan) {
      const hero = document.createElement("section");
      hero.className = "card-flat";
      const h2 = document.createElement("h2");
      h2.textContent = state.plan.title || "Architecture contract";
      const p = document.createElement("p");
      p.textContent = state.plan.summary || "";
      hero.append(h2, p);
      stack.appendChild(hero);

      const grid = document.createElement("div");
      grid.className = "plan-grid";
      if (Array.isArray(state.plan.pages)) {
        grid.appendChild(buildSectionCard("Pages", makeList(state.plan.pages)));
      }
      if (Array.isArray(state.plan.entities)) {
        grid.appendChild(
          buildSectionCard(
            "Entities",
            makeList(
              state.plan.entities.map((e) => {
                const fields = (e.fields || []).map((f) => f.name + ": " + f.type).join(", ");
                return e.name + (fields ? " — " + fields : "");
              })
            )
          )
        );
      }
      stack.appendChild(grid);

      if (Array.isArray(state.plan.api_operations)) {
        stack.appendChild(
          buildSectionCard(
            "REST API endpoints",
            makeList(state.plan.api_operations.map((op) => op.method + " " + op.path + " — " + op.purpose))
          )
        );
      }
      if (Array.isArray(state.plan.acceptance_checks)) {
        stack.appendChild(buildSectionCard("Acceptance checks", makeList(state.plan.acceptance_checks)));
      }
      if (Array.isArray(state.plan.assumptions) && state.plan.assumptions.length) {
        stack.appendChild(buildSectionCard("Assumptions", makeList(state.plan.assumptions)));
      }
      if (Array.isArray(state.plan.clarifying_questions) && state.plan.clarifying_questions.length) {
        stack.appendChild(
          buildSectionCard(
            "Agent questions & optional additions (Gate 1)",
            makeList(state.plan.clarifying_questions)
          )
        );
      }
    }

    if (state.verification) {
      const list = document.createElement("div");
      (state.verification.checks || []).forEach((c) => {
        const row = document.createElement("div");
        row.className = "check-row";
        const badge = document.createElement("span");
        badge.className = c.passed ? "check-pass" : "check-fail";
        badge.textContent = c.passed ? "PASS" : "FAIL";
        const text = document.createElement("span");
        text.textContent = c.name + " — " + c.detail;
        row.append(badge, text);
        list.appendChild(row);
      });
      const vCard = buildSectionCard(
        "Static verification · " + (state.verification.passed ? "passed" : "issues found"),
        list
      );
      if (state.verification.warning) {
        const note = document.createElement("p");
        note.style.marginTop = "12px";
        note.textContent = state.verification.warning;
        vCard.appendChild(note);
      }
      stack.appendChild(vCard);
    }

    if (Array.isArray(state.manual_checks) && state.manual_checks.length) {
      stack.appendChild(
        buildSectionCard(
          "Manual verification checks (not executed)",
          makeList(state.manual_checks.map((m) => m.action + " → " + m.expected_result))
        )
      );
    }

    if (state.quality_review && state.quality_review.summary) {
      const wrap = document.createElement("div");
      const p = document.createElement("p");
      p.textContent = state.quality_review.summary;
      wrap.appendChild(p);
      if (Array.isArray(state.quality_review.findings) && state.quality_review.findings.length) {
        const ul = makeList(
          state.quality_review.findings.map((f) => f.severity + " · " + f.path + ":" + f.line + " — " + f.finding)
        );
        ul.style.marginTop = "10px";
        wrap.appendChild(ul);
      }
      stack.appendChild(buildSectionCard("Code quality review", wrap));
    }

    planScroll.replaceChildren(stack);
  }

  function renderRun(run) {
    const state = run.state || {};
    const status = run.status || "queued";
    const hadPreview = Boolean(activePreviewHtml);
    const kind = status.startsWith("awaiting")
      ? "waiting"
      : status === "approved"
        ? "done"
        : TERMINAL_STATES.has(status)
          ? "error"
          : "running";
    const readable = status.replaceAll("_", " ");
    setStatus(readable.charAt(0).toUpperCase() + readable.slice(1), kind);
    runIdLabel.textContent = "Run " + run.run_id.slice(0, 8);

    planGate.hidden = status !== "awaiting_plan";
    reviewGate.hidden = status !== "awaiting_review";

    if (status === "awaiting_plan") {
      const questions = (state.plan && Array.isArray(state.plan.clarifying_questions))
        ? state.plan.clarifying_questions
        : [];
      planQuestionsList.replaceChildren();
      if (questions.length) {
        questions.forEach((q) => {
          const li = document.createElement("li");
          li.textContent = q;
          planQuestionsList.appendChild(li);
        });
        planQuestionsWrap.hidden = false;
      } else {
        planQuestionsWrap.hidden = true;
      }
    }

    renderPlan(state);
    renderFiles(state.candidate || [], status);

    if (status === "awaiting_plan") {
      switchTab("plan");
    } else if (!hadPreview && activePreviewHtml) {
      switchTab("preview");
    }

    if (state.verification) {
      const checks = state.verification.checks || [];
      const passed = checks.filter((c) => c.passed).length;
      reviewSummary.textContent =
        passed + " of " + checks.length + " static checks passed. Interact with the live preview and review code before approving.";
    }

    if (TERMINAL_STATES.has(status)) {
      runActive = false;
      setBusy(false);
      stopClock();
    }
  }

  function parseSse(block) {
    let data = "";
    block.split(/\r?\n/).forEach((line) => {
      if (line.startsWith("data:")) data += line.slice(5).trim();
    });
    if (!data) return null;
    try {
      return JSON.parse(data);
    } catch {
      return null;
    }
  }

  async function refreshRun(runId) {
    const run = await apiJson("/v1/runs/" + encodeURIComponent(runId));
    if (runId === activeRunId) renderRun(run);
  }

  async function consumeStream(runId) {
    if (streamController) streamController.abort();
    streamController = new AbortController();
    let after = 0;

    while (runActive && activeRunId === runId) {
      try {
        const res = await fetch(
          "/v1/runs/" + encodeURIComponent(runId) + "/events?after=" + after,
          { headers: buildHeaders(false), signal: streamController.signal }
        );
        if (!res.ok || !res.body) break;
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let ended = false;
        while (runActive && activeRunId === runId) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          let idx = buffer.indexOf("\n\n");
          while (idx !== -1) {
            const block = buffer.slice(0, idx);
            buffer = buffer.slice(idx + 2);
            const ev = parseSse(block);
            if (ev) {
              after = Math.max(after, Number(ev.sequence) || 0);
              addActivity(ev);
              updateAgentFromEvent(ev);
              await refreshRun(runId);
              if (TERMINAL_STATES.has(ev.state)) {
                ended = true;
                runActive = false;
                break;
              }
            }
            idx = buffer.indexOf("\n\n");
          }
          if (ended) break;
        }
        reader.releaseLock();
        if (ended) break;
      } catch (err) {
        if (err && err.name === "AbortError") break;
        await new Promise((r) => window.setTimeout(r, 600));
      }
    }
  }

  async function startRun() {
    const prompt = promptInput.value.trim();
    if (prompt.length < 10) {
      setStatus("Prompt must be at least 10 characters", "error");
      promptInput.focus();
      return;
    }

    activePreviewHtml = "";
    previewEmpty.hidden = false;
    previewFrameWrap.hidden = true;
    previewIframe.srcdoc = "";
    reloadPreviewBtn.disabled = true;
    downloadPreviewBtn.disabled = true;
    fullscreenPreviewBtn.disabled = true;
    topExportBtn.disabled = true;
    planGate.hidden = true;
    reviewGate.hidden = true;
    resetAgents();
    activityList.replaceChildren();
    eventCount = 0;
    eventCountEl.textContent = "0 events";
    renderFiles([], "queued");
    planScroll.innerHTML = '<div class="preview-empty"><h2>Planning your application...</h2><p>The supervisor and architecture agents are preparing the structured contract.</p></div>';

    runActive = true;
    setBusy(true);
    startClock();
    setStatus("Starting run", "running");

    try {
      const accepted = await apiJson("/v1/runs", {
        method: "POST",
        headers: { "Idempotency-Key": makeIdempotencyKey() },
        body: JSON.stringify({
          project_id: "site-studio-ui",
          base_revision: "local",
          prompt,
          compliance_region: regionSelect ? regionSelect.value : "auto",
        }),
      });
      activeRunId = accepted.run_id;
      runIdLabel.textContent = "Run " + activeRunId.slice(0, 8);
      await consumeStream(activeRunId);
      await refreshRun(activeRunId);
    } catch (err) {
      runActive = false;
      setBusy(false);
      stopClock();
      setStatus("Error", "error");
      addActivity({ message: err.message, timestamp: new Date().toISOString() });
    }
  }

  function composePlanFeedback() {
    const notes = planFeedbackInput.value.trim();
    const styleNote = selectedVisualStyle
      ? "Visual direction: " + selectedVisualStyle + "."
      : "";
    return [styleNote, notes].filter(Boolean).join(" ").trim();
  }

  async function sendDecision(endpoint, options) {
    if (!activeRunId) return;
    const isPlan = endpoint === "plan-approval";
    const approved = Boolean(options.approved);
    const revise = Boolean(options.revise);
    const requestChanges = Boolean(options.request_changes);
    const feedback = typeof options.feedback === "string" ? options.feedback.trim() : "";

    if (revise && !planFeedbackInput.value.trim() && !selectedVisualStyle) {
      showToast("Add requirements or pick a visual direction first");
      planFeedbackInput.focus();
      return;
    }
    if (requestChanges && !feedback) {
      showToast("Describe the design or feature changes you want first");
      reviewFeedbackInput.focus();
      return;
    }

    const body = isPlan
      ? { approved, revise, feedback: feedback || undefined }
      : { approved, request_changes: requestChanges, feedback: feedback || undefined };

    try {
      await apiJson("/v1/runs/" + encodeURIComponent(activeRunId) + "/" + endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      planGate.hidden = true;
      reviewGate.hidden = true;
      if (isPlan && (revise || approved)) planFeedbackInput.value = "";
      if (!isPlan && requestChanges) reviewFeedbackInput.value = "";

      if (revise) {
        runActive = true;
        setBusy(true);
        setStatus("Revising plan", "running");
      } else if (requestChanges) {
        runActive = true;
        setBusy(true);
        setStatus("Applying changes", "running");
      } else {
        setStatus(approved ? "Resuming agents" : "Rejected", approved ? "running" : "error");
      }
    } catch (err) {
      showToast(err.message);
    }
  }

  async function cancelActiveRun() {
    if (!activeRunId || !runActive) return;
    try {
      await apiJson("/v1/runs/" + encodeURIComponent(activeRunId) + "/cancel", { method: "POST" });
      showToast("Cancellation requested");
    } catch (err) {
      showToast(err.message);
    }
  }

  function downloadZip() {
    if (!activeRunId) return;
    const key = apiKeyInput.value.trim();
    const url = "/v1/runs/" + encodeURIComponent(activeRunId) + "/export.zip";
    if (!key) {
      const a = document.createElement("a");
      a.href = url;
      a.click();
      return;
    }
    fetch(url, { headers: buildHeaders(false) })
      .then((res) => {
        if (!res.ok) throw new Error("Export failed");
        return res.blob();
      })
      .then((blob) => {
        const blobUrl = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = blobUrl;
        a.download = "site-studio-app.zip";
        a.click();
        URL.revokeObjectURL(blobUrl);
      })
      .catch((err) => showToast(err.message));
  }

  // Secondary Views
  async function loadAgentsView() {
    try {
      const meta = await apiJson("/v1/meta");
      const summary = document.getElementById("runtime-summary");
      summary.innerHTML = "";
      const pairs = [
        ["Stack", meta.stack_label],
        ["Adapter", meta.model_mode === "ollama" ? "Live Ollama" : "Local Preview Adapter"],
        ["Model", meta.ollama_model],
        ["Repair cap", String(meta.max_repairs)],
      ];
      pairs.forEach(([k, v]) => {
        const span = document.createElement("span");
        const strong = document.createElement("strong");
        strong.textContent = k + ": ";
        span.append(strong, document.createTextNode(v));
        summary.appendChild(span);
      });

      const grid = document.getElementById("agents-grid");
      grid.replaceChildren();
      (meta.agents || []).forEach((agent) => {
        const card = document.createElement("article");
        card.className = "card-flat";
        const h = document.createElement("h3");
        h.textContent = agent.name;
        const p = document.createElement("p");
        p.textContent = agent.description;
        const pre = document.createElement("pre");
        pre.className = "prompt-pre";
        pre.textContent = agent.prompt;
        card.append(h, p, pre);
        grid.appendChild(card);
      });

      const allow = document.getElementById("allowlist-panel");
      allow.className = "card-flat";
      allow.replaceChildren();
      const ah = document.createElement("h3");
      ah.textContent = "Security allowlists";
      const ap = document.createElement("p");
      ap.textContent =
        "Authorized roots: " + (meta.allowlists.roots || []).join(", ") +
        " · npm: " + (meta.allowlists.npm || []).join(", ") +
        " · Python: " + (meta.allowlists.python || []).join(", ");
      allow.append(ah, ap);

      const packsEl = document.getElementById("compliance-packs-panel");
      if (packsEl) {
        packsEl.replaceChildren();
        const packs = Array.isArray(meta.compliance_packs) ? meta.compliance_packs : [];
        if (packs.length) {
          const ph = document.createElement("h2");
          ph.textContent = "Compliance & Accessibility Policy Packs";
          const pp = document.createElement("p");
          pp.textContent =
            "Structured local rule packs injected directly into agent prompts and enforced by automated static checks during testing and auto-repair.";
          const pGrid = document.createElement("div");
          pGrid.className = "packs-grid";
          packs.forEach((pack) => {
            const card = document.createElement("article");
            card.className = "pack-card";
            const jur = document.createElement("div");
            jur.className = "pack-jurisdiction";
            jur.textContent = pack.jurisdiction || pack.id;
            const title = document.createElement("h3");
            title.textContent = pack.name;
            const sum = document.createElement("p");
            sum.className = "meta-text";
            sum.textContent = pack.summary || "";
            const ul = document.createElement("ul");
            ul.className = "pack-rule-list";
            (pack.rules || []).forEach((rule) => {
              const li = document.createElement("li");
              const st = document.createElement("strong");
              st.textContent = rule.title + ": ";
              li.append(st, document.createTextNode(rule.requirement));
              ul.appendChild(li);
            });
            card.append(jur, title, sum, ul);
            pGrid.appendChild(card);
          });
          packsEl.append(ph, pp, pGrid);
        }
      }
    } catch (err) {
      showToast(err.message);
    }
  }

  async function loadBenchmarkView() {
    try {
      const data = await apiJson("/v1/benchmark/tasks");
      const list = document.getElementById("benchmark-list");
      list.replaceChildren();
      (data.tasks || []).forEach((task) => {
        const card = document.createElement("article");
        card.className = "benchmark-item";
        const left = document.createElement("div");
        const h = document.createElement("h2");
        h.textContent = task.task_id.replaceAll("-", " ").replace(/\b\w/g, (c) => c.toUpperCase());
        const p = document.createElement("p");
        p.textContent = task.prompt;
        const ul = makeList(task.required_checks || []);
        left.append(h, p, ul);
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-primary";
        btn.textContent = "Run task";
        btn.addEventListener("click", () => {
          promptInput.value = task.prompt;
          switchRoute("workspace");
          startRun();
        });
        card.append(left, btn);
        list.appendChild(card);
      });
    } catch (err) {
      showToast(err.message);
    }
  }

  function renderSimpleMarkdown(md) {
    const frag = document.createDocumentFragment();
    const lines = md.split(/\r?\n/);
    let inCode = false;
    let codeBuf = [];
    let listEl = null;

    function flushList() {
      if (listEl) {
        frag.appendChild(listEl);
        listEl = null;
      }
    }

    lines.forEach((line) => {
      if (line.startsWith("```")) {
        flushList();
        if (!inCode) {
          inCode = true;
          codeBuf = [];
        } else {
          inCode = false;
          const pre = document.createElement("pre");
          pre.textContent = codeBuf.join("\n");
          frag.appendChild(pre);
        }
        return;
      }
      if (inCode) {
        codeBuf.push(line);
        return;
      }
      if (line.startsWith("### ")) {
        flushList();
        const h = document.createElement("h3");
        h.textContent = line.slice(4);
        frag.appendChild(h);
      } else if (line.startsWith("## ")) {
        flushList();
        const h = document.createElement("h2");
        h.textContent = line.slice(3);
        frag.appendChild(h);
      } else if (line.startsWith("# ")) {
        flushList();
        const h = document.createElement("h1");
        h.textContent = line.slice(2);
        frag.appendChild(h);
      } else if (/^[-*]\s+/.test(line) || /^\d+\.\s+/.test(line)) {
        if (!listEl) {
          listEl = document.createElement("ul");
        }
        const li = document.createElement("li");
        li.textContent = line.replace(/^([-*]|\d+\.)\s+/, "").replaceAll("`", "");
        listEl.appendChild(li);
      } else if (line.trim() === "") {
        flushList();
      } else {
        flushList();
        const p = document.createElement("p");
        p.textContent = line.replaceAll("`", "");
        frag.appendChild(p);
      }
    });
    flushList();
    return frag;
  }

  function renderActiveDoc() {
    const doc = docsCache.find((d) => d.slug === activeDocSlug) || docsCache[0];
    if (!doc) return;
    document.querySelectorAll(".doc-nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.slug === doc.slug);
    });
    const content = document.getElementById("docs-content");
    content.replaceChildren(renderSimpleMarkdown(doc.content || "Document unavailable."));
  }

  async function loadDocsView() {
    if (!docsCache.length) {
      try {
        const res = await apiJson("/v1/docs");
        docsCache = res.docs || [];
        activeDocSlug = docsCache[0] ? docsCache[0].slug : null;
      } catch (err) {
        showToast(err.message);
        return;
      }
    }
    const nav = document.getElementById("docs-nav");
    nav.replaceChildren();
    docsCache.forEach((doc) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "doc-nav-btn";
      btn.dataset.slug = doc.slug;
      btn.textContent = doc.title;
      btn.addEventListener("click", () => {
        activeDocSlug = doc.slug;
        renderActiveDoc();
      });
      nav.appendChild(btn);
    });
    renderActiveDoc();
  }

  async function initHealth() {
    try {
      const h = await apiJson("/healthz");
      const isLive = h.model_mode === "ollama";
      modelModeLabel.textContent = isLive
        ? "Ollama live · " + (h.model_name || "qwen2.5-coder:7b")
        : "Template preview (not live AI)";
      modelModeLabel.title = isLive
        ? "Connected to local Ollama model: " + (h.model_name || "")
        : "Using built-in deterministic templates, NOT live AI generation. Set OLLAMA_BASE_URL=http://127.0.0.1:11434 in .env and disable USE_TEMPLATE_PREVIEW to run qwen2.5-coder:7b.";
      if (h.api_key_required) keyConfig.hidden = false;
    } catch {
      modelModeLabel.textContent = "Offline";
    }
  }

  // Render starter buttons
  STARTERS.forEach((s) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "starter-btn";
    btn.textContent = s.label;
    btn.addEventListener("click", () => {
      promptInput.value = s.prompt;
      promptInput.focus();
    });
    starterRow.appendChild(btn);
  });

  // Event bindings
  document.querySelectorAll(".nav-link").forEach((btn) => {
    btn.addEventListener("click", () => switchRoute(btn.dataset.route));
  });
  document.getElementById("brand-home").addEventListener("click", (e) => {
    e.preventDefault();
    switchRoute("workspace");
  });
  document.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll("[data-viewport]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-viewport]").forEach((b) => b.classList.toggle("active", b === btn));
      previewFrameWrap.classList.remove("tablet", "mobile");
      if (btn.dataset.viewport === "tablet") previewFrameWrap.classList.add("tablet");
      if (btn.dataset.viewport === "mobile") previewFrameWrap.classList.add("mobile");
    });
  });

  runForm.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!runActive) startRun();
  });
  cancelBtn.addEventListener("click", cancelActiveRun);
  document.querySelectorAll(".style-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".style-chip").forEach((c) => c.classList.toggle("active", c === chip));
      selectedVisualStyle = chip.dataset.style || "Clean Light SaaS";
    });
  });

  document.getElementById("approve-plan-btn").addEventListener("click", () =>
    sendDecision("plan-approval", { approved: true, revise: false, feedback: composePlanFeedback() })
  );
  document.getElementById("revise-plan-btn").addEventListener("click", () =>
    sendDecision("plan-approval", { approved: false, revise: true, feedback: composePlanFeedback() })
  );
  document.getElementById("reject-plan-btn").addEventListener("click", () =>
    sendDecision("plan-approval", { approved: false, revise: false, feedback: planFeedbackInput.value.trim() })
  );
  document.getElementById("approve-candidate-btn").addEventListener("click", () =>
    sendDecision("review", { approved: true, request_changes: false, feedback: reviewFeedbackInput.value.trim() })
  );
  document.getElementById("revise-candidate-btn").addEventListener("click", () =>
    sendDecision("review", { approved: false, request_changes: true, feedback: reviewFeedbackInput.value.trim() })
  );
  document.getElementById("reject-candidate-btn").addEventListener("click", () =>
    sendDecision("review", { approved: false, request_changes: false, feedback: reviewFeedbackInput.value.trim() })
  );
  topExportBtn.addEventListener("click", downloadZip);

  reloadPreviewBtn.addEventListener("click", () => {
    if (activePreviewHtml) {
      previewIframe.srcdoc = withPreviewCsp(activePreviewHtml);
      showToast("Preview reloaded");
    }
  });
  downloadPreviewBtn.addEventListener("click", () => {
    if (!activePreviewHtml) return;
    const blob = new Blob([activePreviewHtml], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "preview.html";
    a.click();
    URL.revokeObjectURL(url);
    showToast("preview.html saved");
  });
  fullscreenPreviewBtn.addEventListener("click", () => {
    const isFull = previewStage.classList.toggle("fullscreen");
    fullscreenPreviewBtn.textContent = isFull ? "Exit expand" : "Expand";
  });
  copyFileBtn.addEventListener("click", () => {
    const found = activeFiles.find((f) => f.path === selectedFilePath);
    if (!found) return;
    navigator.clipboard.writeText(found.content || "").then(
      () => showToast("Copied to clipboard"),
      () => showToast("Copy failed")
    );
  });

  promptInput.value = STARTERS[0].prompt;
  initHealth();
})();
