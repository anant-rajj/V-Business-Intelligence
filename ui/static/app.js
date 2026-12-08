function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Compact offline markdown -> HTML: tables, headers, bold, code, lists, hr.
function renderMarkdown(md) {
  const lines = String(md || "").split("\n");
  const out = [];
  let i = 0, inCode = false, codeBuf = [];
  const inline = (s) => escapeHtml(s)
    .replace(/!\[([^\]]*)\]\((\/api\/images\/file\?[^)]+)\)/g, '<img src="$2" alt="$1" style="max-width:100%;border-radius:10px;margin:10px 0;display:block;" />')
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
  const isBlockStart = (s) => !s || /^[#|>`]/.test(s) || /^\s*[-*]\s/.test(s) || /^\s*\d+[.)]\s/.test(s) || s.includes("|");
  while (i < lines.length) {
    const ln = lines[i];
    if (ln.trim().startsWith("```")) {
      if (inCode) { out.push(`<pre class="md-code">${escapeHtml(codeBuf.join("\n"))}</pre>`); codeBuf = []; inCode = false; }
      else inCode = true;
      i++; continue;
    }
    if (inCode) { codeBuf.push(ln); i++; continue; }
    if (ln.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|?[\s:|-]*$/.test(lines[i + 1]) && lines[i + 1].includes("-")) {
      const cells = (r) => r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => inline(c.trim()));
      const head = cells(ln);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) { rows.push(cells(lines[i])); i++; }
      out.push(`<table class="md-table"><thead><tr>${head.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
      continue;
    }
    const h = ln.match(/^(#{1,4})\s+(.*)/);
    if (h) { const lvl = Math.min(h[1].length + 2, 6); out.push(`<h${lvl}>${inline(h[2])}</h${lvl}>`); i++; continue; }
    if (/^\s*(-{3,}|\*{3,})\s*$/.test(ln)) { out.push("<hr>"); i++; continue; }
    if (/^\s*[-*]\s+/.test(ln)) {
      const items = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { items.push(`<li>${inline(lines[i].replace(/^\s*[-*]\s+/, ""))}</li>`); i++; }
      out.push(`<ul>${items.join("")}</ul>`); continue;
    }
    if (/^\s*\d+[.)]\s+/.test(ln)) {
      const items = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) { items.push(`<li>${inline(lines[i].replace(/^\s*\d+[.)]\s+/, ""))}</li>`); i++; }
      out.push(`<ol>${items.join("")}</ol>`); continue;
    }
    if (ln.trim() === "") { i++; continue; }
    let para = ln;
    while (i + 1 < lines.length && lines[i + 1].trim() && !isBlockStart(lines[i + 1].trim())) { para += "\n" + lines[++i]; }
    out.push(`<p>${inline(para).replace(/\n/g, "<br>")}</p>`);
    i++;
  }
  return out.join("\n");
}

let currentConvId = null;
let askMode = "coach"; // "coach" | "chat" | "council" | "agent"
let necCasesCache = [];
let activeNecWorkflowId = null;
let activeNecStageNum = 1;
let timerSeconds = 1800;
let timerInterval = null;
let askAbortController = null;

function stopAskStream() {
  if (askAbortController) {
    askAbortController.abort();
    askAbortController = null;
  }
  const stopBtn = document.getElementById("askStopBtn");
  if (stopBtn) stopBtn.classList.add("hidden");
}

// --- Navigation ---
document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

function switchTab(tabId) {
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));
  const activeBtn = document.querySelector(`.nav-item[data-tab="${tabId}"]`);
  document.getElementById("pageTitle").textContent = activeBtn ? activeBtn.textContent : "Workspace";
}

async function api(url, options = {}) {
  const resp = await fetch(url, options);
  const data = await resp.json();
  if (!resp.ok) throw new Error(data.detail || "Request failed");
  return data;
}

// --- Status & Initialization ---
async function refreshStatus() {
  try {
    const s = await api("/api/status");
    document.getElementById("offlineBadge").textContent = s.offline_mode ? "100% OFFLINE MODE" : "ONLINE MODE";
    document.getElementById("sidebarRam").textContent = `RAM: ${s.system.ram_used_gb} GB (${s.system.ram_percent}%) | Swap: ${s.system.swap_used_gb} GB`;
    document.getElementById("sidebarModel").textContent = `Engine: ${s.active_model}`;
    const topOllama = document.getElementById("topOllama");
    if (topOllama) topOllama.textContent = s.airllm_ready ? "AirLLM: Ready (MLX)" : "AirLLM: Setup Needed";
    const hudRam = document.getElementById("hudRamLabel");
    if (hudRam) hudRam.textContent = `${s.system.ram_used_gb} / ${s.system.ram_total_gb} GB`;
    const hudBackend = document.getElementById("hudBackendSelect");
    if (hudBackend && s.active_backend) hudBackend.value = s.active_backend;
    const hudModel = document.getElementById("hudModelSelect");
    if (hudModel) {
      const installed = s.installed_models.length ? s.installed_models : [s.active_model];
      hudModel.innerHTML = installed.map((m) => `<option value="${escapeHtml(m)}" ${m === s.active_model ? "selected" : ""}>${escapeHtml(m)}</option>`).join("");
    }
    const topVault = document.getElementById("topVault");
    if (topVault) topVault.textContent = `Vault: ${s.knowledge.total_documents} docs`;

    const dashModel = document.getElementById("dashModel");
    if (dashModel) dashModel.textContent = s.active_model;
    const dashRam = document.getElementById("dashRam");
    if (dashRam) dashRam.textContent = `${s.system.ram_used_gb} GB (${s.system.memory_pressure}) • Swap ${s.system.swap_used_gb} GB`;
    const ssdEl = document.getElementById("dashSsd");
    if (ssdEl) ssdEl.textContent = `${s.system.disk_free_gb} GB free`;
    const dashDocs = document.getElementById("dashDocs");
    if (dashDocs) dashDocs.textContent = `${s.knowledge.total_documents} docs (${s.knowledge.total_chunks} chunks)`;
    const dashFiles = document.getElementById("dashFiles");
    if (dashFiles) dashFiles.textContent = s.generated_files_count;

    const sel = document.getElementById("settingsModelSelect");
    if (sel) {
      const installed = s.installed_models.length ? s.installed_models : [s.active_model];
      sel.innerHTML = installed.map((m) => `<option value="${escapeHtml(m)}" ${m === s.active_model ? "selected" : ""}>${escapeHtml(m)}</option>`).join("");
    }

    loadRecentFiles();
    loadOfflineDoctor();
  } catch (e) {
    console.error("Status error:", e);
  }
}

async function loadOfflineDoctor() {
  try {
    const d = await api("/api/offline/doctor");
    const badge = document.getElementById("doctorBadge");
    if (badge) {
      badge.textContent = d.all_ok ? "FINALS READY (10/10 OK)" : `ATTENTION: ${d.resource_status}`;
    }
    const grid = document.getElementById("doctorChecksGrid");
    if (grid) {
      const labels = {
        offline_mode_enforced: "Offline Mode Enforced",
        hf_offline_env: "HF Offline Env",
        local_embeddings_ready: "Local bge-small Embeddings",
        airllm_mlx_ready: "AirLLM 4.0.1 (MLX)",
        powerpoint_mcp_ready: "PowerPoint MCP (stdio)",
        tesseract_installed: "Tesseract OCR",
        ram_16gb_ok: "16 GB RAM Headroom",
        swap_ok: "Swap < 4 GB Cap",
        ssd_512gb_ok: "512 GB SSD >= 50 GB Free",
      };
      grid.innerHTML = Object.entries(labels).map(([k, lbl]) => {
        const ok = Boolean(d.checks[k]);
        return `<div style="display:flex; justify-content:space-between; align-items:center; background:var(--bg); border:1px solid var(--border); padding:8px 10px; border-radius:8px; font-size:12.5px;">
          <span>${escapeHtml(lbl)}</span>
          <span class="chip" style="color:${ok ? "var(--accent)" : "var(--danger)"};">${ok ? "PASS" : "FAIL"}</span>
        </div>`;
      }).join("");
    }
  } catch (e) {}
}

async function runOptimizeNow() {
  const st = document.getElementById("dashActionStatus");
  if (st) st.textContent = "Optimizing RAM & purging temp files...";
  try {
    const res = await api("/api/system/optimize", { method: "POST" });
    if (st) st.textContent = `Optimized (removed ${res.removed_temp_files} temp files, RAM ${res.system.ram_percent}%).`;
    refreshStatus();
  } catch (e) { if (st) st.textContent = `Error: ${e.message}`; }
}

async function testPowerpointMcp() {
  const st = document.getElementById("dashActionStatus");
  if (st) st.textContent = "Testing offline PowerPoint MCP...";
  try {
    const res = await api("/api/mcp/call", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ server_name: "powerpoint-mcp", tool_name: "pptx_list_decks", arguments: {} }),
    });
    const parsed = JSON.parse(res.result.content[0].text);
    if (st) st.textContent = `PowerPoint MCP OK (${parsed.count} .pptx decks found).`;
  } catch (e) { if (st) st.textContent = `MCP Error: ${e.message}`; }
}

async function loadRecentFiles() {
  try {
    const files = await api("/api/outputs");
    const el = document.getElementById("recentFilesList");
    if (!files.length) { el.innerHTML = '<div class="muted">No files generated yet.</div>'; return; }
    el.innerHTML = files.slice(0, 8).map((f) => `
      <div class="file-item">
        <span><strong>[${f.file_type.toUpperCase()}]</strong> ${f.title}</span>
        <a href="/api/outputs/download?path=${encodeURIComponent(f.filepath)}">Download</a>
      </div>`).join("");
  } catch (e) {}
}

async function loadStartupModules() {
  const mods = await api("/api/startup/modules");
  const sel = document.getElementById("startupModule");
  sel.innerHTML = Object.keys(mods).map((k) => `<option value="${k}">${k.replace(/_/g, " ").toUpperCase()}</option>`).join("");
}

async function loadNecCases() {
  necCasesCache = await api("/api/nec/cases");
  const sel = document.getElementById("necCaseSelect");
  sel.innerHTML = `<option value="">-- Custom Challenge --</option>` +
    necCasesCache.map((c) => `<option value="${c.id}">[${c.recommended_minutes}m | ${c.category}] ${c.title}</option>`).join("");
}

function onNecCaseSelected() {
  const id = document.getElementById("necCaseSelect").value;
  const c = necCasesCache.find((x) => x.id === id);
  if (c) {
    document.getElementById("necTitleInput").value = c.title;
    document.getElementById("necPrompt").value = c.prompt;
    setNecTimer(c.recommended_minutes);
  }
}

async function loadNecWorkflows() {
  try {
    const wfs = await api("/api/nec/workflows");
    const sel = document.getElementById("necSavedWorkflows");
    sel.innerHTML = `<option value="">Continue Challenge...</option>` +
      wfs.map((w) => `<option value="${w.id}">[Stage ${w.current_stage}] ${w.title}</option>`).join("");
  } catch (e) {}
}

async function startNewNecWorkflow() {
  const title = document.getElementById("necTitleInput").value.trim() || "NEC Competition Challenge";
  const prompt_text = document.getElementById("necPrompt").value.trim();
  if (!prompt_text) { alert("Enter a challenge prompt or select one of the 20 practice cases first."); return; }
  const wf = await api("/api/nec/workflows", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, mode: document.getElementById("necMode").value, prompt_text }),
  });
  activeNecWorkflowId = wf.id;
  loadNecWorkflows();
  runNecWorkflowStage(1);
}

async function continueNecWorkflow() {
  const id = document.getElementById("necSavedWorkflows").value;
  if (!id) return;
  const wf = await api(`/api/nec/workflows/${id}`);
  activeNecWorkflowId = wf.id;
  document.getElementById("necTitleInput").value = wf.title;
  document.getElementById("necPrompt").value = wf.prompt_text;
  showNecStageEditor(wf, wf.current_stage);
}

function showNecStageEditor(wf, stageNum) {
  activeNecStageNum = stageNum;
  const editorCard = document.getElementById("necStageEditor");
  editorCard.classList.remove("hidden");
  document.getElementById("necStageTitle").textContent = `Stage ${stageNum} Review & Edit (${wf.title})`;
  const approved = (wf.approved_stages || []).includes(stageNum);
  document.getElementById("necWorkflowStatus").textContent = approved ? "Approved" : "Draft — Review & Approve";
  const payload = stageNum === 4 ? { slides: wf.slides } : (wf.stages[String(stageNum)] || {});
  document.getElementById("necStageJsonEditor").value = JSON.stringify(payload, null, 2);
}

async function runNecWorkflowStage(stageNum) {
  if (!activeNecWorkflowId) {
    await startNewNecWorkflow();
    if (stageNum === 1) return;
  }
  const editorCard = document.getElementById("necStageEditor");
  editorCard.classList.remove("hidden");
  document.getElementById("necStageTitle").textContent = `Running Stage ${stageNum} locally...`;
  try {
    const wf = await api(`/api/nec/workflows/${activeNecWorkflowId}/stage/${stageNum}/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    showNecStageEditor(wf, stageNum);
    loadNecWorkflows();
  } catch (e) {
    document.getElementById("necStageTitle").textContent = `Stage ${stageNum} Error: ${e.message}`;
  }
}

async function approveNecStage() {
  if (!activeNecWorkflowId) return;
  const raw = JSON.parse(document.getElementById("necStageJsonEditor").value);
  const wf = await api(`/api/nec/workflows/${activeNecWorkflowId}/stage/${activeNecStageNum}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ edited_data: raw, approve: true }),
  });
  if (activeNecStageNum === 4 && raw.slides) wf.slides = raw.slides;
  showNecStageEditor(wf, activeNecStageNum);
  loadNecWorkflows();
}

async function exportNecWorkflowAll() {
  if (!activeNecWorkflowId) { alert("Start or select a challenge workflow first."); return; }
  const out = document.getElementById("necOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Exporting final 11-slide PPTX, verified XLSX, and PDF...";
  let slidesOverride = null;
  if (activeNecStageNum === 4) {
    try {
      const parsed = JSON.parse(document.getElementById("necStageJsonEditor").value);
      if (parsed.slides) slidesOverride = parsed.slides;
    } catch (e) {}
  }
  try {
    const res = await api(`/api/nec/workflows/${activeNecWorkflowId}/export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slides_override: slidesOverride }),
    });
    out.innerHTML = `<h3>Final NEC Deliverables Exported</h3>
      <p class="mt-12">
        <a href="/api/outputs/download?path=${encodeURIComponent(res.pptx.filepath)}">[PPTX (${res.pptx.slide_count} slides)]</a> &nbsp;
        <a href="/api/outputs/download?path=${encodeURIComponent(res.xlsx_path)}">[XLSX Financial Model]</a> &nbsp;
        <a href="/api/outputs/download?path=${encodeURIComponent(res.pdf.filepath)}">[PDF Deck]</a>
      </p>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Export Error: ${e.message}`; }
}

async function loadVaultDocs() {
  const docs = await api("/api/knowledge/documents");
  const el = document.getElementById("vaultDocsTable");
  if (!docs.length) { el.innerHTML = '<div class="muted">No documents indexed.</div>'; return; }
  el.innerHTML = `<table><thead><tr><th>Filename</th><th>Category</th><th>Pages</th><th>Chunks</th><th>OCR</th></tr></thead><tbody>` +
    docs.map((d) => `<tr><td>${d.filename}</td><td>${d.category}</td><td>${d.page_count}</td><td>${d.chunk_count}</td><td>${d.ocr_used ? "Yes" : "No"}</td></tr>`).join("") +
    `</tbody></table>`;
}

// --- Ask V ---
function switchAskMode(mode) {
  askMode = mode;
  const chatView = document.getElementById("chatMessages");
  const councilView = document.getElementById("councilView");
  const input = document.getElementById("askInput");
  for (const [id, m] of [["modeBtnCoach", "coach"], ["modeBtnChat", "chat"], ["modeBtnCouncil", "council"], ["modeBtnAgent", "agent"]]) {
    const b = document.getElementById(id);
    if (b) b.className = `btn-sm ${m === mode ? "btn-primary" : "btn-ghost"}`;
  }
  if (mode === "council") {
    chatView.classList.add("hidden");
    councilView.classList.remove("hidden");
    if (input) input.placeholder = "Topic for the 3-role Council (e.g. Should our E-Cell run a rural ed-tech pilot?)";
  } else {
    councilView.classList.add("hidden");
    chatView.classList.remove("hidden");
    if (input) input.placeholder = mode === "chat" ? "Chat normally — general questions welcome" : "Ask V — business, startup, finance, or NEC strategy";
  }
}

function _setDag(nodeId, state) {
  const el = document.getElementById(nodeId);
  if (el) el.className = `dag-node ${state}`;
}

async function runCouncilDebate(topic) {
  const m1 = document.getElementById("cMeta1"), m2 = document.getElementById("cMeta2"), m3 = document.getElementById("cMeta3");
  document.getElementById("cBody1").textContent = "Strategist deliberating...";
  document.getElementById("cBody2").textContent = "Waiting for Strategist thesis...";
  document.getElementById("cBody3").textContent = "Waiting for Red-Team critique...";
  document.getElementById("councilHandoffActions").classList.add("hidden");
  document.getElementById("councilCitations").textContent = "";
  _setDag("cDag1", "active"); _setDag("cDag2", "pending"); _setDag("cDag3", "pending");
  if (m1) m1.textContent = "Running"; if (m2) m2.textContent = "Idle"; if (m3) m3.textContent = "Idle";
  try {
    const res = await api("/api/council/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic, use_rag: document.getElementById("askUseRag").checked }),
    });
    document.getElementById("cBody1").textContent = res.proposer?.content || "";
    document.getElementById("cBody2").textContent = res.critic?.content || "";
    const j = res.judge?.structured || {};
    document.getElementById("cBody3").textContent =
      `VERDICT: ${j.verdict || res.judge?.content || ""}\n\nConfidence: ${j.confidence || "-"}\n\nKey strengths:\n${(j.key_strengths || []).map((s) => "• " + s).join("\n")}\n\nCritical fixes:\n${(j.critical_fixes || []).map((s) => "• " + s).join("\n")}\n\nNext actions:\n${(j.next_actions || []).map((s) => "• " + s).join("\n")}`;
    _setDag("cDag1", "done"); _setDag("cDag2", "done"); _setDag("cDag3", "done");
    if (m1) m1.textContent = `${res.proposer?.tokens_per_sec || 0} tok/s`;
    if (m2) m2.textContent = `${res.critic?.tokens_per_sec || 0} tok/s`;
    if (m3) m3.textContent = `${res.judge?.tokens_per_sec || 0} tok/s`;
    document.getElementById("councilHandoffActions").classList.remove("hidden");
    const cites = res.citations || [];
    document.getElementById("councilCitations").textContent = cites.length
      ? "Sources: " + cites.map((c) => `${c.filename} (p.${c.page_number})`).join(", ")
      : "";
    window._lastCouncilTopic = topic;
  } catch (e) {
    document.getElementById("cBody3").textContent = `Council error: ${e.message}`;
    _setDag("cDag1", "error"); _setDag("cDag2", "error"); _setDag("cDag3", "error");
  }
}

function handoffCouncilTo(target) {
  const topic = window._lastCouncilTopic || "";
  if (target === "research") {
    switchTab("research");
    const el = document.getElementById("researchQuestion");
    if (el && topic) el.value = `Deep-dive and expand this council-validated venture decision:\n\n${topic}`;
  } else if (target === "nec") {
    switchTab("nec");
    const el = document.querySelector("#tab-nec textarea") || document.getElementById("necPrompt");
    if (el && topic) el.value = topic;
  }
}

let pendingAttachments = [];

const _askFileInput = document.getElementById("askFileInput");
if (_askFileInput) {
  _askFileInput.addEventListener("change", async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    for (const f of files.slice(0, 4)) {
      const fd = new FormData();
      fd.append("file", f);
      try {
        const res = await fetch("/api/attachments", { method: "POST", body: fd });
        if (!res.ok) throw new Error((await res.json()).detail || "upload failed");
        const meta = await res.json();
        pendingAttachments.push({ filename: meta.filename, name: f.name, kind: meta.kind });
        renderAttachmentChips();
      } catch (err) {
        alert(`Could not attach ${f.name}: ${err.message}`);
      }
    }
  });
}

function renderAttachmentChips() {
  const box = document.getElementById("askAttachments");
  if (!box) return;
  if (!pendingAttachments.length) { box.classList.add("hidden"); box.innerHTML = ""; return; }
  box.classList.remove("hidden");
  box.innerHTML = pendingAttachments.map((a, i) =>
    `<span class="att-chip">${a.kind === "image" ? "🖼" : "📄"} ${escapeHtml(a.name)} <button onclick="removeAttachment(${i})" title="Remove">×</button></span>`
  ).join("");
}

function removeAttachment(i) {
  pendingAttachments.splice(i, 1);
  renderAttachmentChips();
}

function clearAttachments() {
  pendingAttachments = [];
  renderAttachmentChips();
}

async function sendAskV() {
  const input = document.getElementById("askInput");
  const msg = input.value.trim();
  if (!msg && !pendingAttachments.length) return;
  if (askMode === "council") {
    input.value = "";
    clearAttachments();
    return runCouncilDebate(msg);
  }
  input.value = "";
  const box = document.getElementById("chatMessages");
  const userDiv = document.createElement("div");
  userDiv.className = "msg user";
  userDiv.textContent = msg;
  box.appendChild(userDiv);
  const thinking = document.createElement("div");
  thinking.className = "msg assistant";
  thinking.textContent = "Thinking locally...";
  box.appendChild(thinking);
  box.scrollTop = box.scrollHeight;

  const stopBtn = document.getElementById("askStopBtn");
  try {
    const airllmPath = (document.getElementById("askAirllmPath")?.value || "").trim();
    const selectedBackend = document.getElementById("hudBackendSelect")?.value || "ollama";
    const selectedModel = document.getElementById("hudModelSelect")?.value || null;
    const useStream = Boolean(document.getElementById("askStreamToggle")?.checked) && selectedBackend === "ollama";
    const payload = {
      message: msg,
      conversation_id: currentConvId,
      backend: selectedBackend,
      use_rag: document.getElementById("askUseRag").checked,
      mode: askMode === "agent" ? "agent" : (askMode === "chat" ? "chat" : "coach"),
    };
    if (pendingAttachments.length) payload.attachments = pendingAttachments.map((a) => a.filename);
    if (selectedBackend === "airllm" && airllmPath) payload.model = airllmPath;
    else if (selectedModel) payload.model = selectedModel;
    const attNote = pendingAttachments.length ? `\n\n[${pendingAttachments.length} attachment(s): ${pendingAttachments.map((a) => a.name).join(", ")}]` : "";
    userDiv.textContent = msg + attNote;

    if (useStream) {
      if (askAbortController) askAbortController.abort();
      askAbortController = new AbortController();
      if (stopBtn) stopBtn.classList.remove("hidden");
      const resp = await fetch("/api/ask/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: askAbortController.signal,
      });
      if (!resp.ok || !resp.body) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || "Stream request failed");
      }
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let replyText = "";
      let citations = [];
      let doneMeta = null;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";
        for (const ev of events) {
          const line = ev.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          const chunk = JSON.parse(line.slice(6));
          if (chunk.type === "citations") {
            citations = chunk.citations || [];
          } else if (chunk.type === "token") {
            replyText += chunk.delta || "";
            thinking.innerHTML = renderMarkdown(replyText);
            const perf = document.getElementById("hudPerfPill");
            if (perf && chunk.tokens_per_sec) perf.textContent = `⚡ ${chunk.tokens_per_sec} tok/s • streaming`;
            box.scrollTop = box.scrollHeight;
          } else if (chunk.type === "done") {
            doneMeta = chunk;
            const perf = document.getElementById("hudPerfPill");
            if (perf && chunk.tokens_per_sec) perf.textContent = `⚡ ${chunk.tokens_per_sec} tok/s • ${Math.round((chunk.total_duration_sec || 0) * 1000)} ms`;
          } else if (chunk.type === "error") {
            throw new Error(chunk.detail || "Streaming error");
          }
        }
      }
      const cites = citations.length ? `\n\nSources: ${citations.map((c) => `${c.filename} (p.${c.page_number})`).join(", ")}` : "";
      const footer = doneMeta ? `\n\n[${(doneMeta.model || selectedModel || "").replace("vbi-coach-gemma:latest", "Gemma 4 12B · VBI Coach").replace("gemma4:12b", "Gemma 4 12B")} • local • ${doneMeta.tokens_per_sec || 0} tok/s]` : "";
      thinking.innerHTML = renderMarkdown(`${replyText}${cites}${footer}`);
    } else {
      const res = await api("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      currentConvId = res.conversation_id;
      const cites = res.citations.length ? `\n\nSources: ${res.citations.map((c) => `${c.filename} (p.${c.page_number})`).join(", ")}` : "";
      const _mn = (res.model || "").replace("vbi-coach-gemma:latest", "Gemma 4 12B · VBI Coach").replace("gemma4:12b", "Gemma 4 12B");
      thinking.innerHTML = renderMarkdown(`${res.reply}${cites}\n\n[${_mn} • local • ${res.tokens_per_sec} tok/s]`);
      const perf = document.getElementById("hudPerfPill");
      if (perf && res.tokens_per_sec) perf.textContent = `⚡ ${res.tokens_per_sec} tok/s • ${Math.round(res.duration_ms || 0)} ms`;
    }
  } catch (e) {
    if (e.name === "AbortError") {
      thinking.textContent += "\n\n[Stopped by user]";
    } else {
      thinking.textContent = `Error: ${e.message}`;
    }
  } finally {
    askAbortController = null;
    if (stopBtn) stopBtn.classList.add("hidden");
    clearAttachments();
  }
  box.scrollTop = box.scrollHeight;
}

function clearChat() {
  currentConvId = null;
  document.getElementById("chatMessages").innerHTML = '<div class="msg assistant">New conversation started. Ask any business question.</div>';
}

// --- Deep Research ---
async function runResearch() {
  const q = document.getElementById("researchQuestion").value.trim();
  if (!q) return;
  const out = document.getElementById("researchOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Running multi-step local research...";
  try {
    const res = await api("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q, export_docx: document.getElementById("researchDocx").checked }),
    });
    out.innerHTML = `<h3>Research Report (${res.tokens_per_sec} tok/s)</h3>
      <p class="muted">Sub-questions: ${res.sub_questions.join(" | ")}</p>
      <pre class="md-out mt-12">${res.report_markdown}</pre>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Startup Lab ---
async function runStartupModule() {
  const out = document.getElementById("startupOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Generating startup analysis...";
  try {
    const res = await api("/api/startup/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        startup_name: document.getElementById("startupName").value,
        target_market: document.getElementById("startupMarket").value,
        module_type: document.getElementById("startupModule").value,
        idea_description: document.getElementById("startupIdea").value,
      }),
    });
    out.innerHTML = `<h3>${res.startup_name} — ${res.module_type.toUpperCase()}</h3><pre class="md-out mt-12">${res.result_markdown}</pre>`;
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Pitch Studio ---
async function generatePitch() {
  const out = document.getElementById("pitchOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Building PPTX & validating exports...";
  try {
    const slides = JSON.parse(document.getElementById("pitchSlidesJson").value);
    const res = await api("/api/pitch/pptx", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: document.getElementById("pitchTitle").value,
        subtitle: document.getElementById("pitchSubtitle").value,
        deck_type: document.getElementById("pitchType").value,
        slides,
        export_pdf: document.getElementById("pitchExportPdf").checked,
      }),
    });
    let links = `<a href="/api/outputs/download?path=${encodeURIComponent(res.filepath)}">Download PPTX (${res.slide_count} slides)</a>`;
    if (res.pdf_filepath) links += ` | <a href="/api/outputs/download?path=${encodeURIComponent(res.pdf_filepath)}">Download PDF</a>`;
    out.innerHTML = `<h3>Export Ready (Validated: ${res.validated})</h3><p class="mt-12">${links}</p>
      <p class="muted mt-12">Overflow Warnings: ${res.overflow_warnings.length}</p>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Financial Studio ---
async function runFinanceModel() {
  const out = document.getElementById("financeOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Computing financial model...";
  try {
    const res = await api("/api/finance/model", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        business_name: document.getElementById("finName").value,
        months: Number(document.getElementById("finMonths").value),
        initial_cash: Number(document.getElementById("finCash").value),
        starting_customers: Number(document.getElementById("finStartCust").value),
        monthly_new_customers: Number(document.getElementById("finNewCust").value),
        monthly_churn_rate: Number(document.getElementById("finChurn").value),
        price_per_unit: Number(document.getElementById("finPrice").value),
        variable_cost_per_unit: Number(document.getElementById("finVarCost").value),
        fixed_monthly_opex: Number(document.getElementById("finOpex").value),
        monthly_marketing_spend: Number(document.getElementById("finMktg").value),
        export_xlsx: true,
      }),
    });
    const s = res.model.summary;
    const dl = res.xlsx_path ? `<a href="/api/outputs/download?path=${encodeURIComponent(res.xlsx_path)}" class="btn-primary" style="text-decoration:none;">Download Editable Excel (.xlsx)</a>` : "";
    out.innerHTML = `<div class="row-actions"><h3>Summary & Verified KPIs (Verified: ${res.verification.verified})</h3>${dl}</div>
      <div class="grid-4 mt-12">
        <div class="card"><div class="stat-label">Total Revenue</div><div class="stat-val">${s.total_revenue.toLocaleString()}</div></div>
        <div class="card"><div class="stat-label">Net Profit</div><div class="stat-val">${s.total_net_profit.toLocaleString()}</div></div>
        <div class="card"><div class="stat-label">LTV : CAC</div><div class="stat-val">${s.ltv_cac_ratio}x</div></div>
        <div class="card"><div class="stat-label">Break-Even Units/Mo</div><div class="stat-val">${s.breakeven_units_monthly}</div></div>
      </div>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- NEC Battle Mode ---
function setNecTimer(mins) {
  clearInterval(timerInterval); timerInterval = null;
  document.getElementById("necTimerBtn").textContent = "Start";
  timerSeconds = mins * 60;
  renderTimer();
}
function renderTimer() {
  const m = String(Math.floor(timerSeconds / 60)).padStart(2, "0");
  const s = String(timerSeconds % 60).padStart(2, "0");
  document.getElementById("necTimerDisplay").textContent = `${m}:${s}`;
}
function toggleNecTimer() {
  const btn = document.getElementById("necTimerBtn");
  if (timerInterval) { clearInterval(timerInterval); timerInterval = null; btn.textContent = "Start"; return; }
  btn.textContent = "Pause";
  timerInterval = setInterval(() => {
    if (timerSeconds > 0) { timerSeconds--; renderTimer(); }
    else { clearInterval(timerInterval); timerInterval = null; btn.textContent = "Done"; }
  }, 1000);
}

async function solveNecCase() {
  const out = document.getElementById("necOutput");
  out.classList.remove("hidden");
  out.innerHTML = "Generating full NEC strategy + PPTX + XLSX + PDF...";
  try {
    const res = await api("/api/nec/solve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: document.getElementById("necMode").value,
        case_id: document.getElementById("necCaseSelect").value || null,
        prompt_text: document.getElementById("necPrompt").value,
        duration_minutes: Math.max(15, Math.round(timerSeconds / 60)),
        generate_exports: document.getElementById("necExportAll").checked,
      }),
    });
    const links = res.output_files.map((f) => `<a href="/api/outputs/download?path=${encodeURIComponent(f.filepath)}">[${f.type.toUpperCase()}]</a>`).join(" &nbsp; ");
    out.innerHTML = `<h3>${res.case_title}</h3><p class="mt-12">Exports: ${links}</p>
      <pre class="md-out mt-12">${JSON.stringify(res.solution, null, 2)}</pre>`;
    loadRecentFiles();
  } catch (e) { out.innerHTML = `Error: ${e.message}`; }
}

// --- Knowledge Vault ---
async function uploadVaultDoc() {
  const fileInput = document.getElementById("vaultFile");
  if (!fileInput.files.length) return;
  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  fd.append("category", document.getElementById("vaultCategory").value || "uploaded");
  const st = document.getElementById("vaultUploadStatus");
  st.textContent = "Extracting & indexing...";
  try {
    const res = await api("/api/knowledge/upload", { method: "POST", body: fd });
    st.textContent = `Status: ${res.status}`;
    loadVaultDocs(); refreshStatus();
  } catch (e) { st.textContent = `Error: ${e.message}`; }
}

async function reindexVault() {
  const res = await api("/api/knowledge/reindex", { method: "POST" });
  document.getElementById("vaultUploadStatus").textContent = `Indexed: ${res.indexed}, Duplicates: ${res.duplicates}`;
  loadVaultDocs(); refreshStatus();
}

async function searchVault() {
  const q = document.getElementById("vaultSearchQuery").value.trim();
  if (!q) return;
  const hits = await api("/api/knowledge/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: q, top_k: 5 }),
  });
  document.getElementById("vaultSearchResults").innerHTML = hits.map((h) =>
    `<div class="card mt-12"><strong>${h.filename} (p.${h.page_number})</strong> — Score: ${h.score}<p class="muted mt-12">${h.text.slice(0, 220)}...</p></div>`
  ).join("") || '<div class="muted">No matches.</div>';
}

// --- Training Lab ---
async function prepareStarterDataset() {
  const res = await api("/api/training/prepare-starter", { method: "POST" });
  document.getElementById("trainingStatus").textContent = `Prepared ${res.total_cleaned} examples (${res.train_count} train / ${res.valid_count} valid).`;
}

async function runTraining() {
  const st = document.getElementById("trainingStatus");
  st.textContent = "Unloading Ollama & running MLX LoRA training...";
  try {
    const res = await api("/api/training/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset_name: "starter_business", iters: 20, lora_layers: 4 }),
    });
    st.textContent = `Training ${res.status}: ${res.adapter_dir}`;
    loadAdapters();
  } catch (e) { st.textContent = `Error: ${e.message}`; }
}

async function loadAdapters() {
  const res = await api("/api/training/adapters");
  document.getElementById("adaptersList").innerHTML = res.adapters.map((a) => `<div class="file-item"><span>${a.name}</span><span class="muted">${a.files.length} files</span></div>`).join("") || '<div class="muted">No adapters trained yet.</div>';
}

// --- Settings ---
async function saveActiveModel() {
  const m = document.getElementById("settingsModelSelect").value;
  await api("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: "active_model", value: m }) });
  refreshStatus();
}

async function runModelBenchmark() {
  const m = document.getElementById("settingsModelSelect").value;
  const el = document.getElementById("benchmarkResult");
  el.textContent = `Benchmarking ${m} at 8K context...`;
  try {
    const res = await api("/api/models/benchmark", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model: m, num_ctx: 8192 }) });
    el.innerHTML = `<pre class="md-out">${JSON.stringify(res, null, 2)}</pre>`;
  } catch (e) { el.textContent = `Error: ${e.message}`; }
}

async function unloadAllModels() {
  await api("/api/models/unload", { method: "POST" });
  refreshStatus();
}

async function toggleLlm() {
  const btn = document.getElementById("llmToggleBtn");
  try {
    const s = await api("/api/status");
    const loaded = (s.running_models || []).length > 0;
    if (loaded) {
      btn.textContent = "⏻ Unloading…";
      await api("/api/models/unload", { method: "POST" });
      btn.textContent = "⏻ LLM cold";
    } else {
      btn.textContent = "⏻ Warming…";
      await api("/api/models/warmup", { method: "POST" });
      btn.textContent = "⏻ LLM ready";
    }
  } catch (e) {
    btn.textContent = "⏻ LLM error";
  }
  setTimeout(refreshStatus, 500);
}

// --- Tools, Skills & Repos Hub (100% Offline) ---
async function loadHubOverview() {
  try {
    const data = await api("/api/hub/overview");
    document.getElementById("hubToolsList").innerHTML = data.tools.map((t) =>
      `<div class="file-item"><span><strong>${t.name}</strong> — <span class="muted">${t.description}</span></span><span class="chip">${t.installed ? "Installed" : "Missing"}</span></div>`
    ).join("");
    document.getElementById("hubReposList").innerHTML = data.repos.map((r) =>
      `<div class="file-item"><span><strong>${r.name}</strong> (${r.location})</span><span class="chip">${r.indexed ? "Indexed" : "Registered"}</span></div>`
    ).join("") || '<div class="muted">No external repos registered yet.</div>';
    document.getElementById("hubSkillsCount").textContent = data.skills.length;
    document.getElementById("hubSkillsList").innerHTML = data.skills.slice(0, 40).map((s) =>
      `<div class="file-item"><span><strong>${escapeHtml(s.name)}</strong></span><span class="muted">${escapeHtml(s.description || s.path)}</span></div>`
    ).join("");
    loadMcpServers();
  } catch (e) {}
}

async function loadMcpServers() {
  try {
    const servers = await api("/api/mcp/servers");
    const el = document.getElementById("hubMcpList");
    if (!el) return;
    el.innerHTML = servers.map((s) => `
      <div class="file-item">
        <span><strong>${escapeHtml(s.name)}</strong> — <span class="muted">${escapeHtml(s.policy_reason)}</span></span>
        <span style="display:flex; gap:8px; align-items:center;">
          <span class="chip">${s.offline_allowed ? "Allowed (Offline)" : "Blocked (Remote)"}</span>
          ${s.offline_allowed ? `<button class="btn-sm btn-ghost" onclick="document.getElementById('mcpServerInput').value='${escapeHtml(s.name)}'; inspectMcpTools()">Inspect</button>` : ""}
        </span>
      </div>`).join("") || '<div class="muted">No local MCP servers found.</div>';
  } catch (e) {}
}

async function inspectMcpTools() {
  const server_name = document.getElementById("mcpServerInput").value.trim();
  if (!server_name) return;
  const out = document.getElementById("mcpOutput");
  out.textContent = `Inspecting local MCP '${server_name}'...`;
  try {
    const res = await api("/api/mcp/tools", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ server_name }),
    });
    out.textContent = JSON.stringify(res, null, 2);
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

async function runMcpTool() {
  const server_name = document.getElementById("mcpServerInput").value.trim();
  const tool_name = document.getElementById("mcpToolInput").value.trim();
  if (!server_name || !tool_name) return;
  const out = document.getElementById("mcpOutput");
  out.textContent = `Calling ${server_name}.${tool_name} offline...`;
  try {
    const args = JSON.parse(document.getElementById("mcpArgsInput").value || "{}");
    const res = await api("/api/mcp/call", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ server_name, tool_name, arguments: args }),
    });
    out.textContent = JSON.stringify(res, null, 2);
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

async function registerHubRepo() {
  const name = document.getElementById("repoNameInput").value.trim();
  const location = document.getElementById("repoLocInput").value.trim();
  if (!location) return;
  await api("/api/hub/repos", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, location, index_into_vault: document.getElementById("repoIndexCheck").checked }),
  });
  loadHubOverview();
  refreshStatus();
}

async function runHubRtk() {
  const subcommand = document.getElementById("rtkCmdInput").value.trim();
  const out = document.getElementById("rtkOutput");
  try {
    const res = await api("/api/hub/rtk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subcommand }),
    });
    out.textContent = res.output || "(no output)";
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

// --- AirLLM Heavy Local Runner ---
async function loadAirllmStatus() {
  try {
    const s = await api("/api/airllm/status");
    const chip = document.getElementById("airllmStatusChip");
    if (chip) chip.textContent = s.available ? "AirLLM 4.0.1 (MLX): Ready" : "AirLLM: Unavailable";
    const list = document.getElementById("airllmLocalModels");
    if (list) {
      list.innerHTML = s.local_models.length
        ? s.local_models.map((m) => `<div class="file-item"><span><strong>${m.name}</strong> (${m.size_gb} GB)</span><button class="btn-sm btn-ghost" onclick="document.getElementById('airllmModelPath').value='${m.path}'">Select</button></div>`).join("")
        : '<div class="muted">No AirLLM models downloaded yet. Recommended: ' + s.recommended_repos.join(", ") + "</div>";
    }
  } catch (e) {}
}

async function downloadAirllmModel() {
  const repo_id = document.getElementById("airllmRepoInput").value.trim();
  if (!repo_id) return;
  const out = document.getElementById("airllmOutput");
  out.textContent = `Downloading ${repo_id} into models/airllm/ (this may take several minutes)...`;
  try {
    const res = await api("/api/airllm/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repo_id }),
    });
    out.textContent = `Downloaded to: ${res.local_path}`;
    document.getElementById("airllmModelPath").value = res.local_path;
    loadAirllmStatus();
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

async function runAirllmPrompt() {
  const model = document.getElementById("airllmModelPath").value.trim();
  const prompt = document.getElementById("airllmPrompt").value.trim();
  if (!model || !prompt) return;
  const out = document.getElementById("airllmOutput");
  out.textContent = "Unloading Ollama & streaming layers from SSD via AirLLM MLX...";
  try {
    const res = await api("/api/airllm/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model, prompt, max_new_tokens: 64 }),
    });
    out.textContent = `[${res.backend} • ${res.wall_time_sec}s]\n\n${res.response}`;
  } catch (e) { out.textContent = `Error: ${e.message}`; }
}

// Boot
refreshStatus();
loadStartupModules();
loadNecCases();
loadNecWorkflows();
loadVaultDocs();
loadAdapters();
loadHubOverview();
loadAirllmStatus();

async function runNecBattlePack() {
  const out = document.getElementById("necOutput");
  const prompt = (document.getElementById("necPrompt").value || "").trim() || "Campus E-Cell activation & venture growth plan";
  const sel = document.getElementById("necCaseSelect");
  const title = sel && sel.selectedOptions.length ? sel.selectedOptions[0].text : "NEC Venture Battle Pack";
  if (out) out.innerHTML = "Building 1-Click Battle Pack (RAG + Finance XLSX + PPTX + Judge Q&A)...";
  try {
    const res = await api("/api/nec/battle-pack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, prompt, track: "advanced" }),
    });
    const qaHtml = (res.qa_rebuttals || []).map((item) => `<li><strong>${item.q}</strong><br/>${item.a}</li>`).join("");
    if (out) {
      out.innerHTML = `<h3>Battle Pack Ready: ${res.title}</h3>
        <p class="mt-12">
          <a href="/api/outputs/download?path=${encodeURIComponent(res.pptx_path)}">[Download PPTX (${res.slide_count} slides)]</a> &nbsp;
          <a href="/api/outputs/download?path=${encodeURIComponent(res.xlsx_path)}">[Download Financial XLSX]</a>
        </p>
        <p class="mt-12">Vault citations used: <strong>${res.citations_used}</strong></p>
        <h4 class="mt-12">Rapid-Fire Judge Q&amp;A</h4>
        <ul>${qaHtml}</ul>`;
    }
    if (typeof loadRecentFiles === "function") loadRecentFiles();
  } catch (e) {
    if (out) out.innerHTML = `Error: ${e.message}`;
  }
}

async function onHudBackendOrModelChange() {
  const backend = document.getElementById("hudBackendSelect")?.value || "ollama";
  const model = document.getElementById("hudModelSelect")?.value || "";
  const airllmInput = document.getElementById("askAirllmPath");
  if (airllmInput) {
    airllmInput.classList.toggle("hidden", backend !== "airllm");
  }
  if (model) {
    try {
      await api("/api/models/switch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ backend, model }),
      });
    } catch (e) {
      console.error("Model switch error:", e);
    }
  }
}

async function loadModelsCookbook() {
  const bar = document.getElementById("cookbookBudgetBar");
  const wrap = document.getElementById("cookbookTableWrap");
  try {
    const c = await api("/api/models/cookbook");
    if (bar) {
      bar.textContent = `System RAM: ${c.system.ram_used_gb} / ${c.system.ram_total_gb} GB (${c.system.ram_percent}%) | Safe Model Budget: ${c.ram_budget_gb} GB | Active: ${c.active_model}`;
    }
    if (wrap && Array.isArray(c.cookbook)) {
      wrap.innerHTML = `<table><thead><tr><th>Model</th><th>Role</th><th>Est. RAM</th><th>Status</th></tr></thead><tbody>` +
        c.cookbook.map((m) => `<tr><td>${escapeHtml(m.model || m.name || "")}</td><td>${escapeHtml(m.role || m.use_case || "")}</td><td>${escapeHtml(String(m.ram_gb || m.size_gb || "--"))} GB</td><td>${m.installed ? "Installed" : "Available"}</td></tr>`).join("") +
        `</tbody></table>`;
    }
  } catch (e) {
    if (bar) bar.textContent = `Cookbook error: ${e.message}`;
  }
}

// --- Studio Tab (Universe Decks, Reality Finance, Decision Matrix, NEC Command Center) ---
function _showOut(id, html) {
  const el = document.getElementById(id);
  el.classList.remove("hidden");
  el.innerHTML = `<div class="muted" style="margin-bottom:8px;">${new Date().toLocaleTimeString()}</div>` + html;
}

async function studioBuildStory(render) {
  const out = document.getElementById("studioDeckOutput");
  out.classList.remove("hidden");
  out.innerHTML = '<div class="muted">Generating story spec via local model…</div>';
  try {
    const spec = await api("/api/universe/story", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: document.getElementById("studioDeckTitle").value,
        concept: document.getElementById("studioDeckConcept").value,
        purpose: document.getElementById("studioDeckPurpose").value,
        audience: document.getElementById("studioDeckAudience").value,
        industry: document.getElementById("studioDeckIndustry").value,
        duration_minutes: parseInt(document.getElementById("studioDeckDuration").value) || 10,
        use_llm: true,
      }),
    });
    if (!render) {
      const slides = (spec.slides || []).map((s) => `<li><strong>${escapeHtml(s.title)}</strong> — ${(s.bullets || []).map(escapeHtml).join("; ")}</li>`).join("");
      _showOut("studioDeckOutput", `<h4>${escapeHtml(spec.title || "Story Spec")}</h4><p class="muted">Theme: ${escapeHtml(spec.theme_id || "")} | ${escapeHtml(spec.audience || "")}</p><ul>${slides}</ul>`);
      return;
    }
    spec.theme_id = "paper_ink";
    out.innerHTML = '<div class="muted">Rendering themed PPTX…</div>';
    const res = await api("/api/universe/render", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(spec),
    });
    const fp = res.filepath || res.path || "";
    _showOut("studioDeckOutput",
      `<h4>Deck rendered</h4><p>${escapeHtml(fp)}</p>
       <div class="row-actions">
         <a class="btn-primary" href="/api/outputs/download?path=${encodeURIComponent(fp)}">Download .pptx</a>
         <button class="btn-ghost" onclick="studioOpenPptx('${escapeHtml(fp)}')">Open in PowerPoint</button>
       </div>`);
  } catch (e) { _showOut("studioDeckOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

async function studioOpenPptx(fp) {
  try { await api("/api/presentations/open", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filepath: fp }) }); }
  catch (e) { alert("Open failed: " + e.message); }
}

async function studioGenerateImage() {
  const prompt = (document.getElementById("studioImgPrompt")?.value || "").trim();
  if (!prompt) return;
  const w = parseInt(document.getElementById("studioImgWidth")?.value || "768", 10);
  const h = parseInt(document.getElementById("studioImgHeight")?.value || "512", 10);
  _showOut("studioImgOutput", `<div class="muted">Generating local MLX image (Z-Image-Turbo 4-bit)...</div>`);
  try {
    const res = await api("/api/images/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, width: w, height: h, steps: 8 }),
    });
    _showOut(
      "studioImgOutput",
      `<h4>Generated Visual (${escapeHtml(res.model || "z-image-turbo-4bit")} • ${res.elapsed_s || 0}s)</h4>
       <p class="muted" style="font-size:12px">Saved: <code>${escapeHtml(res.output || "")}</code></p>
       <img src="${escapeHtml(res.image_url || "")}" alt="Generated Visual" style="max-width:100%;border-radius:10px;margin-top:8px;" />`
    );
  } catch (e) {
    _showOut("studioImgOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`);
  }
}

async function studioRealityFinance() {
  const out = document.getElementById("studioRealityOutput");
  out.classList.remove("hidden"); out.innerHTML = '<div class="muted">Running 36-month stress model…</div>';
  try {
    const d = await api("/api/finance/reality-model", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        business_name: document.getElementById("rfName").value,
        months: parseInt(document.getElementById("rfMonths").value) || 36,
        initial_cash: parseFloat(document.getElementById("rfCash").value) || 500000,
        monthly_leads: parseFloat(document.getElementById("rfLeads").value) || 120,
        conversion_rate: parseFloat(document.getElementById("rfConv").value) || 0.3,
        price_per_unit: parseFloat(document.getElementById("rfPrice").value) || 1400,
        monthly_churn_rate: parseFloat(document.getElementById("rfChurn").value) || 0.055,
        export_xlsx: false,
      }),
    });
    const s = d.model.summary || {};
    const rows = ["total_revenue","total_net_profit","ending_cash","gross_margin_pct","ltv_cac_ratio","payback_months","breakeven_units_monthly","min_cash_month"]
      .map((k) => `<tr><td>${k.replace(/_/g," ")}</td><td><strong>${escapeHtml(String(s[k] ?? "—"))}</strong></td></tr>`).join("");
    const scen = (d.scenarios || []).map((sc) => `<tr><td>${escapeHtml(sc.name || sc.scenario || "")}</td><td>${escapeHtml(String(sc.total_revenue ?? sc.revenue ?? ""))}</td><td>${escapeHtml(String(sc.total_net_profit ?? sc.net_profit ?? ""))}</td><td>${escapeHtml(String(sc.ending_cash ?? ""))}</td></tr>`).join("");
    _showOut("studioRealityOutput",
      `<h4>Reality Model — ${escapeHtml(d.model.inputs?.business_name || "")}</h4>
       <table><thead><tr><th>Metric</th><th>Value</th></tr></thead><tbody>${rows}</tbody></table>
       ${scen ? `<h4 style="margin-top:12px">Scenarios</h4><table><thead><tr><th>Scenario</th><th>Revenue</th><th>Net Profit</th><th>Ending Cash</th></tr></thead><tbody>${scen}</tbody></table>` : ""}`);
  } catch (e) { _showOut("studioRealityOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

async function studioDecisionMatrix() {
  const out = document.getElementById("studioMatrixOutput");
  out.classList.remove("hidden"); out.innerHTML = '<div class="muted">Ranking strategies…</div>';
  try {
    const d = await api("/api/strategy/decision-matrix", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const rows = (d.ranked_strategies || []).map((s, i) => `<tr><td>${i+1}</td><td>${escapeHtml(s.name)}</td><td>${escapeHtml(String(s.weighted_score))}</td><td>${escapeHtml(s.summary || "")}</td></tr>`).join("");
    _showOut("studioMatrixOutput",
      `<h4>Winner: ${escapeHtml(d.winner?.name || "")}</h4>
       <p class="muted">${escapeHtml(d.why_winner_wins || "")}</p>
       <table><thead><tr><th>#</th><th>Strategy</th><th>Score</th><th>Summary</th></tr></thead><tbody>${rows}</tbody></table>
       <p class="muted" style="margin-top:8px"><strong>Could fail if:</strong> ${(d.winner?.failure_modes || []).map(escapeHtml).join("; ")}</p>`);
  } catch (e) { _showOut("studioMatrixOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

async function studioNecJudge() {
  const out = document.getElementById("studioNecOutput");
  out.classList.remove("hidden"); out.innerHTML = '<div class="muted">Judge evaluating…</div>';
  try {
    const d = await api("/api/nec/command-center/judge-evaluate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scenario_title: document.getElementById("ccTitle").value,
        scenario_prompt: document.getElementById("ccPrompt").value,
        submission_text: document.getElementById("ccSubmission").value,
        use_llm: true,
      }),
    });
    _showOut("studioNecOutput", `<h4>Judge Evaluation</h4><pre style="white-space:pre-wrap;font-size:12.5px">${escapeHtml(JSON.stringify(d, null, 2).slice(0, 4000))}</pre>`);
  } catch (e) { _showOut("studioNecOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

async function studioNecEcell() {
  const out = document.getElementById("studioNecOutput");
  out.classList.remove("hidden"); out.innerHTML = '<div class="muted">Computing ops P&amp;L…</div>';
  try {
    const d = await api("/api/nec/command-center/ecell-ops", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_name: document.getElementById("ccTitle").value, expected_footfall: 2500 }),
    });
    _showOut("studioNecOutput", `<h4>E-Cell Ops Model</h4><pre style="white-space:pre-wrap;font-size:12.5px">${escapeHtml(JSON.stringify(d, null, 2).slice(0, 4000))}</pre>`);
  } catch (e) { _showOut("studioNecOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

async function studioNecRotate() {
  const out = document.getElementById("studioNecOutput");
  out.classList.remove("hidden"); out.innerHTML = '<div class="muted">Rotating roles…</div>';
  try {
    const d = await api("/api/nec/command-center/team/rotate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ increment: true }) });
    _showOut("studioNecOutput", `<h4>Team Rotation</h4><pre style="white-space:pre-wrap;font-size:12.5px">${escapeHtml(JSON.stringify(d, null, 2).slice(0, 4000))}</pre>`);
  } catch (e) { _showOut("studioNecOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

async function studioNecOverview() {
  const out = document.getElementById("studioNecOutput");
  out.classList.remove("hidden"); out.innerHTML = '<div class="muted">Loading overview…</div>';
  try {
    const d = await api("/api/nec/command-center/overview");
    const modes = Object.entries(d.restriction_modes || {}).map(([k, m]) => `<tr><td>${escapeHtml(m.label || k)}</td><td>${m.ai_allowed ? "AI allowed" : "No AI"} | ${m.internet_allowed ? "Net" : "Offline"}</td></tr>`).join("");
    _showOut("studioNecOutput", `<h4>Command Center Overview</h4><table><thead><tr><th>Restriction Mode</th><th>Rules</th></tr></thead><tbody>${modes}</tbody></table>`);
  } catch (e) { _showOut("studioNecOutput", `<div style="color:var(--danger)">Error: ${escapeHtml(e.message)}</div>`); }
}

// Mark app as open on any page load (browser or GUI webview).
fetch("/api/system/presence", { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"state":"open"}' }).catch(() => {});
