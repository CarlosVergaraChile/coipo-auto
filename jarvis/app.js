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
  sendBtn.disabled = !hasText || !session.token || session.busy;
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
  const superseded = new Set(["ISSUE-53","ISSUE-52","ISSUE-51"]);
  items = items.filter(item => !superseded.has(item.id));
  const themes = [
    ["Salud y HealthEye", /healtheye|health.?ai|hospital|quirúrg|pabellón|clínic|imagenolog|efra[ií]n|colchagua|IMG-|DEIS|prestaciones de salud/i],
    ["Consultoría y clientes", /estadio|dominga|higuera|ruta de la fruta|avo.?1|ciee|nuvian|kdm|consultor/i],
    ["Carrera y actividad académica", /curr[ií]cul|\bcv\b|postulaci|acad[eé]mic|docencia/i],
    ["Asistente personal JARVIS", /jarvis|pmoa|coipo|orquest|agente|automejor/i],
    ["Herramientas e infraestructura", /cloud|deploy|github|api|token|hostinger|workflow|seguridad|infraestructura/i]
  ];
  const groups = new Map();
  for (const item of items) {
    const label = themes.find(([name,pattern]) => pattern.test(item.title || ""))?.[0] || "Otros asuntos por clasificar";
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(item);
  }
  const overview = document.createElement("p");
  overview.textContent = groups.size + " áreas · " + items.length + " asuntos registrados. Abre solo el área que te interesa.";
  container.appendChild(overview);
  for (const [name, entries] of groups) {
    const group = document.createElement("details"); group.className = "project-group";
    const heading = document.createElement("summary"); heading.textContent = name + " (" + entries.length + ")";
    group.appendChild(heading);
    const content = document.createElement("div"); group.appendChild(content);
    let shown = 0;
    const more = document.createElement("button"); more.type="button"; more.className="secondary";
    const next = () => {
      for (const item of entries.slice(shown, shown+5)) content.appendChild(renderItem(item));
      shown = Math.min(shown+5,entries.length);
      more.hidden = shown >= entries.length;
      more.textContent = "Ver más (" + (entries.length-shown) + ")";
    };
    more.addEventListener("click",next); group.appendChild(more);
    group.addEventListener("toggle",()=>{if(group.open && !shown) next();});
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
    setInstructionMessage(`Acción de GitHub (${action}) ejecutada con éxito.`, false);
  } catch (err) {
    setInstructionMessage(`Error en GitHub: ${err.message}`, true);
  }
}

function renderDecision(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const meta = document.createElement(
    "div"
  );
  meta.className = "item-meta";
  meta.textContent = `${item.id || "DEC"} · ${item.status || "pending"}`;

  const title = document.createElement("p");
  title.textContent = item.title || "";

  card.append(meta, title);

  // Explicación sencilla en español
  const explanation = document.createElement("p");
  explanation.className = "item-explanation";
  const itemType = (item.id || "").toUpperCase();
  const explainBtn = document.createElement("button");
  explainBtn.type = "button";
  explainBtn.className = "secondary";
  explainBtn.textContent = "Explícame y recomiéndame qué hacer";
  explainBtn.addEventListener("click", () => {
    let feedback = card.querySelector(".context-feedback");
    if (!feedback) { feedback = document.createElement("p"); feedback.className = "context-feedback"; feedback.setAttribute("role","status"); card.appendChild(feedback); }
    if (!session.token) { feedback.textContent = "Conéctate a JARVIS para obtener una recomendación."; authPanel.open = true; return; }
    if (session.busy) { feedback.textContent = "JARVIS está atendiendo otra solicitud. Intenta cuando termine."; return; }
    session.busy = true; updateButtons(); explainBtn.disabled = true;
    feedback.textContent = "JARVIS está analizando este asunto…";
    apiRequest("/api/ask", {method:"POST",body:JSON.stringify({prompt:"Explica en español sencillo el contexto, propósito y recomendación para este asunto. Resuelve las decisiones técnicas rutinarias sin consultarme. No inventes datos. Registro: "+JSON.stringify(item)})})
      .then(data => { if (!data.result || !data.result.answer) throw new Error("No se recibió una explicación"); feedback.textContent = ""; card.appendChild(renderResult(data.result)); })
      .catch(err => { feedback.textContent = "No pude obtener la recomendación: "+err.message; })
      .finally(() => { session.busy = false; explainBtn.disabled = false; updateButtons(); });
  });
  card.appendChild(explainBtn);
  explanation.textContent = "Registro técnico interno. No necesitas aprobarlo sin una explicación y recomendación de JARVIS.";
  card.appendChild(explanation);

  if (item.url && item.url.startsWith("https://")) {
    const link = document.createElement("a");
    link.href = item.url;
    link.textContent = "Revisar en GitHub";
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
  promptEl.textContent = "Respuesta de JARVIS";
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
  meta.textContent = `${item.id || "PMOA"} · ${item.status || ""}`;

  const title = document.createElement("p");
  title.textContent = item.title || "";

  card.append(meta, title);

  // Explicación sencilla en español
  const explanation = document.createElement("p");
  explanation.className = "item-explanation";
  const issueId = (item.id || "").toUpperCase();
  const explainBtn = document.createElement("button");
  explainBtn.type = "button";
  explainBtn.className = "secondary";
  explainBtn.textContent = "Explícame y recomiéndame qué hacer";
  explainBtn.addEventListener("click", () => {
    let feedback = card.querySelector(".context-feedback");
    if (!feedback) { feedback = document.createElement("p"); feedback.className = "context-feedback"; feedback.setAttribute("role","status"); card.appendChild(feedback); }
    if (!session.token) { feedback.textContent = "Conéctate a JARVIS para obtener una recomendación."; authPanel.open = true; return; }
    if (session.busy) { feedback.textContent = "JARVIS está atendiendo otra solicitud. Intenta cuando termine."; return; }
    session.busy = true; updateButtons(); explainBtn.disabled = true;
    feedback.textContent = "JARVIS está analizando este asunto…";
    apiRequest("/api/ask", {method:"POST",body:JSON.stringify({prompt:"Explica en español sencillo el contexto, propósito y recomendación para este asunto. Resuelve las decisiones técnicas rutinarias sin consultarme. No inventes datos. Registro: "+JSON.stringify(item)})})
      .then(data => { if (!data.result || !data.result.answer) throw new Error("No se recibió una explicación"); feedback.textContent = ""; card.appendChild(renderResult(data.result)); })
      .catch(err => { feedback.textContent = "No pude obtener la recomendación: "+err.message; })
      .finally(() => { session.busy = false; explainBtn.disabled = false; updateButtons(); });
  });
  card.appendChild(explainBtn);
  explanation.textContent = "Trabajo interno. No requiere que redactes comentarios técnicos.";
  card.appendChild(explanation);

  if (item.url && item.url.startsWith("https://")) {
    const link = document.createElement("a");
    link.href = item.url;
    link.textContent = "Ver en GitHub";
    card.appendChild(link);
  }

  if (session.token && session.githubConnected && item.id) {
    const actions = document.createElement("div");
    actions.className = "card-actions";

    const commentBtn = document.createElement("button");
    commentBtn.type = "button";
    commentBtn.className = "secondary compact";
    commentBtn.textContent = "Comentar";
    commentBtn.addEventListener("click", () => {
      const comment = prompt("Escribe el comentario para el Issue:");
      if (comment && comment.trim()) {
        triggerGithubAction("comment", item.id, comment.trim());
      }
    });

    const closeIssueBtn = document.createElement("button");
    closeIssueBtn.type = "button";
    closeIssueBtn.className = "secondary compact";
    closeIssueBtn.textContent = "Cerrar Issue";
    closeIssueBtn.addEventListener("click", () => {
      if (confirm("¿Estás seguro de cerrar este Issue permanentemente?")) {
        triggerGithubAction("close_issue", item.id);
      }
    });

    actions.append(commentBtn, closeIssueBtn);
    card.appendChild(actions);
  } else if (item.id) {
    const note = document.createElement("p");
    note.className = "item-meta";
    note.textContent = "Acción no disponible: Conecta GitHub y autentícate para comentar o cerrar.";
    card.appendChild(note);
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
    setMemoryMessage(`Error al borrar memoria: ${err.message}`, true);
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
    "Aún no hay respuestas de Gemini en esta sesión.",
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

connectBtn.addEventListener("click", async () => {
  const baseUrl = backendUrlInput.value.trim();
  const passcode = passcodeInput.value;
  if (!isValidBackendUrl(baseUrl)) {
    setAuthMessage("Ingresa una URL HTTPS válida del servidor privado.", true);
    return;
  }
  if (!passcode) {
    setAuthMessage("Ingresa tu clave de acceso.", true);
    return;
  }

  connectBtn.disabled = true;
  setAuthMessage("Verificando conexión...", false);
  session.baseUrl = baseUrl;
  session.token = "";

  try {
    const login = await apiRequest("/api/login", {
      method: "POST",
      body: JSON.stringify({ passcode }),
    });
    passcodeInput.value = "";
    session.token = login.token;
    session.githubConnected = Boolean(login.github_connected);
    const state = await apiRequest("/api/state", { method: "GET" });
    applyServerState(state);

    const caps = state.capabilities || {};
    const extras = ["Web"];
    if (caps.claude) extras.push("Claude");
    if (caps.openai) extras.push("OpenAI");
    if (caps.google_drive) extras.push("Drive");
    if (caps.onedrive) extras.push("OneDrive");
    if (caps.dropbox) extras.push("Dropbox");
    const ghNote = state.github_connected ? " · GitHub" : "";
    connectionStatus.textContent = login.gemini_configured
      ? `Conectado · Gemini + ${extras.join(" + ")}${ghNote}.`
      : "Conectado al servidor privado · Falta GEMINI_API_KEY en el servidor.";
    connectionStatus.className = "availability connected";
    disconnectBtn.hidden = false;
    memoryPanel.hidden = false;
    authPanel.open = false;
    setAuthMessage("Sesión privada activa en memoria.", false);
  } catch (err) {
    session.token = "";
    connectionStatus.textContent = "Sin conexión al servidor privado.";
    connectionStatus.className = "availability";
    memoryPanel.hidden = true;
    setAuthMessage(`Error de conexión: ${err.message}`, true);
  } finally {
    connectBtn.disabled = false;
    updateButtons();
  }
});

disconnectBtn.addEventListener("click", () => {
  session.token = "";
  session.githubConnected = false;
  passcodeInput.value = "";
  disconnectBtn.hidden = true;
  memoryPanel.hidden = true;
  connectionStatus.textContent = "Sesión cerrada. Sin conexión al servidor privado.";
  connectionStatus.className = "availability";
  setAuthMessage("Desconectado.", false);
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
    setMemoryMessage(kind === "rule" ? "Regla permanente guardada." : "Hecho guardado en memoria.", false);
  } catch (err) {
    setMemoryMessage(`Error al guardar memoria: ${err.message}`, true);
  }
}

saveFactBtn.addEventListener("click", () => saveManualMemory("fact"));
saveRuleBtn.addEventListener("click", () => saveManualMemory("rule"));

instruction.addEventListener("input", () => {
  setInstructionMessage("", false);
  updateButtons();
});

sendBtn.addEventListener("click", async () => {
  const prompt = instruction.value.trim();
  if (!prompt || !session.token) return;

  session.busy = true;
  updateButtons();
  setInstructionMessage("JARVIS está trabajando…", false);

  try {
    const data = await apiRequest("/api/ask", {
      method: "POST",
      body: JSON.stringify({ prompt: "Responde en español claro, sin repetir mi pregunta ni mostrar jerga técnica innecesaria. Decide los asuntos técnicos rutinarios sin consultarme. Solo solicita decisiones de negocio, gastos, permisos sensibles o cambios irreversibles. Antes de preguntar, recupera el contexto disponible, explica el propósito, consecuencias y recomienda una opción con fundamento. No inventes contexto ni afirmes ejecutar acciones no realizadas. Entrega resultados verificables.\n\n" + prompt }),
    });
    const current = Array.from(resultsList.querySelectorAll("article"));
    if (current.length === 0) resultsList.replaceChildren();
    resultsList.prepend(renderResult(data.result));
    if (Array.isArray(data.decisions)) {
      clearAndAppendText(decisionsList, data.decisions, "No hay decisiones pendientes.", renderDecision);
    }
    if (Array.isArray(data.work_items)) {
      clearAndAppendText(workList, data.work_items, "No hay trabajos activos registrados.", renderWork);
    }
    if (Array.isArray(data.learned_memory) && data.learned_memory.length > 0) {
      const mem = await apiRequest("/api/memory", { method: "GET" });
      renderMemoryPanel(mem.permanent_rules || [], mem.facts || []);
    }
    instruction.value = "";
    const learnedMsg = Array.isArray(data.learned_memory) && data.learned_memory.length > 0
      ? ` · Aprendido en memoria (${data.learned_memory.length}).`
      : "";
    setInstructionMessage(`Respuesta lista.${learnedMsg}`, false);
  } catch (err) {
    if (err.status === 401) {
      session.token = "";
      disconnectBtn.hidden = true;
      memoryPanel.hidden = true;
      connectionStatus.textContent = "Sesión expirada. Vuelve a conectar.";
      connectionStatus.className = "availability";
    }
    setInstructionMessage(`Error al consultar Gemini: ${err.message}`, true);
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
    setInstructionMessage("Investigando en paralelo (Web, IAs y nubes conectadas)...", false);

    try {
      const data = await apiRequest("/api/research", {
        method: "POST",
        body: JSON.stringify({ prompt }),
      });
      const current = Array.from(resultsList.querySelectorAll("article"));
      if (current.length === 0) resultsList.replaceChildren();
      resultsList.prepend(renderResult(data.result));
      instruction.value = "";
      const models = Array.isArray(data.active_models) && data.active_models.length
        ? data.active_models.join(", ")
        : "Gemini";
      setInstructionMessage(`Investigación completada (${models}).`, false);
    } catch (err) {
      setInstructionMessage(`Error en investigación: ${err.message}`, true);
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
  setInstructionMessage("Generando especificación y enviando mejora a GitHub...", false);

  try {
    const data = await apiRequest("/api/improve", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    });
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
    if (data.github_connected && data.issue && data.issue.number) {
      setInstructionMessage(`Automejora creada en GitHub: Issue #${data.issue.number}.`, false);
    } else {
      setInstructionMessage("Plan de mejora generado. Configura JARVIS_GITHUB_TOKEN en Cloud Run para automatizar el PR.", false);
    }
  } catch (err) {
    setInstructionMessage(`Error en automejora: ${err.message}`, true);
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
    setInstructionMessage("Instrucción copiada al portapapeles.", false);
  } catch {
    setInstructionMessage("No se pudo copiar automáticamente. Usa copiar manualmente.", true);
  }
});

updateButtons();
