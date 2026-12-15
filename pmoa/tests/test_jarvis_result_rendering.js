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
    project: "Revisión de propuestas",
    title: "Revisar buzón",
    status: "completado",
    url: "https://example.com/issue/123",
    task: "Validar la respuesta",
    summary: "Se verificó el registro.",
  };
  const fields = resultFields(answer);
  const text = formatResultAnswer(answer, fields);

  assert.deepEqual(Array.from(fields, ({ label }) => label), [
    "Proyecto / Tema", "Qué se pidió", "Qué debe hacer / Estado",
    "Qué se logrará", "Riesgos y costo / esfuerzo",
  ]);
  assert.match(text, /Proyecto \/ Tema: Revisión de propuestas/);
  assert.match(text, /Qué se pidió: Revisar buzón/);
  assert.match(text, /Qué debe hacer \/ Estado: Validar la respuesta Estado: Ya terminó\./);
  assert.match(text, /Qué se logrará: Se verificó el registro\./);
  assert.match(text, /Costo: no especificado\./);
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

test("formats proposals with stated risks and effort without inventing costs", () => {
  const text = formatResultAnswer({
    initiative: "Mejora de atención",
    request_summary: "Reducir el tiempo de respuesta",
    next_step: "Probar el flujo con un grupo piloto",
    expected_outcome: "Atención más rápida para los clientes",
    risks: "Falta confirmar disponibilidad del equipo",
    effort_estimate: "Dos jornadas",
    cost: "No informado",
    id: "ISSUE-204",
  });

  assert.match(text, /Proyecto \/ Tema: Mejora de atención/);
  assert.match(text, /Qué se pidió: Reducir el tiempo de respuesta/);
  assert.match(text, /Qué debe hacer \/ Estado: Probar el flujo con un grupo piloto/);
  assert.match(text, /Qué se logrará: Atención más rápida para los clientes/);
  assert.match(text, /Riesgos: Falta confirmar disponibilidad del equipo/);
  assert.match(text, /Costo: no especificado\. Esfuerzo: Dos jornadas/);
  assert.doesNotMatch(text, /ISSUE-204|No informado/);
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
    assert.match(text, /Qué debe hacer \/ Estado: Preparar informe/);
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

  assert.match(prompt, /español natural y profesional/);
  assert.match(prompt, /informe ejecutivo breve/);
  assert.match(prompt, /Riesgos y costo \/ esfuerzo/);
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

  assert.match(card.textContent, /Qué debe hacer \/ Estado: Preparar informe/);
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
  assert.equal(
    formatResultAnswer("Contexto de la conversación: Mi respuesta: Revisar issue #42 (PR-209)."),
    "Revisar.",
  );
  assert.equal(
    formatResultAnswer("Proyecto: Mejora del servicio. Actualizado (2026-12-14T23:45:00Z)."),
    "Proyecto: Mejora del servicio.",
  );
});
