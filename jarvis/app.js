"use strict";

const connectionStatus = document.getElementById("connection-status");
const authPanel = document.getElementById("auth-panel");
const backendUrlInput = document.getElementById("backend-url");
const passcodeInput = document.getElementById("access-passcode");
const connectBtn = document.getElementById("connect-btn");
const disconnectBtn = document.getElementById("disconnect-btn");
const authStatus = document.getElementById("auth-status");

const instruction = document.getElementById("instruction");
const sendBtn = document.getElementById("send-instruction");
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
  return "";
}

backendUrlInput.value = defaultBaseUrl();

function updateButtons() {
  const hasText = Boolean(instruction.value.trim());
  copyBtn.disabled = !hasText;
  sendBtn.disabled = !hasText || !session.token || session.busy;
}

function setAuthMessage(text, isError) {
  authStatus.textContent = text;
  authStatus.className = isError ? "status-error" : "";
}

function setInstructionMessage(text, isError) {
  instructionStatus.textContent = text;
  instructionStatus.className = isError ? "status-error" : "";
}

function clearAndAppendText(container, items, emptyText, renderItem) {
  container.replaceChildren();
  if (!Array.isArray(items) || items.length === 0) {
    const p = document.createElement("p");
    p.textContent = emptyText;
    container.appendChild(p);
    return;
  }
  for (const item of items) {
    container.appendChild(renderItem(item));
  }
}

function renderDecision(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const meta = document.createElement("div");
  meta.className = "item-meta";
  meta.textContent = `${item.id || "DEC"} · ${item.status || "pending"}`;
  const title = document.createElement("p");
  title.textContent = item.title || "";
  card.append(meta, title);
  return card;
}

function renderResult(item) {
  const card = document.createElement("article");
  card.className = "item-card";
  const meta = document.createElement("div");
  meta.className = "item-meta";
  meta.textContent = item.created_at || "Ahora";
  const promptEl = document.createElement("strong");
  promptEl.textContent = item.prompt || "";
  const answerEl = document.createElement("p");
  answerEl.className = "item-answer";
  answerEl.textContent = item.answer || "";
  card.append(meta, promptEl, answerEl);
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
  if (item.url && item.url.startsWith("https://")) {
    const link = document.createElement("a");
    link.href = item.url;
    link.textContent = "Ver en GitHub";
    card.appendChild(link);
  }
  return card;
}

function applyServerState(data) {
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
    const state = await apiRequest("/api/state", { method: "GET" });
    applyServerState(state);

    connectionStatus.textContent = login.gemini_configured
      ? "Conectado al servidor privado · Gemini listo."
      : "Conectado al servidor privado · Falta GEMINI_API_KEY en el servidor.";
    connectionStatus.className = "availability connected";
    disconnectBtn.hidden = false;
    authPanel.open = false;
    setAuthMessage("Sesión privada activa en memoria.", false);
  } catch (err) {
    session.token = "";
    connectionStatus.textContent = "Sin conexión al servidor privado.";
    connectionStatus.className = "availability";
    setAuthMessage(`Error de conexión: ${err.message}`, true);
  } finally {
    connectBtn.disabled = false;
    updateButtons();
  }
});

disconnectBtn.addEventListener("click", () => {
  session.token = "";
  passcodeInput.value = "";
  disconnectBtn.hidden = true;
  connectionStatus.textContent = "Sesión cerrada. Sin conexión al servidor privado.";
  connectionStatus.className = "availability";
  setAuthMessage("Desconectado.", false);
  updateButtons();
});

instruction.addEventListener("input", () => {
  setInstructionMessage("", false);
  updateButtons();
});

sendBtn.addEventListener("click", async () => {
  const prompt = instruction.value.trim();
  if (!prompt || !session.token) return;

  session.busy = true;
  updateButtons();
  setInstructionMessage("Enviando instrucción a Gemini...", false);

  try {
    const data = await apiRequest("/api/ask", {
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
    setInstructionMessage("Respuesta recibida de Gemini.", false);
  } catch (err) {
    if (err.status === 401) {
      session.token = "";
      disconnectBtn.hidden = true;
      connectionStatus.textContent = "Sesión expirada. Vuelve a conectar.";
      connectionStatus.className = "availability";
    }
    setInstructionMessage(`Error al consultar Gemini: ${err.message}`, true);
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
    setInstructionMessage("Instrucción copiada.", false);
  } catch {
    instruction.focus();
    instruction.select();
    setInstructionMessage("Copia el texto seleccionado con el menú de tu dispositivo.", false);
  }
});

window.addEventListener("pageshow", (event) => {
  if (!event.persisted) return;
  instruction.value = "";
  passcodeInput.value = "";
  session.token = "";
  updateButtons();
});

updateButtons();
