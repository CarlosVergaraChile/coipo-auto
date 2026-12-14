"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const app = readFileSync(path.join(__dirname, "../../jarvis/app.js"), "utf8");
const start = app.indexOf("function resultText(");
const helperEnd = app.indexOf("\nfunction renderResult(", start);
const renderEnd = app.indexOf("\nfunction renderWork(", helperEnd);
assert.notEqual(start, -1);
assert.notEqual(helperEnd, -1);
assert.notEqual(renderEnd, -1);
const helpers = `${app.slice(start, renderEnd)}\nmodule.exports = { resultFields, formatResultAnswer, renderResult, assignmentPrompt };`;
const { resultFields, formatResultAnswer, assignmentPrompt } = vm.runInNewContext(helpers, {
  JSON,
  module: { exports: {} },
});

function createElement(tagName) {
  return {
    tagName,
    children: [],
    addEventListener() {},
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    append(...children) {
      this.children.push(...children);
    },
    setAttribute() {},
    set textContent(value) {
      this._textContent = String(value);
      this.children = [];
    },
    get textContent() {
      return `${this._textContent || ""}${this.children.map((child) => child.textContent || "").join("")}`;
    },
  };
}
const document = {
  createElement,
  createTextNode: (text) => ({ textContent: String(text) }),
};
const renderModule = { exports: {} };
vm.runInNewContext(`${app.slice(start, renderEnd)}\nmodule.exports = { renderResult };`, {
  document,
  JSON,
  URL,
  module: renderModule,
});
const { renderResult } = renderModule.exports;

test("formats a direct JSON answer in Spanish and omits the prompt", () => {
  const answer = {
    prompt: "No mostrar este prompt",
    id: "COIPO-123",
    title: "Revisar buzón",
    status: "completado",
    url: "https://example.com/issue/123",
    task: "Validar la respuesta",
    summary: "Se verificó el registro.",
  };
  const fields = resultFields(answer);
  const text = formatResultAnswer(answer, fields);

  assert.deepEqual(Array.from(fields, ({ label }) => label), [
    "Se pidió", "Hay que hacer", "Va así", "Se encontró",
  ]);
  assert.match(text, /Se pidió: Revisar buzón/);
  assert.match(text, /Hay que hacer: Validar la respuesta/);
  assert.match(text, /Va así: Ya terminó\./);
  assert.match(text, /Se encontró: Se verificó el registro\./);
  assert.doesNotMatch(text, /COIPO-123|example\.com|No mostrar este prompt|prompt|protocol/);
});

test("does not expose unknown machine states when no task details are available", () => {
  const text = formatResultAnswer({
    id: "COIPO-456",
    protocol: "internal-v1",
    status: "workflow_pending",
  });

  assert.equal(text, "Encargo: No hay detalles claros sobre este encargo.");
  assert.doesNotMatch(text, /COIPO-456|internal-v1|workflow_pending/);
});

test("parses embedded and escaped JSON without exposing identifiers or mailbox protocol", () => {
  const embedded = 'Respuesta: {"protocol":"coipo-mailbox-v1","task":"Preparar informe","request_id":"r-42"}';
  const escaped = `Resultado: ${JSON.stringify(JSON.stringify({
    protocol: "coipo-mailbox-v1",
    task: "Preparar informe",
    request_id: "r-42",
  }))}`;
  const backslashEscaped = String.raw`Respuesta: {\"protocol\":\"coipo-mailbox-v1\",\"task\":\"Preparar informe\",\"request_id\":\"r-42\"}`;

  for (const answer of [embedded, escaped, backslashEscaped]) {
    const text = formatResultAnswer(answer);
    assert.match(text, /Hay que hacer: Preparar informe/);
    assert.doesNotMatch(text, /r-42|coipo-mailbox-v1|protocol/);
  }
});

test("builds a Spanish assignment prompt from the real subject without technical identifiers", () => {
  const prompt = assignmentPrompt({
    id: "COIPO-123",
    title: "Issue #42: Revisar el buzón",
    task: "Preparar un informe",
    status: "queued",
  }, "Explica el propósito.");

  assert.match(prompt, /español natural y directo/);
  assert.match(prompt, /Revisar el buzón/);
  assert.match(prompt, /Preparar un informe/);
  assert.doesNotMatch(prompt, /COIPO-123|#42|queued|protocol/i);
});

test("renders readable JSON fields without showing the input prompt or raw JSON", () => {
  const prompt = "Texto de entrada que debe permanecer oculto";
  const rawJson = '{"protocol":"coipo-mailbox-v1","task":"Preparar informe"}';
  const card = renderResult({
    prompt,
    created_at: "2026-12-14T23:45:00Z",
    answer: `Respuesta del servidor: ${rawJson}`,
  });

  assert.match(card.textContent, /Hay que hacer: Preparar informe/);
  assert.doesNotMatch(card.textContent, /Texto de entrada|coipo-mailbox-v1|protocol|2026-12-14/);
});

test("keeps useful free text and removes system status phrases and ticket numbers", () => {
  const answer = "La respuesta libre de JARVIS.";
  assert.equal(formatResultAnswer(answer), answer);
  assert.equal(formatResultAnswer('{"id":'), "No hay detalles claros sobre este encargo.");
  assert.equal(
    formatResultAnswer("Registrado, pendiente de confirmación. Escribe «estado #123». Actualizado (2026-12-14T23:45:00Z)."),
    "No hay detalles claros sobre este encargo.",
  );
  assert.equal(formatResultAnswer("Revisar el ticket #42"), "Revisar");
});
