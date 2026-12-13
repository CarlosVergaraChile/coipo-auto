"""Product and deliverable package factory with deterministic P3 verification for JARVIS (COIPO)."""

from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from pmoa.jarvis_opportunities import (
    DEFAULT_REPO_ROOT,
    EXCLUDED_ENTITY_PATTERNS,
    PII_PATTERNS,
    slugify_opportunity_id,
    validate_opportunity_policy,
)

INTERNAL_DRAFT_BANNER = "[BORRADOR INTERNO — NO ENVIAR SIN APROBACIÓN HUMANA]"
DEFAULT_DELIVERABLES_ROOT = DEFAULT_REPO_ROOT / "pmoa/deliverables"

PRODUCT_CATALOG = {
    "HealthEye": {
        "repo": "CarlosVergaraChile/healtheye-lab",
        "verified_assets": [
            "HealthEye-Visual-20.3.html (tablero 24 meses, exportación PDF/CSV)",
            "hospital_intake.v1.json (contrato agregado y seudonimizado PAC-/CEN-)",
            "Bloque 2B cerrado · CERTIFICACIÓN_R7_2A2",
        ],
        "target_buyer": "Dirección Médica, Subdirección de Operaciones/Pabellón, Control de Gestión/Finanzas",
        "operational_pain": "Listas de espera quirúrgicas bloqueadas por camas/URPA/UCI, suspensiones evitables y CAPEX/OPEX sin trazabilidad.",
        "min_data_intake": "Snapshot agregado y seudonimizado (OR/URPA/UCI/WARD, lista espera opaca PAC-, censo CEN-, estancias y costos unitarios locales; cero RUT/RUN).",
        "demo_caveat": "Escenario sintético semilla 42; no constituye ahorro garantizado ni producción hospitalaria observada.",
    },
    "QxFlow": {
        "repo": "CarlosVergaraChile/QxFlow",
        "verified_assets": [
            "demo/QxFlow.html offline + src/engine/rem20Engine.ts",
            "pmoa/evidence/issue-134/check.txt (5/5 pruebas + Chromium 1440/390/320px)",
        ],
        "target_buyer": "Subdirección Quirúrgica, Jefatura de Pabellones, Dirección Hospitalaria",
        "operational_pain": "Impacto de ampliar programación (p. ej. CRR 3,4 -> 5,3) sobre suspensiones, lista de espera y cuello de camas.",
        "min_data_intake": "Tabla agregada REM-20 / A21 o series semanales agregadas de pabellones activos, cirugías por día hábil, suspensiones y ocupación UCI/sala (sin RUT/RUN).",
        "demo_caveat": "Promedios sintéticos semilla 42; campos sin fuente local permanecen marcados en 'sin dato'.",
    },
    "AquaEye": {
        "repo": "CarlosVergaraChile/AquaEye",
        "verified_assets": [
            "Decision Desk offline (pmoa/evidence/issue-134/AquaEye.html)",
            "14/14 pruebas PASS (decision-desk + import-csv) + Chromium 390/1366px",
        ],
        "target_buyer": "Gerencia de Operaciones, Finanzas, Planificación Productiva (acuicultura/concesiones)",
        "operational_pain": "Decisiones evaluadas con cifras puntuales optimistas sin sensibilización por rangos ni trazabilidad de fuentes.",
        "min_data_intake": "CSV estricto en una moneda y horizonte (alternativa;moneda;horizonte;beneficio_min/base/max;costo_min/base/max;fuente;supuestos), máx. 10 alternativas.",
        "demo_caveat": "Sensibilización determinista (+25%/+50% sobrecosto); no es modelo biológico ni financiero predictivo.",
    },
    "PostalEye": {
        "repo": "CarlosVergaraChile/ingenieriadegestion-web",
        "verified_assets": [
            "postal/index.html?demo (vista aislada V31 + exportación CSV)",
            "pmoa/evidence/issue-134/postal.txt (Chromium 1440/820/390/320px)",
        ],
        "target_buyer": "Gerencia de Operaciones Postales, Logística de Distribución y Última Milla",
        "operational_pain": "Brecha de cobertura diaria y desbalance entre dotación de carteros y flota especializada bajo demanda base o peak.",
        "min_data_intake": "Series diarias agregadas (dailyVolume, massShare, preclassified, branchDaily, carters, deliveryRate) + costos unitarios reales.",
        "demo_caveat": "Cifras simuladas V31 excluyendo inversión e implementación hasta calibrar con datos locales.",
    },
}

UNAPPROVED_HYPOTHESES = {
    "approved": False,
    "diagnostico_uf_range": [120, 250],
    "piloto_uf_range": [350, 700],
    "continuidad_mensual_uf_range": [80, 220],
    "warning": "HIPÓTESIS COMERCIALES INTERNAS NO APROBADAS. No son precios vigentes ni cotizaciones.",
}

FORBIDDEN_HTML_PATTERNS = (
    re.compile(r"<script[^>]+src=", re.IGNORECASE),
    re.compile(r"<link[^>]+rel=[\"']?stylesheet[\"']?[^>]+href=[\"']?https?://", re.IGNORECASE),
    re.compile(r"https?://", re.IGNORECASE),
    re.compile(r"\blocalStorage\b", re.IGNORECASE),
    re.compile(r"\bsessionStorage\b", re.IGNORECASE),
    re.compile(r"\bfetch\s*\(", re.IGNORECASE),
)


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _product_meta(product_name: str) -> dict:
    if product_name in PRODUCT_CATALOG:
        return PRODUCT_CATALOG[product_name]
    return {
        "repo": "CarlosVergaraChile/coipo-auto (nuevo micro-producto candidato)",
        "verified_assets": ["Especificación de micro-producto offline generada por JARVIS Product Factory"],
        "target_buyer": "Gerencia de Operaciones / Control de Gestión (sujeto a validación)",
        "operational_pain": "Brecha operativa y trazabilidad cuantitativa de capacidad, costos y cumplimiento.",
        "min_data_intake": "Series operativas agregadas sin datos personales (Ley N° 21.719).",
        "demo_caveat": "Prototipo conceptual offline; requiere calibración con datos locales.",
    }


def _render_opportunity_brief(opportunity: dict, enrichment_note: str = "") -> str:
    opp_id = opportunity["opportunity_id"]
    entity = opportunity.get("entity") or "Entidad sin especificar"
    products = opportunity.get("products") or ["Custom-MicroProduct"]
    tier = opportunity.get("priority_tier") or "priority_2"
    deis_code = opportunity.get("deis_code") or "no_aplica_o_pendiente"
    score_info = opportunity.get("score") or {}
    signals = opportunity.get("public_data_signals") or []

    product_blocks = []
    for pname in products:
        meta = _product_meta(pname)
        assets_md = "\n".join(f"  - {a}" for a in meta["verified_assets"])
        product_blocks.append(
            f"### Producto candidato: {pname}\n"
            f"- **Repositorio base:** `{meta['repo']}`\n"
            f"- **Comprador objetivo:** {meta['target_buyer']}\n"
            f"- **Dolor operativo:** {meta['operational_pain']}\n"
            f"- **Activos verificados:**\n{assets_md}\n"
            f"- **Ingesta mínima sin PII (Ley 20.584 / 21.719):** {meta['min_data_intake']}\n"
            f"- **Resguardo de simulación:** {meta['demo_caveat']}\n"
        )

    signals_md = "\n".join(
        f"- `{s.get('source_id')}` ({s.get('source_name')}) — estado: `{s.get('verification_status') or s.get('observed_via')}` — URL: {s.get('portal_url') or s.get('ckan_url') or 'sin_url'}"
        for s in signals
    ) or "- Sin señales de catálogo asociadas todavía."

    reqs = opportunity.get("required_validations") or []
    reqs_md = "\n".join(f"- [ ] {r}" for r in reqs) if reqs else "- [x] Cuenta Prioridad 1 confirmada en cartera interna (sujeta a aprobación humana antes de envío)."

    enrichment_block = ""
    if enrichment_note and enrichment_note.strip():
        enrichment_block = (
            "\n---\n\n## Notas Complementarias de Agente Local (Borrador Asistido)\n\n"
            f"{enrichment_note.strip()}\n"
        )

    return (
        f"{INTERNAL_DRAFT_BANNER}\n\n"
        f"# Paquete de Oportunidad y Producto — {opportunity.get('title')}\n\n"
        f"- **ID de oportunidad:** `{opp_id}`\n"
        f"- **Entidad objetivo:** {entity}\n"
        f"- **Código DEIS / Referencia:** `{deis_code}`\n"
        f"- **Prioridad cartera:** `{tier}`\n"
        f"- **Puntaje determinista JARVIS:** `{score_info.get('total', 0)}/100` (`{json.dumps(score_info.get('breakdown', {}), ensure_ascii=False)}`)\n"
        f"- **Nivel de evidencia primario:** `{opportunity.get('evidence_level')}`\n"
        f"- **Generado (UTC):** `{utc_now()}`\n\n"
        "---\n\n"
        "## 1. Separación Obligatoria (Evidencia Real vs Demo Simulada vs Hipótesis)\n\n"
        "| Plano | Contenido en este paquete | Regla obligatoria |\n"
        "| :--- | :--- | :--- |\n"
        "| **1. Evidencia verificada real** | Código fuente/pruebas citadas en catálogo COIPO, metadatos CKAN/DEIS enlazados abajo y checksums `SHA256SUMS.txt` de este paquete. | Citable como capacidad comprobada y fuente pública con limitaciones explícitas. |\n"
        "| **2. Demo simulada offline** | Tablero interactivo `prototype/index.html` con parámetros editables de capacidad, demanda y sensibilidad. | **Nunca** presentar como ahorro garantizado ni operación observada del cliente. |\n"
        f"| **3. Hipótesis comerciales no aprobadas** | Referencias internas `UF {UNAPPROVED_HYPOTHESES['diagnostico_uf_range'][0]}–{UNAPPROVED_HYPOTHESES['diagnostico_uf_range'][1]}` (diagnóstico), `UF {UNAPPROVED_HYPOTHESES['piloto_uf_range'][0]}–{UNAPPROVED_HYPOTHESES['piloto_uf_range'][1]}` (piloto), `UF {UNAPPROVED_HYPOTHESES['continuidad_mensual_uf_range'][0]}–{UNAPPROVED_HYPOTHESES['continuidad_mensual_uf_range'][1]}/mes`. | **{UNAPPROVED_HYPOTHESES['warning']}** |\n\n"
        "---\n\n"
        "## 2. Encaje de Producto y Requisitos de Datos (Cero PII)\n\n"
        + "\n".join(product_blocks)
        + "\n---\n\n"
        "## 3. Señales de Fuentes Públicas Trazables\n\n"
        + signals_md
        + "\n\n---\n\n"
        "## 4. Cadencia Recomendada por Hitos\n\n"
        "1. **Etapa 1 · Diagnóstico acotado (2–3 semanas):** ingesta seudonimizada, línea base auditable, replay retrospectivo y compuerta de factibilidad.\n"
        "2. **Etapa 2 · Piloto por hitos (4–8 semanas):** comparación controlada vs programación habitual sin intervenir sistemas críticos en producción.\n"
        "3. **Etapa 3 · Continuidad (revisión trimestral):** recalibración mensual y seguimiento de KPIs acordados.\n\n"
        "---\n\n"
        "## 5. Compuerta de Validación y Aprobación Humana (Carlos)\n\n"
        f"{reqs_md}\n"
        "- [ ] Confirmar contraparte nominal y canal autorizado por Carlos Vergara del Río.\n"
        "- [ ] Aprobar alcance, modalidad de contratación y tarifas oficiales (nunca usar hipótesis sin aprobación).\n"
        "- [ ] Autorizar expresamente antes de cualquier contacto externo o despliegue.\n"
        + enrichment_block
    )


def _render_blueprint(opportunity: dict) -> dict:
    products = opportunity.get("products") or ["Custom-MicroProduct"]
    intake_contracts = {p: _product_meta(p)["min_data_intake"] for p in products}
    return {
        "schema_version": "jarvis-product-blueprint-v1",
        "banner": INTERNAL_DRAFT_BANNER,
        "opportunity_id": opportunity["opportunity_id"],
        "title": opportunity.get("title"),
        "target_entity": opportunity.get("entity"),
        "deis_code": opportunity.get("deis_code"),
        "priority_tier": opportunity.get("priority_tier"),
        "products": products,
        "evidence_level": opportunity.get("evidence_level"),
        "score": opportunity.get("score"),
        "public_data_signals": opportunity.get("public_data_signals") or [],
        "data_intake_contract": {
            "pii_allowed": False,
            "applicable_laws": ["Ley N° 20.584", "Ley N° 21.719"],
            "per_product": intake_contracts,
        },
        "commercial_hypotheses_unapproved": UNAPPROVED_HYPOTHESES,
        "acceptance_criteria": [
            "Contiene banner de borrador interno y separación de los 3 planos.",
            "Cero datos personales identificables (RUT/RUN/ficha clínica).",
            "Prototipo HTML offline sin CDNs externos, sin fetch y sin almacenamiento en navegador.",
            "Verificación determinista P3 de hashes SHA256SUMS.txt.",
        ],
        "human_gates": [
            "Aprobación expresa de Carlos para tarifas, contraparte y envío.",
            "Sin despliegues ni modificaciones a sistemas productivos.",
        ],
        "generated_at_utc": utc_now(),
    }


def _render_offline_prototype(opportunity: dict) -> str:
    """Render an offline self-contained HTML prototype (zero external CDNs/storage/PII)."""
    title = html.escape(str(opportunity.get("title") or "JARVIS Micro-Producto"))
    entity = html.escape(str(opportunity.get("entity") or "Entidad"))
    opp_id = html.escape(str(opportunity.get("opportunity_id") or "opp"))
    products = [str(p) for p in (opportunity.get("products") or ["HealthEye"])]
    products_label = html.escape(" + ".join(products))
    deis_raw = str(opportunity.get("deis_code") or "N/D")
    deis_label = html.escape(deis_raw)

    is_postal = any("postal" in p.lower() for p in products)
    is_aqua = any("aqua" in p.lower() for p in products)
    if is_postal:
        lbl_cap = "Dotación activa / vehículos disponibles"
        val_cap = "45"
        lbl_dem = "Demanda diaria estimada (envíos)"
        val_dem = "40000"
        lbl_rate = "Productividad unitaria (envíos/jornada)"
        val_rate = "850"
        lbl_unit = "envíos/día"
    elif is_aqua:
        lbl_cap = "Centros / unidades operativas"
        val_cap = "8"
        lbl_dem = "Demanda meta por ciclo (unidades)"
        val_dem = "1200"
        lbl_rate = "Capacidad nominal por unidad"
        val_rate = "135"
        lbl_unit = "unidades/ciclo"
    else:
        lbl_cap = "Pabellones o recursos activos diarios"
        val_cap = "6"
        lbl_dem = "Demanda objetivo semanal (procedimientos)"
        val_dem = "150"
        lbl_rate = "Rendimiento por recurso-día"
        val_rate = "4.2"
        lbl_unit = "casos/semana"

    baseline_notes = []
    for sig in (opportunity.get("public_data_signals") or [])[:6]:
        if isinstance(sig, dict):
            sname = html.escape(str(sig.get("source_name") or sig.get("source_id") or "Fuente"))
            sver = html.escape(str(sig.get("verification_status") or sig.get("observed_via") or "catálogo"))
            baseline_notes.append(f"<li><strong>{sname}</strong> · estado: <code>{sver}</code></li>")
    signals_html = "\n".join(baseline_notes) or "<li>Sin fuentes públicas asociadas.</li>"

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:;" />
  <title>JARVIS (COIPO) · Prototipo Offline — {title}</title>
  <style>
    :root {{ --bg: #0f172a; --card: #1e293b; --ink: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --warn: #fbbf24; --ok: #34d399; --bad: #f87171; }}
    * {{ box-sizing: border-box; font-family: system-ui, -apple-system, Segoe UI, sans-serif; }}
    body {{ margin: 0; background: var(--bg); color: var(--ink); padding: 24px; line-height: 1.5; }}
    .wrap {{ max-width: 960px; margin: 0 auto; display: grid; gap: 16px; }}
    .banner {{ background: #451a03; border: 1px solid var(--warn); color: #fde68a; padding: 12px 16px; border-radius: 8px; font-weight: 600; }}
    .card {{ background: var(--card); border: 1px solid #334155; border-radius: 10px; padding: 18px; }}
    h1, h2 {{ margin: 0 0 8px 0; }}
    .meta {{ color: var(--muted); font-size: 0.9rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }}
    label {{ display: block; font-size: 0.85rem; color: var(--muted); margin-bottom: 4px; }}
    input {{ width: 100%; padding: 8px 10px; border-radius: 6px; border: 1px solid #475569; background: #0f172a; color: var(--ink); font-size: 1rem; }}
    .kpi {{ background: #0f172a; border: 1px solid #334155; border-radius: 8px; padding: 12px; }}
    .kpi .v {{ font-size: 1.5rem; font-weight: 700; color: var(--accent); }}
    .ok {{ color: var(--ok); }}
    .bad {{ color: var(--bad); }}
    button {{ background: var(--accent); color: #0f172a; border: none; padding: 10px 16px; border-radius: 6px; font-weight: 700; cursor: pointer; }}
    code {{ background: #0f172a; padding: 2px 6px; border-radius: 4px; }}
  </style>
</head>
<body>
  <main class="wrap">
    <div class="banner">{html.escape(INTERNAL_DRAFT_BANNER)} — Escenario de simulación offline (NO son resultados observados ni cotización aprobada).</div>
    <section class="card">
      <h1>{title}</h1>
      <div class="meta">ID: <code>{opp_id}</code> · Entidad: <strong>{entity}</strong> · DEIS/Ref: <code>{deis_label}</code> · Productos: <strong>{products_label}</strong></div>
    </section>
    <section class="card">
      <h2>1. Evidencia Pública Base (Solo Lectura)</h2>
      <ul>{signals_html}</ul>
    </section>
    <section class="card">
      <h2>2. Simulador Paramétrico de Capacidad vs Demanda (Escenario Sintético)</h2>
      <div class="grid">
        <div>
          <label for="capInput">{html.escape(lbl_cap)}</label>
          <input id="capInput" type="number" min="1" step="1" value="{val_cap}" autocomplete="off" />
        </div>
        <div>
          <label for="rateInput">{html.escape(lbl_rate)}</label>
          <input id="rateInput" type="number" min="0.1" step="0.1" value="{val_rate}" autocomplete="off" />
        </div>
        <div>
          <label for="demInput">{html.escape(lbl_dem)}</label>
          <input id="demInput" type="number" min="1" step="1" value="{val_dem}" autocomplete="off" />
        </div>
        <div>
          <label for="daysInput">Jornadas efectivas del horizonte</label>
          <input id="daysInput" type="number" min="1" step="1" value="5" autocomplete="off" />
        </div>
      </div>
      <div style="margin-top: 12px;">
        <button id="recalcBtn" type="button">Recalcular Escenario Simulado</button>
      </div>
      <div class="grid" style="margin-top: 16px;">
        <div class="kpi"><div class="meta">Capacidad simulada ({html.escape(lbl_unit)})</div><div id="capOut" class="v">—</div></div>
        <div class="kpi"><div class="meta">Brecha vs demanda</div><div id="gapOut" class="v">—</div></div>
        <div class="kpi"><div class="meta">Utilización proyectada</div><div id="utilOut" class="v">—</div></div>
        <div class="kpi"><div class="meta">Diagnóstico de restricción</div><div id="statusOut" class="v">—</div></div>
      </div>
    </section>
  </main>
  <script>
    (function () {{
      function num(id, fallback) {{
        var el = document.getElementById(id);
        var val = parseFloat(el ? el.value : "");
        return isFinite(val) && val > 0 ? val : fallback;
      }}
      function update() {{
        var cap = num("capInput", 1);
        var rate = num("rateInput", 1);
        var dem = num("demInput", 1);
        var days = num("daysInput", 1);
        var effectiveCap = cap * rate * (days / 5);
        var gap = effectiveCap - dem;
        var util = (dem / effectiveCap) * 100;
        document.getElementById("capOut").textContent = effectiveCap.toFixed(1);
        var gapEl = document.getElementById("gapOut");
        gapEl.textContent = (gap >= 0 ? "+" : "") + gap.toFixed(1);
        gapEl.className = "v " + (gap >= 0 ? "ok" : "bad");
        document.getElementById("utilOut").textContent = util.toFixed(1) + "%";
        var statusEl = document.getElementById("statusOut");
        if (gap < 0) {{
          statusEl.textContent = "DÉFICIT SIMULADO";
          statusEl.className = "v bad";
        }} else if (util > 85) {{
          statusEl.textContent = "HOLGURA ESTRECHA";
          statusEl.className = "v";
        }} else {{
          statusEl.textContent = "CAPACIDAD CUBIERTA";
          statusEl.className = "v ok";
        }}
      }}
      document.getElementById("recalcBtn").addEventListener("click", update);
      ["capInput", "rateInput", "demInput", "daysInput"].forEach(function (id) {{
        document.getElementById(id).addEventListener("input", update);
      }});
      update();
    }})();
  </script>
</body>
</html>
"""


def _check_inline_js_syntax(html_text: str) -> dict:
    """Validate inline JS syntax via `node --check` when Node.js is available."""
    match = re.search(r"<script>([\s\S]*?)</script>", html_text)
    if not match:
        return {"js_syntax_checked": False, "reason": "no_script_tag"}
    node_bin = shutil.which("node")
    if not node_bin:
        return {"js_syntax_checked": False, "reason": "node_not_installed"}
    script_body = match.group(1)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(script_body)
            tmp_path = Path(tf.name)
        proc = subprocess.run(
            [node_bin, "--check", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        return {
            "js_syntax_checked": True,
            "js_syntax_ok": proc.returncode == 0,
            "stderr": (proc.stderr or "").strip(),
        }
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def build_product_package(
    opportunity: dict,
    output_root: Path = DEFAULT_DELIVERABLES_ROOT,
    *,
    repo_root: Path = None,
    enrich_fn=None,
) -> dict:
    """Build a policy-compliant, P3-hashed product deliverable package for a qualified opportunity."""
    del repo_root  # Reserved for future local repo cross-checks without side effects
    ok, reasons = validate_opportunity_policy(opportunity)
    if not ok:
        raise ValueError(f"opportunity_rejected_by_policy: {','.join(reasons)}")

    opp_id = slugify_opportunity_id(opportunity.get("opportunity_id") or opportunity.get("entity") or "signal")
    norm_opp = dict(opportunity)
    norm_opp["opportunity_id"] = opp_id

    enrichment_note = ""
    if callable(enrich_fn):
        candidate_note = str(enrich_fn(norm_opp) or "").strip()
        for pat in (*EXCLUDED_ENTITY_PATTERNS, *PII_PATTERNS):
            if pat.search(candidate_note):
                raise ValueError("enrichment_rejected_by_policy")
        enrichment_note = candidate_note

    pkg_dir = Path(output_root) / opp_id
    proto_dir = pkg_dir / "prototype"
    proto_dir.mkdir(parents=True, exist_ok=True)

    brief_md = _render_opportunity_brief(norm_opp, enrichment_note=enrichment_note)
    blueprint_obj = _render_blueprint(norm_opp)
    prototype_html = _render_offline_prototype(norm_opp)
    js_check = _check_inline_js_syntax(prototype_html)

    files_content = {
        "opportunity-brief.md": brief_md.encode("utf-8"),
        "product-blueprint.json": (json.dumps(blueprint_obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "prototype/index.html": prototype_html.encode("utf-8"),
    }

    hashes = {}
    for rel, raw in sorted(files_content.items()):
        target = pkg_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        hashes[rel] = _sha256_bytes(raw)

    manifest = {
        "schema_version": "jarvis-delivery-manifest-v1",
        "opportunity_id": opp_id,
        "banner": INTERNAL_DRAFT_BANNER,
        "generated_at_utc": utc_now(),
        "js_check": js_check,
        "files": {rel: {"sha256": digest, "bytes": len(files_content[rel])} for rel, digest in sorted(hashes.items())},
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    (pkg_dir / "delivery-manifest.json").write_bytes(manifest_bytes)
    hashes["delivery-manifest.json"] = _sha256_bytes(manifest_bytes)

    sha_lines = [f"{hashes[rel]}  {rel}" for rel in sorted(hashes)]
    (pkg_dir / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    verification = verify_product_package(pkg_dir)
    if not verification["ok"]:
        raise RuntimeError(f"package_verification_failed: {verification['errors']}")

    return {
        "ok": True,
        "opportunity_id": opp_id,
        "package_dir": str(pkg_dir),
        "files": sorted(hashes.keys()) + ["SHA256SUMS.txt"],
        "sha256sums_sha256": _sha256_bytes((pkg_dir / "SHA256SUMS.txt").read_bytes()),
        "verification": verification,
        "js_check": js_check,
    }


def verify_product_package(package_dir: Path) -> dict:
    """Deterministically verify P3 integrity, policy compliance, and offline HTML safety."""
    pkg = Path(package_dir)
    errors = []
    required = [
        "opportunity-brief.md",
        "product-blueprint.json",
        "prototype/index.html",
        "delivery-manifest.json",
        "SHA256SUMS.txt",
    ]
    for rel in required:
        if not (pkg / rel).is_file():
            errors.append(f"missing_file:{rel}")
    if errors:
        return {"ok": False, "package_dir": str(pkg), "verified_files": 0, "errors": errors}

    brief_text = (pkg / "opportunity-brief.md").read_text(encoding="utf-8")
    if INTERNAL_DRAFT_BANNER not in brief_text:
        errors.append("missing_internal_draft_banner")

    proto_text = (pkg / "prototype/index.html").read_text(encoding="utf-8")
    if INTERNAL_DRAFT_BANNER not in proto_text:
        errors.append("missing_prototype_banner")
    for pat in FORBIDDEN_HTML_PATTERNS:
        if pat.search(proto_text):
            errors.append(f"forbidden_prototype_pattern:{pat.pattern}")

    for label, text in (("brief", brief_text), ("prototype", proto_text)):
        for pat in EXCLUDED_ENTITY_PATTERNS:
            if pat.search(text):
                errors.append(f"excluded_entity_in_{label}")
        for pat in PII_PATTERNS:
            if pat.search(text):
                errors.append(f"pii_in_{label}")

    try:
        blueprint = json.loads((pkg / "product-blueprint.json").read_text(encoding="utf-8"))
        if blueprint.get("banner") != INTERNAL_DRAFT_BANNER:
            errors.append("invalid_blueprint_banner")
        if (blueprint.get("data_intake_contract") or {}).get("pii_allowed") is not False:
            errors.append("blueprint_must_forbid_pii")
    except Exception as exc:
        errors.append(f"invalid_blueprint_json:{exc}")

    sha_entries = {}
    for line in (pkg / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            errors.append(f"malformed_sha256_line:{stripped[:40]}")
            continue
        digest, rel_path = parts[0], parts[1].strip()
        sha_entries[rel_path] = digest

    expected_hashed_files = {"opportunity-brief.md", "product-blueprint.json", "prototype/index.html", "delivery-manifest.json"}
    missing_hashes = expected_hashed_files - set(sha_entries.keys())
    if missing_hashes:
        errors.append(f"missing_sha_entries:{','.join(sorted(missing_hashes))}")

    verified_files = 0
    for rel_path, expected_digest in sorted(sha_entries.items()):
        target = (pkg / rel_path).resolve()
        if not target.is_relative_to(pkg.resolve()) or not target.is_file():
            errors.append(f"missing_hashed_target:{rel_path}")
            continue
        actual = _sha256_bytes(target.read_bytes())
        if actual != expected_digest:
            errors.append(f"sha256_mismatch:{rel_path}")
        else:
            verified_files += 1

    return {
        "ok": len(errors) == 0,
        "package_dir": str(pkg),
        "verified_files": verified_files,
        "errors": errors,
    }
