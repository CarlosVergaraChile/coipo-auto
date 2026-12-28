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

const missionPanel = document.getElementById("mission-panel");
const missionRefreshBtn = document.getElementById("mission-refresh-btn");
const missionScanBtn = document.getElementById("mission-scan-btn");
const missionTickBtn = document.getElementById("mission-tick-btn");
const missionKaizenBtn = document.getElementById("mission-kaizen-btn");
const missionStatusEl = document.getElementById("mission-status");
const missionFlowSummary = document.getElementById("mission-flow-summary");
const missionWorkersList = document.getElementById("mission-workers-list");
const missionOppsList = document.getElementById("mission-opps-list");
const missionDeliverablesList = document.getElementById("mission-deliverables-list");
const missionKaizenBox = document.getElementById("mission-kaizen-box");
const missionPreviewWrap = document.getElementById("mission-preview-wrap");
const missionPreviewTitle = document.getElementById("mission-preview-title");
const missionPreview = document.getElementById("mission-preview");
const missionPreviewClose = document.getElementById("mission-preview-close");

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
  messages: [],
  lastRoute: null,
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
      "No hay encargos en curso.",
      renderWork
    );
    const confirmations = {
      approve: "La propuesta quedó aprobada.",
      reject: "La propuesta fue rechazada.",
      merge: "Los cambios quedaron integrados.",
      cancel_run: "El trabajo fue detenido.",
    };
    setInstructionMessage(confirmations[action] || "Listo, apliqué el cambio solicitado.", false);
  } catch {
    setInstructionMessage("No se pudo aplicar el cambio solicitado. Inténtalo de nuevo.", true);
  }
}

function renderDecision(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const title = document.createElement("p");
  title.textContent = assignmentText(item.title || item.task) || "Esta propuesta espera tu decisión.";

  card.append(title);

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
    feedback.textContent = "Entendiendo la propuesta…";
    apiRequest("/api/ask", {method:"POST",body:JSON.stringify({prompt:assignmentPrompt(item, "Explica el propósito y recomienda el siguiente paso más útil.")})})
      .then(data => { if (!data.result || !data.result.answer) throw new Error("Sin respuesta del servidor"); feedback.textContent = ""; card.appendChild(renderResult(data.result)); })
      .catch(() => { feedback.textContent = "No se pudo preparar la recomendación. Inténtalo de nuevo."; })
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
    const itemType = String(item.id || "");

    if (itemType.startsWith("PR-")) {
      const approveBtn = document.createElement("button");
      approveBtn.type = "button";
      approveBtn.className = "secondary compact";
      approveBtn.textContent = "Aprobar propuesta";
      approveBtn.addEventListener("click", () => {
        if (confirm("¿Quieres aprobar esta propuesta?")) {
          triggerGithubAction("approve", item.id);
        }
      });

      const mergeBtn = document.createElement(
        "button"
      );
      mergeBtn.type = "button";
      mergeBtn.className = "secondary compact";
      mergeBtn.textContent = "Integrar cambios";
      mergeBtn.addEventListener("click", () => {
        if (confirm("¿Quieres integrar estos cambios?")) {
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
    note.textContent = "Conecta tu cuenta para poder hacer este cambio.";
    card.appendChild(note);
  }

  return card;
}

function resultText(value) {
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return "";
}

function naturalResultText(value) {
  const text = resultText(value)
    .replace(/Registrado,\s*pendiente de confirmación\.?/gi, "")
    .replace(/Escribe\s*[«"']?\s*estado\s*#\s*(?:…|\.{3}|\d+)\s*[»"']?/gi, "")
    .replace(/Responde a JARVIS o pide un cambio…?/gi, "")
    .replace(/Actualizado\s*\(\s*\d{4}-\d{2}-\d{2}[^)]*\)\.?/gi, "")
    .replace(/Contexto de la conversación\s*:?\s*/gi, "")
    .replace(/Mi respuesta\s*:?\s*/gi, "")
    .replace(/\b\d{4}-\d{2}-\d{2}(?:[T ][0-9:.+-]+Z?)?\b/g, "")
    .replace(/\b(?:COIPO|PMOA|JARVIS|ISSUE|TICKET|PR|RUN)-\d+\b/gi, "")
    .replace(/\b(?:el|la)\s+(?:issue|pull request|pr|ticket)\s*#?\s*\d+\b/gi, "")
    .replace(/\b(?:issue|pull request|pr|ticket)\s*#?\s*\d+\b/gi, "")
    .replace(/#\d+\b/g, "")
    .replace(/\(\s*\)|\[\s*\]/g, "")
    .replace(/[_`]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/^[\s:;,.\-–—]+/, "")
    .replace(/[\s:;,]+$/, "")
    .trim();
  return /[a-záéíóúñü0-9]/i.test(text) ? text : "";
}

function naturalProgress(value) {
  const status = resultText(value);
  const statusKey = status.toLowerCase().replace(/[\s-]+/g, "_");
  return {
    queued: "Aún no ha comenzado.",
    pending: "Aún no ha comenzado.",
    running: "Está en marcha.",
    in_progress: "Está en marcha.",
    processing: "Está en marcha.",
    en_cola: "Aún no ha comenzado.",
    en_curso: "Está en marcha.",
    "en_ejecución": "Está en marcha.",
    completed: "Ya terminó.",
    complete: "Ya terminó.",
    done: "Ya terminó.",
    finished: "Ya terminó.",
    completado: "Ya terminó.",
    terminado: "Ya terminó.",
    open: "Sigue pendiente.",
    closed: "Ya terminó.",
    in_review: "Está en revisión.",
    review: "Está en revisión.",
    awaiting_approval: "Está esperando una revisión.",
    waiting_for_approval: "Está esperando una revisión.",
    pendiente_de_confirmación: "Todavía no se ha confirmado.",
    blocked: "Está detenido mientras se resuelve un problema.",
    bloqueado: "Está detenido mientras se resuelve un problema.",
    failed: "No pudo completarse.",
    fallido: "No pudo completarse.",
    cancelled: "Se canceló.",
    canceled: "Se canceló.",
    cancelado: "Se canceló.",
  }[statusKey] || "";
}

function assignmentText(value) {
  const fields = resultFields(value);
  return fields
    ? formatResultAnswer(value, fields)
    : naturalResultText(value);
}

function assignmentPrompt(item, instruction) {
  const content = {
    title: naturalResultText(item.title || item.subject),
    task: naturalResultText(item.task || item.description),
    progress: naturalProgress(item.progress || item.status),
    findings: naturalResultText(item.findings || item.summary),
  };
  return naturalSpanishPrompt(`${instruction} Usa únicamente la información disponible y explica qué se pidió, qué falta hacer, en qué punto va o qué se encontró, según corresponda. ${JSON.stringify(content)}`);
}

function naturalSpanishPrompt(prompt) {
  return `Responde en español natural y profesional, con un informe ejecutivo breve y centrado en el contenido real. Para encargos, propuestas, proyectos y resultados, usa cuando corresponda las secciones Proyecto / Tema, Qué se pidió, Qué debe hacer / Estado, Qué se logrará y Riesgos y costo / esfuerzo. Incluye solo datos disponibles; no inventes resultados, riesgos, plazos, costos ni cifras. Si no se informó el costo o esfuerzo, indícalo brevemente o no lo incluyas. Evita jerga interna, identificadores técnicos, fechas ISO y frases de sistema o de consola. En consultas que no sean de proyectos, responde directamente.\n\nEncargo: ${prompt}`;
}

function parseResultObject(answer, depth = 0) {
  if (answer && typeof answer === "object" && !Array.isArray(answer)) return answer;
  if (typeof answer !== "string" || depth > 2) return null;

  const parseCandidate = (candidate) => {
    try {
      const parsed = JSON.parse(candidate);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) return parsed;
      if (typeof parsed === "string" && parsed !== candidate) return parseResultObject(parsed, depth + 1);
    } catch {
      try {
        const decoded = JSON.parse(`"${candidate}"`);
        if (typeof decoded === "string" && decoded !== candidate) return parseResultObject(decoded, depth + 1);
      } catch {
        return null;
      }
    }
    return null;
  };

  const text = answer.trim();
  const direct = parseCandidate(text);
  if (direct) return direct;

  for (let start = text.indexOf("\""); start !== -1; start = text.indexOf("\"", start + 1)) {
    let escaped = false;
    for (let end = start + 1; end < text.length; end += 1) {
      const character = text[end];
      if (escaped) escaped = false;
      else if (character === "\\") escaped = true;
      else if (character === "\"") {
        const parsed = parseCandidate(text.slice(start, end + 1));
        if (parsed) return parsed;
        break;
      }
    }
  }

  for (let start = text.indexOf("{"); start !== -1; start = text.indexOf("{", start + 1)) {
    let depthCount = 0;
    let inString = false;
    let escaped = false;
    for (let end = start; end < text.length; end += 1) {
      const character = text[end];
      if (inString) {
        if (escaped) escaped = false;
        else if (character === "\\") escaped = true;
        else if (character === "\"") inString = false;
      } else if (character === "\"") {
        inString = true;
      } else if (character === "{") {
        depthCount += 1;
      } else if (character === "}") {
        depthCount -= 1;
        if (depthCount === 0) {
          const parsed = parseCandidate(text.slice(start, end + 1));
          if (parsed) return parsed;
          break;
        }
      }
    }
  }

  for (let start = text.indexOf("{"); start !== -1; start = text.indexOf("{", start + 1)) {
    let end = text.indexOf("}", start + 1);
    for (let attempts = 0; end !== -1 && attempts < 128 && end - start <= 20000; attempts += 1) {
      const parsed = parseCandidate(text.slice(start, end + 1));
      if (parsed) return parsed;
      end = text.indexOf("}", end + 1);
    }
  }
  return null;
}

function resultFields(answer) {
  const object = parseResultObject(answer);
  if (!object) return null;

  const findValue = (keys) => {
    for (const key of keys) {
      const value = resultText(object[key]);
      if (value && !/^(?:no (?:se )?(?:informó|informado|especificó|especificado|disponible|indicado)|desconocido|n\/?a)$/i.test(value)) return value;
    }
    return "";
  };
  const project = naturalResultText(findValue(["project", "project_name", "initiative", "topic", "theme", "client", "proyecto", "tema"]));
  const requested = naturalResultText(findValue(["requested", "request", "request_summary", "objective", "title", "titulo", "título", "subject", "asunto", "what_was_requested", "solicitud", "objetivo"]));
  const task = naturalResultText(findValue(["task", "tarea", "what_to_do", "action", "next_step", "next_steps", "plan", "acción", "siguiente_paso"]));
  const readableStatus = naturalProgress(findValue(["progress", "status", "state", "estado", "avance"]));
  const outcome = naturalResultText(findValue(["expected_outcome", "outcome", "deliverable", "findings", "summary", "resumen", "description", "message", "result", "resultado", "logro", "entregable"]));
  const risks = naturalResultText(findValue(["risks", "risk", "blockers", "risk_notes", "riesgos", "bloqueos"]));
  const cost = naturalResultText(findValue(["cost", "estimated_cost", "cost_estimate", "budget", "costo", "presupuesto"]));
  const effort = naturalResultText(findValue(["effort", "effort_estimate", "esfuerzo"]));
  const fields = [];
  if (project) fields.push({ label: "Proyecto / Tema", value: project });
  if (requested) fields.push({ label: "Qué se pidió", value: requested });
  if (task || readableStatus) {
    fields.push({
      label: "Qué debe hacer / Estado",
      value: [task, readableStatus].filter(Boolean).join(" Estado: "),
    });
  }
  if (outcome) fields.push({ label: "Qué se logrará", value: outcome });
  if (fields.length) {
    fields.push({
      label: "Riesgos y costo / esfuerzo",
      value: [
        risks ? `Riesgos: ${risks}` : "",
        cost ? `Costo: ${cost}` : "Costo: no especificado.",
        effort ? `Esfuerzo: ${effort}` : "",
      ].filter(Boolean).join(" "),
    });
  }

  return fields.length ? fields : [{ label: "Encargo", value: "No hay detalles claros sobre este encargo." }];
}

function formatResultAnswer(answer, fields = resultFields(answer)) {
  if (!fields) {
    const text = naturalResultText(answer);
    if (/^\s*[\[{]/.test(resultText(answer)) || !text) {
      return "No hay detalles claros sobre este encargo.";
    }
    return text;
  }
  return fields.map(({ label, value }) => `${label}: ${value}`).join("\n");
}

function renderResult(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  if (typeof item.routing?.summary === "string") {
    const routeInfo = document.createElement("p");
    routeInfo.className = "item-explanation";
    routeInfo.textContent = item.routing.summary;
    card.appendChild(routeInfo);
  }
  const fields = resultFields(item.answer);
  const answerText = formatResultAnswer(item.answer, fields);
  const answerEl = document.createElement(fields ? "div" : "p");
  answerEl.className = "item-answer";
  if (fields) {
    for (const field of fields) {
      const row = document.createElement("p");
      const label = document.createElement("strong");
      label.textContent = `${field.label}: `;
      if (field.link) {
        let safeUrl = "";
        try {
          const parsedUrl = new URL(field.value);
          if (parsedUrl.protocol === "https:") safeUrl = parsedUrl.href;
        } catch {
          safeUrl = "";
        }
        if (safeUrl) {
          const link = document.createElement("a");
          link.href = safeUrl;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = field.value;
          row.append(label, link);
        } else {
          row.append(label, document.createTextNode(field.value));
        }
      } else {
        row.append(label, document.createTextNode(field.value));
      }
      answerEl.appendChild(row);
    }
  } else {
    answerEl.textContent = answerText;
  }

  const actions = document.createElement("div");
  actions.className = "card-actions";
  const copyAnsBtn = document.createElement("button");
  copyAnsBtn.type = "button";
  copyAnsBtn.className = "secondary compact";
  copyAnsBtn.textContent = "Copiar";
  copyAnsBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(answerText);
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
    const summary = `Resultado JARVIS: ${answerText.slice(0, 240)}`.trim();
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
  reply.placeholder = "Escribe aquí tu respuesta.";
  reply.setAttribute("aria-label", "Tu respuesta a JARVIS");
  const respond = (value) => {
    if (!value.trim() || session.busy || !session.token) {
      setInstructionMessage("Conecta JARVIS o espera la respuesta anterior.", true);
      return;
    }
    instruction.value = "Respuesta anterior de JARVIS:\n" + answerText + "\nMi respuesta:\n" + value;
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
  if (answerText.includes("?")) card.append(answerEl, choices, reply, replyBtn);
  else card.append(answerEl, reply, replyBtn);
  actions.append(copyAnsBtn, rememberBtn);
  card.append(actions);
  return card;
}

function renderWork(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const title = document.createElement("p");
  title.textContent = assignmentText(item.title || item.task) || "Encargo pendiente.";

  card.append(title);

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
    feedback.textContent = "Entendiendo el encargo…";
    apiRequest("/api/ask", {method:"POST",body:JSON.stringify({prompt:assignmentPrompt(item, "Explica qué hay que hacer y recomienda los pasos clave.")})})
      .then(data => { if (!data.result || !data.result.answer) throw new Error("Sin respuesta"); feedback.textContent = ""; card.appendChild(renderResult(data.result)); })
      .catch(() => { feedback.textContent = "No se pudo preparar la recomendación. Inténtalo de nuevo."; })
      .finally(() => { session.busy = false; explainBtn.disabled = false; updateButtons(); });
  });
  card.appendChild(explainBtn);
  explanation.textContent = "Consulta qué hay que hacer y cuál sería el siguiente paso.";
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
    "No hay encargos en curso.",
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
    const statuses = {
      queued: "El encargo aún no ha comenzado.",
      running: "El encargo está en marcha.",
      completed: "El encargo ya terminó.",
      blocked: "El encargo está detenido mientras se resuelve un problema.",
    };
    row.textContent = statuses[item.status] || "El avance del encargo aún no está disponible.";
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
    const route = response.orchestra.last_route || session.lastRoute;
    const routeSummary = typeof route?.summary === "string" ? " · " + route.summary : "";
    orchestraStatus.textContent = (action ? "Modo guardado." : "Estado consultado.") + routeSummary;
  } catch (error) {
    if (session.token !== token) return;
    orchestraAgents.replaceChildren();
    orchestraQueue.replaceChildren();
    const routeSummary = typeof session.lastRoute?.summary === "string" ? " · " + session.lastRoute.summary : "";
    orchestraStatus.textContent = (error.message === "coordination_not_configured"
      ? "El almacén de coordinación está sin configurar."
      : "No se pudo comprobar el estado de la orquesta.") + routeSummary;
  } finally {
    if (session.token === token) orchestraVerify.disabled = false;
  }
}

orchestraVerify.addEventListener("click", () => refreshOrchestra());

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
  setAuthMessage("Conectando...", false);
  session.baseUrl = baseUrl;
  session.token = "";

  try {
    const login = await apiRequest("/api/login", {
      method: "POST",
      body: JSON.stringify({ passcode }),
    });
    passcodeInput.value = "";
    session.token = login.token;
    session.messages = [];
    session.lastRoute = null;
    session.githubConnected = Boolean(login.github_connected);
    const state = await apiRequest("/api/state", { method: "GET" });
    applyServerState(state);

    connectionStatus.textContent = "Conectado al servidor privado.";
    connectionStatus.className = "availability connected";
    disconnectBtn.hidden = false;
    memoryPanel.hidden = false;
    orchestraPanel.hidden = false;
    orchestraVerify.disabled = false;
    if (missionPanel) missionPanel.hidden = false;
    refreshOrchestra();
    refreshMission();
    authPanel.open = false;
    setAuthMessage("Sesión activa.", false);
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
  session.messages = [];
  session.lastRoute = null;
  pendingRequests.clear();
  passcodeInput.value = "";
  disconnectBtn.hidden = true;
  memoryPanel.hidden = true;
  orchestraPanel.hidden = true;
  orchestraAgents.replaceChildren();
  orchestraQueue.replaceChildren();
  orchestraStatus.textContent = "";
  if (missionPanel) missionPanel.hidden = true;
  if (missionWorkersList) missionWorkersList.replaceChildren();
  if (missionOppsList) missionOppsList.replaceChildren();
  if (missionDeliverablesList) missionDeliverablesList.replaceChildren();
  if (missionKaizenBox) missionKaizenBox.replaceChildren();
  if (missionPreviewWrap) missionPreviewWrap.hidden = true;
  if (missionStatusEl) missionStatusEl.textContent = "";
  connectionStatus.textContent = "Sesión cerrada.";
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
  if (!prompt || !session.token) return;

  session.busy = true;
  updateButtons();
  setInstructionMessage("Estoy revisando lo que pediste…", false);

  try {
    if (!pendingRequests.has(prompt)) pendingRequests.set(prompt, crypto.randomUUID());
    const token = session.token;
    const userMessage = { role: "user", content: naturalSpanishPrompt(prompt) };
    const messages = [...session.messages, userMessage];
    const data = await apiRequest("/api/ask", {
      method: "POST",
      body: JSON.stringify({ prompt: userMessage.content, messages, request_id: pendingRequests.get(prompt) }),
    });
    if (session.token !== token) return;
    if (!data.retryable) {
      pendingRequests.delete(prompt);
      if (typeof data.result?.answer === "string" && data.result.answer.trim()) {
        session.messages = [...messages, { role: "assistant", content: data.result.answer }];
      }
    }
    if (typeof data.result?.routing?.summary === "string") {
      session.lastRoute = data.result.routing;
      orchestraStatus.textContent = data.result.routing.summary;
    }
    const current = Array.from(resultsList.querySelectorAll("article"));
    if (current.length === 0) resultsList.replaceChildren();
    resultsList.prepend(renderResult(data.result));
    if (Array.isArray(data.decisions)) {
      clearAndAppendText(decisionsList, data.decisions, "No hay decisiones pendientes.", renderDecision);
    }
    if (Array.isArray(data.work_items)) {
      clearAndAppendText(workList, data.work_items, "No hay encargos en curso.", renderWork);
    }
    instruction.value = "";
    setInstructionMessage(typeof data.result?.routing?.summary === "string" ? data.result.routing.summary : "Aquí tienes lo que encontré.", false);
  } catch (err) {
    if (err.status === 401) {
      session.token = "";
      session.messages = [];
      session.lastRoute = null;
      disconnectBtn.hidden = true;
      memoryPanel.hidden = true;
      connectionStatus.textContent = "Sesión expirada. Vuelve a conectar.";
      connectionStatus.className = "availability";
    }
    setInstructionMessage("No se pudo completar la solicitud. Inténtalo de nuevo.", true);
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
        body: JSON.stringify({ prompt: naturalSpanishPrompt(prompt) }),
      });
      resultsList.prepend(renderResult(data.result));
      instruction.value = "";
      setInstructionMessage("Ya tienes los hallazgos de la investigación.", false);
    } catch (err) {
      setInstructionMessage("No se pudo completar la investigación. Inténtalo de nuevo.", true);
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
  setInstructionMessage("Preparando una propuesta de mejora…", false);
  try {
    const data = await apiRequest("/api/improve", {
      method: "POST",
      body: JSON.stringify({ prompt: naturalSpanishPrompt(prompt) }),
    });
    resultsList.prepend(renderResult(data.result));
    if (Array.isArray(data.decisions)) {
      clearAndAppendText(decisionsList, data.decisions, "No hay decisiones pendientes.", renderDecision);
    }
    if (Array.isArray(data.work_items)) {
      clearAndAppendText(workList, data.work_items, "No hay encargos en curso.", renderWork);
    }
    instruction.value = "";
    if (data.github_connected && Number.isInteger(data.issue?.number)) {
      setInstructionMessage("La propuesta de mejora quedó enviada para revisión.", false);
    } else {
      setInstructionMessage("La propuesta de mejora está lista, pero no se pudo enviar.", true);
    }
  } catch (err) {
    setInstructionMessage("No se pudo preparar la propuesta de mejora. Inténtalo de nuevo.", true);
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

function makeBadge(text, variant) {
  const b = document.createElement("span");
  b.className = "mission-badge " + (variant || "muted");
  b.textContent = text;
  return b;
}

function setMissionStatus(text, isError) {
  if (!missionStatusEl) return;
  missionStatusEl.textContent = text;
  missionStatusEl.className = isError ? "status-error" : "";
}

function renderMissionOverview(data) {
  if (!data || !missionPanel) return;
  const workers = Array.isArray(data.workers) ? data.workers : [];
  const flow = data.flow_metrics || {};
  const tasksSummary = data.tasks_summary || {};
  missionFlowSummary.textContent =
    `Workers en línea: ${data.workers_online || 0}/${workers.length} · ` +
    `Cola: ${tasksSummary.queued || 0} en espera, ${tasksSummary.running || 0} activas, ${tasksSummary.completed || 0} completadas · ` +
    `GCS skipped: ${flow.gcs_writes_skipped || 0}`;

  missionWorkersList.replaceChildren();
  if (workers.length === 0) {
    const emptyW = document.createElement("p");
    emptyW.className = "item-meta";
    emptyW.textContent = "Sin workers registrados en este servidor (en Cloud Run aparecen los slots del Lenovo).";
    missionWorkersList.appendChild(emptyW);
  } else {
    for (const w of workers) {
      const row = document.createElement("div");
      row.className = "mission-row";
      const top = document.createElement("div");
      top.className = "mission-row-top";
      const title = document.createElement("strong");
      title.textContent = w.worker_id || "worker";
      const badge = makeBadge(w.online ? (w.effective_status || "online") : "offline", w.online ? "ok" : "muted");
      top.append(title, badge);
      const caps = w.capabilities || {};
      const ramTxt = typeof caps.available_ram_mb === "number" ? `${caps.available_ram_mb} MiB RAM` : "RAM n/d";
      const meta = document.createElement("div");
      meta.className = "item-meta";
      meta.textContent = `${ramTxt} · Ejecutores: ${(w.executors || []).join(", ") || "—"}`;
      row.append(top, meta);
      missionWorkersList.appendChild(row);
    }
  }

  const opps = Array.isArray(data.opportunities) ? data.opportunities : [];
  missionOppsList.replaceChildren();
  if (opps.length === 0) {
    const emptyO = document.createElement("p");
    emptyO.className = "item-meta";
    emptyO.textContent = "Sin oportunidades cargadas. Pulsa 'Escanear oportunidades'.";
    missionOppsList.appendChild(emptyO);
  } else {
    for (const opp of opps.slice(0, 8)) {
      const row = document.createElement("div");
      row.className = "mission-row";
      const top = document.createElement("div");
      top.className = "mission-row-top";
      const title = document.createElement("strong");
      title.textContent = opp.entity || opp.title || opp.opportunity_id;
      const totalScore = opp.score && typeof opp.score.total === "number" ? opp.score.total : 0;
      const tierBadge = makeBadge(`${totalScore}/100 · ${opp.priority_tier || "p2"}`, opp.priority_tier === "priority_1" ? "ok" : "warn");
      top.append(title, tierBadge);
      const meta = document.createElement("div");
      meta.className = "item-meta";
      meta.textContent = `${(opp.products || []).join(" + ")} · estado: ${opp.status || "discovered"} (${opp.evidence_level || "n/d"})`;
      row.append(top, meta);
      if (opp.policy_ok !== false) {
        const btns = document.createElement("div");
        btns.className = "card-actions";
        const buildBtn = document.createElement("button");
        buildBtn.type = "button";
        buildBtn.className = "secondary compact";
        buildBtn.textContent = "Generar paquete";
        buildBtn.addEventListener("click", () => runMissionCommand("build_product:" + opp.opportunity_id));
        btns.appendChild(buildBtn);
        row.appendChild(btns);
      }
      missionOppsList.appendChild(row);
    }
  }

  const delivInfo = (data.mission && data.mission.deliverables) || {};
  const delivs = Array.isArray(delivInfo.items) ? delivInfo.items : [];
  missionDeliverablesList.replaceChildren();
  if (delivs.length === 0) {
    const emptyD = document.createElement("p");
    emptyD.className = "item-meta";
    emptyD.textContent = "Aún no hay paquetes generados. Pulsa 'Generar paquete' sobre una oportunidad.";
    missionDeliverablesList.appendChild(emptyD);
  } else {
    for (const item of delivs) {
      const row = document.createElement("div");
      row.className = "mission-row";
      const top = document.createElement("div");
      top.className = "mission-row-top";
      const title = document.createElement("strong");
      title.textContent = item.opportunity_id;
      const badge = makeBadge(item.p3_verified ? `P3 OK (${item.verified_files || 4} archivos)` : "P3 incompleto", item.p3_verified ? "ok" : "warn");
      top.append(title, badge);
      const btns = document.createElement("div");
      btns.className = "card-actions";
      const briefBtn = document.createElement("button");
      briefBtn.type = "button";
      briefBtn.className = "secondary compact";
      briefBtn.textContent = "Ver brief";
      briefBtn.addEventListener("click", () => previewDeliverable(item.opportunity_id, "opportunity-brief.md"));
      const protoBtn = document.createElement("button");
      protoBtn.type = "button";
      protoBtn.className = "secondary compact";
      protoBtn.textContent = "Descargar prototipo";
      protoBtn.addEventListener("click", () => downloadDeliverable(item.opportunity_id, "prototype/index.html"));
      btns.append(briefBtn, protoBtn);
      row.append(top, btns);
      missionDeliverablesList.appendChild(row);
    }
  }

  const kaizenInfo = (data.mission && data.mission.kaizen) || {};
  const idleEval = kaizenInfo.idle_eligibility || {};
  const lastRun = kaizenInfo.last_run;
  missionKaizenBox.replaceChildren();
  const eligRow = document.createElement("div");
  eligRow.className = "mission-row";
  const eligTop = document.createElement("div");
  eligTop.className = "mission-row-top";
  const eligTitle = document.createElement("strong");
  eligTitle.textContent = idleEval.eligible ? "Ocioso apto para Kaizen" : "Kaizen en espera";
  const eligBadge = makeBadge(idleEval.eligible ? "LISTO" : "GUARDADO", idleEval.eligible ? "ok" : "warn");
  eligTop.append(eligTitle, eligBadge);
  const eligMeta = document.createElement("div");
  eligMeta.className = "item-meta";
  const metrics = idleEval.metrics || {};
  eligMeta.textContent =
    `RAM libre: ${metrics.available_ram_mb ?? "n/d"} MiB (mín ${metrics.min_free_ram_mb || 2048}) · ` +
    `Ciclos acumulados: ${kaizenInfo.runs_total || 0}` +
    (Array.isArray(idleEval.reasons) && idleEval.reasons.length ? ` · Bloqueo: ${idleEval.reasons.join(", ")}` : "");
  eligRow.append(eligTop, eligMeta);
  missionKaizenBox.appendChild(eligRow);

  if (lastRun) {
    const runRow = document.createElement("div");
    runRow.className = "mission-row";
    const rTitle = document.createElement("strong");
    rTitle.textContent = `Último: ${lastRun.candidate_id}`;
    const rMeta = document.createElement("div");
    rMeta.className = "item-meta";
    rMeta.textContent = `${lastRun.executed_at_utc || ""} · verificación: ${lastRun.verification_passed ? "OK" : "FALLÓ"}`;
    runRow.append(rTitle, rMeta);
    missionKaizenBox.appendChild(runRow);
  }
}

async function refreshMission() {
  if (!session.token || !missionPanel) return;
  setMissionStatus("Consultando el avance de los encargos…", false);
  try {
    const data = await apiRequest("/api/mission", { method: "GET" });
    renderMissionOverview(data);
    setMissionStatus("Ya tienes el estado más reciente de los encargos.", false);
  } catch (err) {
    setMissionStatus("No se pudo consultar el avance de los encargos. Inténtalo de nuevo.", true);
  }
}

async function runMissionCommand(command) {
  if (!session.token || !command) return;
  setMissionStatus("Revisando el avance de los encargos…", false);
  try {
    await apiRequest("/api/mission/run", {
      method: "POST",
      body: JSON.stringify({ command }),
    });
    setMissionStatus("La revisión de los encargos terminó.", false);
    await refreshMission();
  } catch {
    setMissionStatus("No se pudo revisar el avance de los encargos. Inténtalo de nuevo.", true);
  }
}

async function previewDeliverable(oppId, relFile) {
  if (!session.token || !missionPreviewWrap) return;
  setMissionStatus("Preparando el material del encargo…", false);
  try {
    const qs = `?opportunity_id=${encodeURIComponent(oppId)}&file=${encodeURIComponent(relFile)}`;
    const data = await apiRequest("/api/mission/deliverable" + qs, { method: "GET" });
    missionPreviewTitle.textContent = `${oppId} — ${relFile} (Solo lectura · Borrador interno)`;
    missionPreview.textContent = data.content || "";
    missionPreviewWrap.hidden = false;
    setMissionStatus("El material del encargo está listo para consultar.", false);
  } catch (err) {
    setMissionStatus("No se pudo mostrar el material del encargo. Inténtalo de nuevo.", true);
  }
}

async function downloadDeliverable(oppId, relFile) {
  if (!session.token) return;
  setMissionStatus(`Preparando descarga de ${relFile}…`, false);
  try {
    const qs = `?opportunity_id=${encodeURIComponent(oppId)}&file=${encodeURIComponent(relFile)}`;
    const data = await apiRequest("/api/mission/deliverable" + qs, { method: "GET" });
    const blob = new Blob([data.content || ""], { type: "text/html;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${oppId}-prototype.html`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setMissionStatus(`Prototipo '${oppId}-prototype.html' descargado.`, false);
  } catch (err) {
    setMissionStatus(`Error descargando prototipo: ${err.message}`, true);
  }
}

if (missionRefreshBtn) missionRefreshBtn.addEventListener("click", refreshMission);
if (missionScanBtn) missionScanBtn.addEventListener("click", () => runMissionCommand("scan_opportunities_offline"));
if (missionTickBtn) missionTickBtn.addEventListener("click", () => runMissionCommand("mission_tick_offline"));
if (missionKaizenBtn) missionKaizenBtn.addEventListener("click", () => runMissionCommand("kaizen_tick"));
if (missionPreviewClose) {
  missionPreviewClose.addEventListener("click", () => {
    missionPreviewWrap.hidden = true;
    missionPreview.textContent = "";
  });
}
