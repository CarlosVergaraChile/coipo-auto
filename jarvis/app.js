"use strict";

const instruction = document.getElementById("instruction");
const copy = document.getElementById("copy-instruction");
const status = document.getElementById("instruction-status");

instruction.value = "";
instruction.disabled = false;
instruction.addEventListener("input", () => {
  copy.disabled = !instruction.value.trim();
  status.textContent = "";
});

copy.addEventListener("click", async () => {
  const text = instruction.value.trim();
  if (!text) return;

  try {
    await navigator.clipboard.writeText(text);
    status.textContent = "Instrucción copiada. Pégala en ChatGPT.";
  } catch {
    instruction.focus();
    instruction.select();
    status.textContent = "Copia el texto seleccionado con el menú de tu dispositivo.";
  }
});

window.addEventListener("pageshow", (event) => {
  if (!event.persisted) return;
  instruction.value = "";
  copy.disabled = true;
  status.textContent = "";
});
