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
const helpers = `${app.slice(start, renderEnd)}\nmodule.exports = { resultFields, formatResultAnswer, renderResult };`;
const { resultFields, formatResultAnswer } = vm.runInNewContext(helpers, {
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
    "Asunto / ID", "Título", "Estado", "Enlace", "Tarea", "Resumen",
  ]);
  assert.match(text, /Asunto \/ ID: COIPO-123/);
  assert.doesNotMatch(text, /No mostrar este prompt|prompt|protocol/);
});

test("parses embedded and escaped JSON without exposing mailbox protocol noise", () => {
  const embedded = 'Respuesta: {"protocol":"coipo-mailbox-v1","task":"Preparar informe","request_id":"r-42"}';
  const escaped = `Resultado: ${JSON.stringify(JSON.stringify({
    protocol: "coipo-mailbox-v1",
    task: "Preparar informe",
    request_id: "r-42",
  }))}`;
  const backslashEscaped = String.raw`Respuesta: {\"protocol\":\"coipo-mailbox-v1\",\"task\":\"Preparar informe\",\"request_id\":\"r-42\"}`;

  for (const answer of [embedded, escaped, backslashEscaped]) {
    const text = formatResultAnswer(answer);
    assert.match(text, /Asunto \/ ID: r-42/);
    assert.match(text, /Tarea: Preparar informe/);
    assert.doesNotMatch(text, /coipo-mailbox-v1|protocol/);
  }
});

test("renders readable JSON fields without showing the input prompt or raw JSON", () => {
  const prompt = "Texto de entrada que debe permanecer oculto";
  const rawJson = '{"protocol":"coipo-mailbox-v1","task":"Preparar informe"}';
  const card = renderResult({
    prompt,
    answer: `Respuesta del servidor: ${rawJson}`,
  });

  assert.match(card.textContent, /Tarea: Preparar informe/);
  assert.doesNotMatch(card.textContent, /Texto de entrada|coipo-mailbox-v1|protocol/);
});

test("keeps the original answer only when it cannot be parsed as JSON", () => {
  const answer = "La respuesta libre de JARVIS.";
  assert.equal(formatResultAnswer(answer), answer);
  assert.equal(formatResultAnswer('{"id":'), '{"id":');
});
