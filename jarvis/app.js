"use strict";

const connectionStatus = document.getElementById("connection-status");
const authPanel = document.getElementById("auth-panel");
const backendUrlInput = document.getElementById("backend-url");
const passcodeInput = document.getElementById("access-passcode");
const connectBtn = document.getElementById("connect-btn");
const disconnectBtn = document.getElementById("disconnect-btn");
const authStatus = document.getElementById("auth-status");

const memoryPanel = document.getElementById("memory-panel");
const memoryCountEl = document.getElementById("memory-count");
const memoryInput = document.getElementById("memory-input");
const saveFactBtn = document.getElementById("save-fact-btn");
const saveRuleBtn = document.getElementById("save-rule-btn");
const memoryStatus = document.getElementById("memory-status");
const memoryList = document.getElementById("memory-list");

const orchestraPanel = document.getElementById("orchestra-panel");
const orchestraVerify = document.getElementById("orchestra-verify");
const orchestraStatus = document.getElementById("orchestra-status");
const orchestraAgents = document.getElementById("orchestra-agents");
const orchestraQueue = document.getElementById("orchestra-queue");

const instruction = document.getElementById("instruction");
const sendBtn = document.getElementById("send-instruction");
const researchBtn = document.getElementById("research-btn");
const improveBtn = document.getElementById("improve-btn");
const copyBtn = document.getElementById("copy-instruction");
const instructionStatus = document.getElementById("instruction-status");

const decisionsList = document.getElementById("decisions-list");
const resultsList = document.getElementById("results-list");
const workList = document.getElementById("work-list");

// Strictly in-memory session state.
let session = {
  baseUrl: "",
  token: "",
  busy: false,
  githubConnected: false,
};

function isValidBackendUrl(raw) {
  try {
    const parsed = new URL(raw);
    if (parsed.protocol === "https:") return true;
    return parsed.protocol === "http:" && (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost");
  } catch {
    return false;
  }
}

function defaultBaseUrl() {
  if (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost" || window.location.hostname.endsWith(".run.app")) {
    return window.location.origin;
  }
  if (window.location.hostname === "carlosvergaradelrio.online" || window.location.hostname === "www.carlosvergaradelrio.online") {
    return "https://jarvis-backend-3x2dlbf2pa-uc.a.run.app";
  }
  return "";
}

backendUrlInput.value = defaultBaseUrl();

function updateButtons() {
  const hasText = Boolean(instruction.value.trim());
  copyBtn.disabled = !hasText;
  sendBtn.disabled = !hasText || session.busy;
  sendBtn.textContent = hasText && !session.token ? "Iniciar sesión para enviar" : "Enviar";
  if (researchBtn) researchBtn.disabled = !hasText || !session.token || session.busy;
  improveBtn.disabled = !hasText || !session.token || session.busy;
}

function setAuthMessage(text, isError) {
  authStatus.textContent = text;
  authStatus.className = isError ? "status-error" : "";
}

function setInstructionMessage(text, isError) {
  instructionStatus.textContent = text;
  instructionStatus.className = isError ? "status-error" : "";
}

function setMemoryMessage(text, isError) {
  memoryStatus.textContent = text;
  memoryStatus.className = isError ? "status-error" : "";
}

function clearAndAppendText(container, items, emptyText, renderItem) {
  container.replaceChildren();
  if (!Array.isArray(items) || items.length === 0) {
    const p = document.createElement("p");
    p.textContent = emptyText;
    container.appendChild(p);
    return;
  }
  if (container !== decisionsList && container !== workList) {
    for (const item of items) container.appendChild(renderItem(item));
    return;
  }
  const themes = [
    ["Salud y HealthEye", /healtheye|health.?ai|hospital|quirúrg|pabellón|clínic|imagenolog|efra[ií]n|colchagua|IMG-|DEIS|prestaciones de salud/i],
    ["Consultoría y clientes", /estadio|dominga|higuera|ruta de la fruta|avo.?1|ciee|nuvian|kdm|consultor/i],
    ["Carrera y actividad académica", /curr[ií]cul|\bcv\b|postulaci|acad[eé]mic|docencia/i],
    ["Asistente personal JARVIS", /jarvis|pmoa|coipo|orquest|agente|automejor/i],
    ["Herramientas e infraestructura", /cloud|deploy|github|api|token|hostinger|workflow|seguridad|infraestructura/i]
  ];
  const groups = new Map();
  for (const item of items) {
    const project = typeof item.project === "string" && item.project.trim();
    const objective = typeof item.objective === "string" && item.objective.trim();
    const theme = themes.find(([, pattern]) => pattern.test(item.title || ""))?.[0];
    const label = [project || theme || "Otros asuntos", objective].filter(Boolean).join(" · ");
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(item);
  }
  const overview = document.createElement("p");
  overview.textContent = groups.size + " áreas · " + items.length + " asuntos registrados. Máximo cinco asuntos visibles por grupo.";
  container.appendChild(overview);
  for (const [name, entries] of groups) {
    const group = document.createElement("details"); group.className = "project-group";
    const heading = document.createElement("summary"); heading.textContent = name + " (" + entries.length + ")";
    group.appendChild(heading);
    const content = document.createElement("div"); group.appendChild(content);
    let page = 0;
    const pager = document.createElement("div"); pager.className = "card-actions";
    const prev = document.createElement("button"); prev.type = "button"; prev.className = "secondary"; prev.textContent = "Anteriores";
    const next = document.createElement("button"); next.type = "button"; next.className = "secondary"; next.textContent = "Siguientes";
    const status = document.createElement("span"); status.setAttribute("role", "status");
    const showPage = () => {
      const from = page * 5, to = Math.min(from + 5, entries.length);
      content.replaceChildren(...entries.slice(from, to).map(renderItem));
      prev.disabled = from === 0;
      next.disabled = to === entries.length;
      status.textContent = (from + 1) + "–" + to + " de " + entries.length;
    };
    prev.addEventListener("click", () => { if (page > 0) { page--; showPage(); } });
    next.addEventListener("click", () => { if ((page + 1) * 5 < entries.length) { page++; showPage(); } });
    pager.append(prev, status, next);
    group.appendChild(pager);
    pager.hidden = entries.length <= 5;
    group.addEventListener("toggle", () => { if (group.open && !content.firstChild) showPage(); });
    container.appendChild(group);
  }
}

async function triggerGithubAction(action, itemId, comment = "") {
  if (!session.token) return;
  try {
    const res = await apiRequest("/api/github/action", {
      method: "POST",
      body: JSON.stringify({ action, item_id: itemId, comment }),
    });
    clearAndAppendText(
      decisionsList,
      res.decisions,
      "No hay decisiones pendientes.",
      renderDecision
    );
    clearAndAppendText(
      workList,
      res.work_items,
      "No hay trabajos activos registrados.",
      renderWork
    );
    setInstructionMessage(`Acción de GitHub ejecutada con éxito.`, false);
  } catch (err) {
    setInstructionMessage(`Error: ${err.message}`, true);
  }
}

function renderDecision(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const meta = document.createElement("div");
  meta.className = "item-meta";
  meta.textContent = `${item.id || "DEC"}`;

  const title = document.createElement("p");
  title.textContent = item.title || "";

  card.append(meta, title);

  const explanation = document.createElement("p");
  explanation.className = "item-explanation";
  const explainBtn = document.createElement("button");
  explainBtn.type = "button";
  explainBtn.className = "secondary";
  explainBtn.textContent = "Explicar y recomendar";
  explainBtn.addEventListener("click", () => {
    let feedback = card.querySelector(".context-feedback");
    if (!feedback) { feedback = document.createElement("p"); feedback.className = "context-feedback"; feedback.setAttribute("role","status"); card.appendChild(feedback); }
    if (!session.token) { feedback.textContent = "Conéctate a JARVIS para obtener una recomendación."; authPanel.open = true; return; }
    if (session.busy) { feedback.textContent = "JARVIS está ocupado. Intenta de nuevo en un momento."; return; }
    session.busy = true; updateButtons(); explainBtn.disabled = true;
    feedback.textContent = "Analizando asunto…";
    apiRequest("/api/ask", {method:"POST",body:JSON.stringify({prompt:"Explica en español claro el propósito y recomienda la mejor decisión ejecutiva para este registro: "+JSON.stringify(item)})})
      .then(data => { if (!data.result || !data.result.answer) throw new Error("Sin respuesta del servidor"); feedback.textContent = ""; card.appendChild(renderResult(data.result)); })
      .catch(err => { feedback.textContent = "No se pudo obtener la explicación: "+err.message; })
      .finally(() => { session.busy = false; explainBtn.disabled = false; updateButtons(); });
  });
  card.appendChild(explainBtn);
  explanation.textContent = "Haz clic en explicar para ver la recomendación y detalles de JARVIS.";
  card.appendChild(explanation);

  if (item.url && item.url.startsWith("https://")) {
    const link = document.createElement("a");
    link.href = item.url;
    link.textContent = "Ver en enlace externo";
    card.appendChild(link);
  }

  if (session.token && session.githubConnected && item.id) {
    const actions = document.createElement("div");
    actions.className = "card-actions";

    if (itemType.startsWith("PR-")) {
      const approveBtn = document.createElement("button");
      approveBtn.type = "button";
      approveBtn.className = "secondary compact";
      approveBtn.textContent = "Aprobar propuesta";
      approveBtn.addEventListener("click", () => {
        if (confirm("¿Estás seguro de aprobar esta propuesta PMOA / revisión de PR?")) {
          triggerGithubAction("approve", item.id);
        }
      });

      const mergeBtn = document.createElement(
        "button"
      );
      mergeBtn.type = "button";
      mergeBtn.className = "secondary compact";
      mergeBtn.textContent = "Fusionar PR";
      mergeBtn.addEventListener("click", () => {
        if (confirm("¿Estás seguro de fusionar este Pull Request en el repositorio?")) {
          triggerGithubAction("merge", item.id);
        }
      });
      actions.append(approveBtn, mergeBtn);
    } else if (itemType.startsWith("RUN-")) {
      const cancelRunBtn = document.createElement("button");
      cancelRunBtn.type = "button";
      cancelRunBtn.className = "secondary compact";
      cancelRunBtn.textContent = "Cancelar ejecución";
      cancelRunBtn.addEventListener("click", () => {
        if (confirm("¿Estás seguro de cancelar esta ejecución?")) {
          triggerGithubAction("cancel_run", item.id);
        }
      });
      actions.appendChild(cancelRunBtn);
    } else {
      const approveBtn = document.createElement("button");
      approveBtn.type = "button";
      approveBtn.className = "secondary compact";
      approveBtn.textContent = "Aprobar propuesta";
      approveBtn.addEventListener("click", () => {
        if (confirm("¿Estás seguro de aprobar esta propuesta?")) {
          triggerGithubAction("approve", item.id);
        }
      });
      const rejectBtn = document.createElement("button");
      rejectBtn.type = "button";
      rejectBtn.className = "secondary compact";
      rejectBtn.textContent = "Rechazar propuesta";
      rejectBtn.addEventListener("click", () => {
        if (confirm("¿Estás seguro de rechazar esta propuesta?")) {
          triggerGithubAction("reject", item.id);
        }
      });
      actions.append(approveBtn, rejectBtn);
    }

    card.appendChild(actions);
  } else if (item.id) {
    const note = document.createElement("p");
    note.className = "item-meta";
    note.textContent = "Acción no disponible: Conecta GitHub y autentícate para operar.";
    card.appendChild(note);
  }

  return card;
}

function renderResult(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const meta = document.createElement("div");
  meta.className = "item-meta";
  meta.textContent = item.created_at || "Ahora";
  const promptEl = document.createElement("strong");
  promptEl.textContent = item.prompt || "Respuesta de JARVIS";
  promptEl.title = item.prompt || "";
  const answerEl = document.createElement("p");
  answerEl.className = "item-answer";
  answerEl.textContent = item.answer || "";

  const actions = document.createElement("div");
  actions.className = "card-actions";
  const copyAnsBtn = document.createElement("button");
  copyAnsBtn.type = "button";
  copyAnsBtn.className = "secondary compact";
  copyAnsBtn.textContent = "Copiar";
  copyAnsBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(item.answer || "");
      copyAnsBtn.textContent = "Copiado";
      setTimeout(() => { copyAnsBtn.textContent = "Copiar"; }, 1500);
    } catch {
      setInstructionMessage("No se pudo copiar al portapapeles.", true);
    }
  });

  const rememberBtn = document.createElement("button");
  rememberBtn.type = "button";
  rememberBtn.className = "secondary compact";
  rememberBtn.textContent = "Recordar";
  rememberBtn.addEventListener("click", async () => {
    const summary = `${item.prompt || ""}: ${(item.answer || "").slice(0, 240)}`.trim();
    if (!summary || !session.token) return;
    try {
      const memRes = await apiRequest("/api/memory", {
        method: "POST",
        body: JSON.stringify({ kind: "fact", category: "resultado", text: summary }),
      });
      renderMemoryPanel(memRes.permanent_rules || [], memRes.facts || []);
      rememberBtn.textContent = "Guardado";
      rememberBtn.disabled = true;
    } catch (err) {
      setMemoryMessage(`Error al guardar: ${err.message}`, true);
    }
  });

  const reply = document.createElement("textarea");
  reply.rows = 3;
  reply.placeholder = "Responde a JARVIS o pide un cambio…";
  reply.setAttribute("aria-label", "Tu respuesta a JARVIS");
  const respond = (value) => {
    if (!value.trim() || session.busy || !session.token) {
      setInstructionMessage("Conecta JARVIS o espera la respuesta anterior.", true);
      return;
    }
    instruction.value = "Contexto de la conversación: " + (item.prompt || "") + "\nRespuesta anterior: " + (item.answer || "") + "\nMi respuesta: " + value;
    updateButtons();
    sendBtn.click();
  };
  const choices = document.createElement("div");
  choices.className = "card-actions";
  for (const value of ["Sí", "No", "Modificar"]) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = value;
    button.className = "secondary";
    button.addEventListener("click", () => value === "Modificar" ? reply.focus() : respond(value));
    choices.append(button);
  }
  const replyBtn = document.createElement("button");
  replyBtn.type = "button";
  replyBtn.textContent = "Enviar respuesta";
  replyBtn.addEventListener("click", () => respond(reply.value));
  if ((item.answer || "").includes("?")) card.append(meta, promptEl, answerEl, choices, reply, replyBtn);
  else card.append(meta, promptEl, answerEl, reply, replyBtn);
  actions.append(copyAnsBtn, rememberBtn);
  card.append(actions);
  return card;
}

function renderWork(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const meta = document.createElement("div");
  meta.className = "item-meta";
  meta.textContent = `${item.id || "PMOA"}`;

  const title = document.createElement("p");
  title.textContent = item.title || "";

  card.append(meta, title);

  const explanation = document.createElement("p");
  explanation.className = "item-explanation";
  const explainBtn = document.createElement("button");
  explainBtn.type = "button";
  explainBtn.className = "secondary";
  explainBtn.textContent = "Explicar y recomendar";
  explainBtn.addEventListener("click", () => {
    let feedback = card.querySelector(".context-feedback");
    if (!feedback) { feedback = document.createElement("p"); feedback.className = "context-feedback"; feedback.setAttribute("role","status"); card.appendChild(feedback); }
    if (!session.token) { feedback.textContent = "Conéctate a JARVIS para obtener una recomendación."; authPanel.open = true; return; }
    if (session.busy) { feedback.textContent = "JARVIS está ocupado. Intenta más tarde."; return; }
    session.busy = true; updateButtons(); explainBtn.disabled = true;
    feedback.textContent = "Analizando objetivo…";
    apiRequest("/api/ask", {method:"POST",body:JSON.stringify({prompt:"Explica en español claro el objetivo y recomienda los pasos clave para este asunto: "+JSON.stringify(item)})})
      .then(data => { if (!data.result || !data.result.answer) throw new Error("Sin respuesta"); feedback.textContent = ""; card.appendChild(renderResult(data.result)); })
      .catch(err => { feedback.textContent = "Error: "+err.message; })
      .finally(() => { session.busy = false; explainBtn.disabled = false; updateButtons(); });
  });
  card.appendChild(explainBtn);
  explanation.textContent = "Haz clic para consultar la recomendación estratégica de este asunto.";
  card.appendChild(explanation);

  if (item.url && item.url.startsWith("https://")) {
    const link = document.createElement("a");
    link.href = item.url;
    link.textContent = "Ver detalles";
    card.appendChild(link);
  }
  return card;
}

function renderMemoryPanel(rules, facts) {
  const safeRules = Array.isArray(rules) ? rules : [];
  const safeFacts = Array.isArray(facts) ? facts : [];
  memoryCountEl.textContent = String(safeRules.length + safeFacts.length);
  memoryList.replaceChildren();

  safeRules.forEach((ruleText, index) => {
    const row = document.createElement("div");
    row.className = "memory-row";
    const span = document.createElement("span");
    span.textContent = `[Regla] ${ruleText}`;
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "secondary compact";
    delBtn.textContent = "Quitar";
    delBtn.addEventListener("click", () => deleteMemory({ rule_index: index }));
    row.append(span, delBtn);
    memoryList.appendChild(row);
  });

  [...safeFacts].reverse().forEach((fact) => {
    const row = document.createElement("div");
    row.className = "memory-row";
    const span = document.createElement("span");
    span.textContent = `[${fact.category || "hecho"}] ${fact.text || ""}`;
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "secondary compact";
    delBtn.textContent = "Quitar";
    delBtn.addEventListener("click", () => deleteMemory({ id: fact.id }));
    row.append(span, delBtn);
    memoryList.appendChild(row);
  });
}

async function deleteMemory(selector) {
  try {
    const res = await apiRequest("/api/memory/delete", {
      method: "POST",
      body: JSON.stringify(selector),
    });
    renderMemoryPanel(res.permanent_rules || [], res.facts || []);
    setMemoryMessage("Memoria actualizada.", false);
  } catch (err) {
    setMemoryMessage(`Error: ${err.message}`, true);
  }
}

function applyServerState(data) {
  session.githubConnected = Boolean(data.github_connected);
  clearAndAppendText(
    decisionsList,
    data.decisions,
    "No hay decisiones pendientes.",
    renderDecision
  );
  const results = Array.isArray(data.results) ? [...data.results].reverse() : [];
  clearAndAppendText(
    resultsList,
    results,
    "Aún no hay respuestas en esta sesión.",
    renderResult
  );
  clearAndAppendText(
    workList,
    data.work_items,
    "No hay trabajos activos registrados.",
    renderWork
  );
  renderMemoryPanel(data.memory_rules || [], data.memory_facts || []);
}

async function apiRequest(path, options = {}) {
  const url = session.baseUrl.replace(/\/+$/, "") + path;
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (session.token) {
    headers.Authorization = `Bearer ${session.token}`;
  }
  const response = await fetch(url, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new Error(data.error || `HTTP ${response.status}`);
    err.status = response.status;
    throw err;
  }
  return data;
}

function renderOrchestra(orchestra) {
  orchestraAgents.replaceChildren(...orchestra.agents.map(agent => {
    const row = document.createElement("li");
    const label = document.createElement("label");
    label.textContent = agent.name + " ";
    const select = document.createElement("select");
    for (const mode of ["OFF", "AUTO", "ON"]) {
      select.add(new Option(mode, mode, false, agent.mode === mode));
    }
    select.addEventListener("change", () => refreshOrchestra({
      action: "update_agent", agent_id: agent.id, mode: select.value,
    }));
    label.append(select);
    const connection = agent.connection === "verified"
      ? "Última ejecución verificada · Sin costo adicional registrado"
      : "Conexión sin verificar · Cuota y costo desconocidos";
    row.append(label, " · " + connection);
    return row;
  }));
  orchestraQueue.replaceChildren(...orchestra.queue.map(item => {
    const row = document.createElement("li");
    const statuses = { queued: "En cola", running: "En ejecución", completed: "Completado", blocked: "Bloqueado" };
    const link = document.createElement("a");
    link.href = "https://github.com/CarlosVergaraChile/coipo-auto/issues/" + encodeURIComponent(item.issue_number);
    link.textContent = "Asunto #" + item.issue_number;
    row.append(link, " · " + (statuses[item.status] || "Estado desconocido"));
    return row;
  }));
}

async function refreshOrchestra(action) {
  const token = session.token;
  if (!token || orchestraVerify.disabled) return;
  orchestraVerify.disabled = true;
  orchestraAgents.querySelectorAll("select").forEach(select => { select.disabled = true; });
  orchestraStatus.textContent = "Consultando la orquesta…";
  try {
    const response = await apiRequest("/api/orchestra", action ? {
      method: "POST", body: JSON.stringify(action),
    } : { method: "GET" });
    if (session.token !== token) return;
    renderOrchestra(response.orchestra);
    orchestraStatus.textContent = action ? "Modo guardado." : "Estado consultado.";
  } catch (error) {
    if (session.token !== token) return;
    orchestraAgents.replaceChildren();
    orchestraQueue.replaceChildren();
    orchestraStatus.textContent = error.message === "coordination_not_configured"
      ? "El almacén de coordinación está sin configurar."
      : "No se pudo comprobar el estado de la orquesta.";
  } finally {
    if (session.token === token) orchestraVerify.disabled = false;
  }
}

orchestraVerify.addEventListener("click", () => refreshOrchestra());

const rememberSession = document.getElementById("remember-session");
passcodeInput.addEventListener("keydown", event => {
  if (event.key === "Enter") connectBtn.click();
});
connectBtn.addEventListener("click", () => connect(false));

async function connect(resume) {
  const baseUrl = backendUrlInput.value.trim();
  const passcode = passcodeInput.value;
  if (!isValidBackendUrl(baseUrl)) {
    setAuthMessage("Ingresa una URL HTTPS válida del servidor privado.", true);
    return;
  }
  if (!resume && !passcode) {
    setAuthMessage("Ingresa tu clave de acceso.", true);
    return;
  }

  connectBtn.disabled = true;
  setAuthMessage("Conectando...", false);
  session.baseUrl = baseUrl;
  session.token = "";

  try {
    const login = await apiRequest(resume ? "/api/resume" : "/api/login", {
      credentials: baseUrl === defaultBaseUrl() ? "include" : "omit",
      method: "POST",
      body: JSON.stringify(resume ? {} : { passcode, remember: rememberSession.checked }),
    });
    if (!login.token) throw new Error("El servidor no confirmó la sesión.");
    passcodeInput.value = "";
    session.token = login.token;
    session.githubConnected = Boolean(login.github_connected);
    try {
      applyServerState(await apiRequest("/api/state", { method: "GET" }));
      setAuthMessage("Sesión activa.", false);
    } catch (err) {
      if (err.status === 401) throw err;
      setAuthMessage("Sesión activa. No pude cargar el panel inicial.", true);
    }

    connectionStatus.textContent = "Conectado al servidor privado.";
    connectionStatus.className = "availability connected";
    disconnectBtn.hidden = false;
    memoryPanel.hidden = false;
    orchestraPanel.hidden = false;
    orchestraVerify.disabled = false;
    refreshOrchestra();
    authPanel.open = false;
    if (instruction.value.trim()) {
      setInstructionMessage("Tu texto está listo. Pulsa Enviar para confirmarlo.", false);
      instruction.focus();
    }
  } catch (err) {
    session.token = "";
    if (resume && [401, 404].includes(err.status)) return;
    connectionStatus.textContent = "Sin conexión al servidor privado.";
    connectionStatus.className = "availability";
    memoryPanel.hidden = true;
    setAuthMessage(`Error de conexión: ${err.message}`, true);
  } finally {
    connectBtn.disabled = false;
    updateButtons();
  }
}

disconnectBtn.addEventListener("click", async () => {
  const logout = apiRequest("/api/logout", {method: "POST", credentials: "include", body: "{}"});
  session.token = "";
  session.githubConnected = false;
  pendingRequests.clear();
  passcodeInput.value = "";
  disconnectBtn.hidden = true;
  memoryPanel.hidden = true;
  orchestraPanel.hidden = true;
  orchestraAgents.replaceChildren();
  orchestraQueue.replaceChildren();
  orchestraStatus.textContent = "";
  connectionStatus.textContent = "Sesión cerrada.";
  connectionStatus.className = "availability";
  applyServerState({decisions: [], results: [], work_items: []});
  connectBtn.disabled = true;
  try {
    await logout;
    setAuthMessage("Desconectado.", false);
  } catch {
    connectionStatus.textContent = "Sesión local cerrada. No pude borrar la sesión del servidor. Borra las cookies antes de salir.";
  } finally {
    connectBtn.disabled = false;
  }
  updateButtons();
});

async function saveManualMemory(kind) {
  const text = memoryInput.value.trim();
  if (!text || !session.token) return;
  try {
    const res = await apiRequest("/api/memory", {
      method: "POST",
      body: JSON.stringify({ kind, category: kind === "rule" ? "regla" : "manual", text }),
    });
    memoryInput.value = "";
    renderMemoryPanel(res.permanent_rules || [], res.facts || []);
    setMemoryMessage("Guardado en memoria.", false);
  } catch (err) {
    setMemoryMessage(`Error: ${err.message}`, true);
  }
}

saveFactBtn.addEventListener("click", () => saveManualMemory("fact"));
saveRuleBtn.addEventListener("click", () => saveManualMemory("rule"));

instruction.addEventListener("input", () => {
  setInstructionMessage("", false);
  updateButtons();
});

const pendingRequests = new Map();
sendBtn.addEventListener("click", async () => {
  const prompt = instruction.value.trim();
  if (!prompt) return;
  if (!session.token) {
    authPanel.open = true;
    passcodeInput.focus();
    setAuthMessage("Ingresa tu clave. Tu texto se conservará.", false);
    return;
  }

  session.busy = true;
  updateButtons();
  setInstructionMessage("JARVIS está procesando tu solicitud…", false);

  try {
    if (!pendingRequests.has(prompt)) pendingRequests.set(prompt, crypto.randomUUID());
    const data = await apiRequest("/api/ask", {
      method: "POST",
      body: JSON.stringify({ prompt, request_id: pendingRequests.get(prompt) }),
    });
    if (!data.retryable) pendingRequests.delete(prompt);
    const current = Array.from(resultsList.querySelectorAll("article"));
    if (current.length === 0) resultsList.replaceChildren();
    resultsList.prepend(renderResult(data.result));
    if (Array.isArray(data.decisions)) {
      clearAndAppendText(decisionsList, data.decisions, "No hay decisiones pendientes.", renderDecision);
    }
    if (Array.isArray(data.work_items)) {
      clearAndAppendText(workList, data.work_items, "No hay trabajos activos registrados.", renderWork);
    }
    instruction.value = "";
    setInstructionMessage("Respuesta lista.", false);
  } catch (err) {
    if (err.status === 401) {
      session.token = "";
      disconnectBtn.hidden = true;
      memoryPanel.hidden = true;
      connectionStatus.textContent = "Sesión expirada. Vuelve a conectar.";
      connectionStatus.className = "availability";
    }
    setInstructionMessage(`Error: ${err.message}`, true);
  } finally {
    session.busy = false;
    updateButtons();
  }
});

if (researchBtn) {
  researchBtn.addEventListener("click", async () => {
    const prompt = instruction.value.trim();
    if (!prompt || !session.token) return;
    session.busy = true;
    updateButtons();
    setInstructionMessage("Investigando a fondo…", false);
    try {
      const data = await apiRequest("/api/research", {
        method: "POST",
        body: JSON.stringify({ prompt }),
      });
      resultsList.prepend(renderResult(data.result));
      instruction.value = "";
      setInstructionMessage("Investigación completada.", false);
    } catch (err) {
      setInstructionMessage(`Error: ${err.message}`, true);
    } finally {
      session.busy = false;
      updateButtons();
    }
  });
}

improveBtn.addEventListener("click", async () => {
  const prompt = instruction.value.trim();
  if (!prompt || !session.token) return;
  session.busy = true;
  updateButtons();
  setInstructionMessage("Mejorando JARVIS…", false);
  try {
    const data = await apiRequest("/api/improve", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    });
    resultsList.prepend(renderResult(data.result));
    if (Array.isArray(data.decisions)) {
      clearAndAppendText(decisionsList, data.decisions, "No hay decisiones pendientes.", renderDecision);
    }
    if (Array.isArray(data.work_items)) {
      clearAndAppendText(workList, data.work_items, "No hay trabajos activos registrados.", renderWork);
    }
    instruction.value = "";
    if (data.github_connected && Number.isInteger(data.issue?.number)) {
      setInstructionMessage(`Mejora registrada en GitHub: #${data.issue.number}.`, false);
    } else {
      setInstructionMessage("Plan generado, pero no se creó un asunto en GitHub.", true);
    }
  } catch (err) {
    setInstructionMessage(`Error: ${err.message}`, true);
  } finally {
    session.busy = false;
    updateButtons();
  }
});

copyBtn.addEventListener("click", async () => {
  const text = instruction.value.trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    setInstructionMessage("Copiado al portapapeles.", false);
  } catch {
    setInstructionMessage("No se pudo copiar.", true);
  }
});

updateButtons();

document.querySelectorAll("[data-job]").forEach(button => {
  button.addEventListener("click", () => {
    instruction.value = button.dataset.job;
    instruction.focus();
    updateButtons();
  });
});

if (defaultBaseUrl()) connect(true);
