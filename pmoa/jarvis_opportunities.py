"""Deterministic opportunity discovery, policy filtering, scoring, and persistence for JARVIS (COIPO)."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import unicodedata
from urllib.request import ProxyHandler, Request, build_opener

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OPPORTUNITIES_FILE = DEFAULT_REPO_ROOT / "pmoa/state/opportunities.json"

EVIDENCE_LEVELS = ("verified_real", "simulated_demo", "unapproved_hypothesis")
LIFECYCLE_STATES = (
    "discovered",
    "qualified",
    "product_drafted",
    "awaiting_human_approval",
    "archived",
    "excluded_by_policy",
)
KNOWN_VERIFIED_PRODUCTS = frozenset({"HealthEye", "QxFlow", "AquaEye", "PostalEye"})

EXCLUDED_ENTITY_PATTERNS = (
    re.compile(r"\bmop\b", re.IGNORECASE),
    re.compile(r"ministerio\s+de\s+obras\s+p[uú]blicas", re.IGNORECASE),
    re.compile(r"carlos\s+solar", re.IGNORECASE),
)

PII_PATTERNS = (
    re.compile(r"\b\d{1,2}\.\d{3}\.\d{3}-[0-9kK]\b"),
    re.compile(r"\b\d{7,8}-[0-9kK]\b"),
    re.compile(r"\bficha\s+cl[ií]nica\b", re.IGNORECASE),
    re.compile(r"\bhistoria\s+cl[ií]nica\b", re.IGNORECASE),
    re.compile(r"[A-Za-z0-9._%+-]+@(gmail|hotmail|outlook|yahoo)\.com\b", re.IGNORECASE),
)

CANONICAL_ENTITY_SLUGS = {
    "hospital el carmen de maipu": "opp-hec-healtheye-qxflow",
    "instituto de neurocirugia": "opp-inca-healtheye-qxflow",
    "hospital clinico universidad de chile": "opp-hcuch-healtheye-qxflow",
    "correos de chile": "opp-correos-postaleye",
    "concesiones e industrial de propiedad confirmada": "opp-concesiones-cartera-p1",
    "intervial": "opp-intervial-concesiones-p2",
    "aguas andinas": "opp-aguas-andinas-sanitaria-p2",
    "aguas del valle": "opp-aguas-del-valle-sanitaria-p2",
    "hospital dr sotero del rio": "opp-sotero-del-rio-salud-p2",
    "hospital barros luco trudeau": "opp-barros-luco-salud-p2",
}

PRESERVED_LIFECYCLE_STATES = frozenset({"product_drafted", "awaiting_human_approval", "archived"})


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in norm if not unicodedata.combining(ch))


def slugify_opportunity_id(text: str) -> str:
    """Return a validated lowercase opp-<slug> identifier matching ^[a-z0-9][a-z0-9_-]{1,63}$."""
    cleaned = _strip_accents(str(text or "")).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    if not slug:
        slug = "signal"
    if slug.startswith("opp-"):
        candidate = slug[:64]
    else:
        candidate = f"opp-{slug}"[:64]
    return candidate.rstrip("-_") or "opp-signal"


def _canonical_id_for_portfolio(entity: str, products: list) -> str:
    low = _strip_accents(entity or "").lower()
    for needle, opp_id in CANONICAL_ENTITY_SLUGS.items():
        if needle in low:
            return opp_id
    suffix = "-".join(_strip_accents(p).lower() for p in (products or []))
    base = f"{entity}-{suffix}" if suffix else entity
    return slugify_opportunity_id(base)


def validate_opportunity_policy(opp: dict) -> tuple:
    """Validate ownership exclusions, MOP freeze, zero-PII guard, and evidence level."""
    if not isinstance(opp, dict):
        return False, ["invalid_opportunity_object"]
    reasons = []
    evidence_level = str(opp.get("evidence_level") or "").strip()
    if evidence_level not in EVIDENCE_LEVELS:
        reasons.append(f"invalid_evidence_level:{evidence_level or 'missing'}")

    text_fields = [
        str(opp.get("opportunity_id") or ""),
        str(opp.get("title") or ""),
        str(opp.get("entity") or ""),
        str(opp.get("summary") or ""),
        str(opp.get("source_url") or ""),
        " ".join(str(p) for p in (opp.get("products") or [])),
    ]
    joined = "\n".join(text_fields)

    for pattern in EXCLUDED_ENTITY_PATTERNS:
        if pattern.search(joined):
            reasons.append(f"excluded_entity_pattern:{pattern.pattern}")

    for pattern in PII_PATTERNS:
        if pattern.search(joined):
            reasons.append("pii_detected")
            break

    return (len(reasons) == 0), reasons


def score_opportunity(opp: dict) -> dict:
    """Compute a deterministic 0-100 opportunity score with explicit breakdown."""
    if not isinstance(opp, dict):
        return {
            "total": 0,
            "breakdown": {
                "priority_score": 0,
                "product_fit_score": 0,
                "evidence_score": 0,
                "freshness_score": 0,
            },
        }

    tier = str(opp.get("priority_tier") or "new").strip().lower()
    if tier in ("priority_1", "p1", "priority_1_confirmed"):
        priority_score = 35
    elif tier in ("priority_2", "p2", "priority_2_validation_required"):
        priority_score = 15
    else:
        priority_score = 10

    products = [str(p).strip() for p in (opp.get("products") or []) if str(p).strip()]
    verified_overlap = [p for p in products if p in KNOWN_VERIFIED_PRODUCTS]
    if verified_overlap:
        product_fit_score = 25
    elif products:
        product_fit_score = 15
    else:
        product_fit_score = 5

    ev = str(opp.get("evidence_level") or "unapproved_hypothesis").strip()
    signals = opp.get("public_data_signals") or []
    verified_signals = [s for s in signals if isinstance(s, dict) and s.get("reachable", True)]
    if ev == "verified_real" and verified_signals:
        evidence_score = 25
    elif ev == "verified_real":
        evidence_score = 20
    elif ev == "simulated_demo":
        evidence_score = 15
    else:
        evidence_score = 5

    freshness_score = 0
    if any(isinstance(s, dict) and (s.get("last_modified") or s.get("updated_at_utc")) for s in signals):
        freshness_score += 5
    if any(isinstance(s, dict) and (int(s.get("artifacts_count") or 0) > 0 or s.get("ckan_url")) for s in signals):
        freshness_score += 5
    if opp.get("deis_code"):
        freshness_score += 5
    freshness_score = min(15, freshness_score)

    policy_ok, _ = validate_opportunity_policy(opp)
    total = 0 if not policy_ok else (priority_score + product_fit_score + evidence_score + freshness_score)
    return {
        "total": total,
        "breakdown": {
            "priority_score": priority_score,
            "product_fit_score": product_fit_score,
            "evidence_score": evidence_score,
            "freshness_score": freshness_score,
        },
    }


def _signals_for_products(products: list, catalog_sources: list) -> list:
    p_set = {p.lower() for p in products}
    matched = []
    for src in catalog_sources:
        src_products = {str(sp).strip().lower() for sp in (src.get("products") or [])}
        if not (p_set & src_products):
            continue
        ver_status = str(src.get("verification_status") or "")
        if "MOP SUSPENDIDO" in " ".join(src.get("products") or []) or "mop" in str(src.get("id") or "").lower():
            continue
        matched.append({
            "source_id": src.get("id"),
            "source_name": src.get("source_name"),
            "institution": src.get("institution"),
            "portal_url": src.get("portal_url"),
            "verification_status": ver_status,
            "period": src.get("period"),
            "reachable": True,
            "artifacts_count": len(src.get("artifacts") or []),
            "observed_via": "catalog_json",
        })
    return matched


def _infer_products_for_p2(entity: str) -> list:
    low = _strip_accents(entity or "").lower()
    if "hospital" in low:
        return ["HealthEye", "QxFlow"]
    if "aguas" in low:
        return ["Sanitarias-MicroProduct"]
    if "intervial" in low:
        return ["Concesiones-Ops-MicroProduct"]
    return ["Custom-MicroProduct"]


def load_portfolio_opportunities(repo_root: Path) -> list:
    """Load confirmed Priority 1 and validation-gated Priority 2 opportunities without inventiveness."""
    root = Path(repo_root)
    cartera_path = root / "docs/commercial/cartera-20-pilotos.json"
    catalog_path = root / "docs/data-library/catalog.json"

    if not cartera_path.is_file():
        return []
    cartera = json.loads(cartera_path.read_text(encoding="utf-8"))
    catalog_sources = []
    if catalog_path.is_file():
        catalog_sources = json.loads(catalog_path.read_text(encoding="utf-8")).get("sources") or []

    priorities = cartera.get("priorities") or {}
    stamp = utc_now()
    items = []

    for entry in priorities.get("priority_1_confirmed") or []:
        entity = str(entry.get("entity") or "").strip()
        products = [str(p).strip() for p in (entry.get("products") or []) if str(p).strip()]
        opp_id = _canonical_id_for_portfolio(entity, products)
        signals = _signals_for_products(products, catalog_sources)
        has_verified_public = any(
            str(s.get("verification_status") or "").startswith("VERIFICADO")
            for s in signals
        )
        opp = {
            "opportunity_id": opp_id,
            "title": f"{entity} — {' + '.join(products) if products else 'Piloto'}",
            "entity": entity,
            "priority_tier": "priority_1",
            "products": products,
            "deis_code": entry.get("deis_code"),
            "drive_folder_id": entry.get("drive_folder_id"),
            "source_portfolio_status": entry.get("status") or "BORRADOR_INTERNO_SIN_ENVIO",
            "required_validations": [],
            "evidence_level": "verified_real" if has_verified_public else "simulated_demo",
            "public_data_signals": signals,
            "actionable_gap": (
                f"Calibrar paquete demostrativo con fuentes públicas verificadas para {', '.join(products)} sin envío externo."
            ),
            "source_url": "docs/commercial/cartera-20-pilotos.json",
            "status": "qualified",
            "discovered_at_utc": stamp,
            "updated_at_utc": stamp,
        }
        policy_ok, policy_reasons = validate_opportunity_policy(opp)
        opp["policy_ok"] = policy_ok
        opp["policy_reasons"] = policy_reasons
        if not policy_ok:
            opp["status"] = "excluded_by_policy"
        opp["score"] = score_opportunity(opp)
        items.append(opp)

    for entry in priorities.get("priority_2_validation_required") or []:
        entity = str(entry.get("entity") or "").strip()
        products = _infer_products_for_p2(entity)
        opp_id = _canonical_id_for_portfolio(entity, products)
        reqs = list(entry.get("required_validations") or [])
        opp = {
            "opportunity_id": opp_id,
            "title": f"{entity} — Validación previa requerida ({', '.join(products)})",
            "entity": entity,
            "priority_tier": "priority_2",
            "products": products,
            "deis_code": None,
            "drive_folder_id": None,
            "source_portfolio_status": "BLOQUEADA_VALIDACION_OFICIAL",
            "required_validations": reqs,
            "evidence_level": "unapproved_hypothesis",
            "public_data_signals": _signals_for_products(products, catalog_sources),
            "actionable_gap": (
                "Requiere verificación oficial de fuente con fecha/URL, comprador y mecanismo de contratación."
            ),
            "source_url": "docs/commercial/cartera-20-pilotos.json",
            "status": "discovered",
            "discovered_at_utc": stamp,
            "updated_at_utc": stamp,
        }
        policy_ok, policy_reasons = validate_opportunity_policy(opp)
        opp["policy_ok"] = policy_ok
        opp["policy_reasons"] = policy_reasons
        if not policy_ok:
            opp["status"] = "excluded_by_policy"
        opp["score"] = score_opportunity(opp)
        items.append(opp)

    return items


def scan_ckan_public_datasets(catalog_path: Path, *, opener=None, timeout=10.0) -> list:
    """Query public CKAN package_show URLs from catalog.json in read-only mode."""
    path = Path(catalog_path)
    if not path.is_file():
        return []
    sources = json.loads(path.read_text(encoding="utf-8")).get("sources") or []
    op = opener or build_opener(ProxyHandler({}))
    signals = []
    stamp = utc_now()

    for src in sources:
        src_products = [str(p).strip() for p in (src.get("products") or []) if str(p).strip()]
        if any("MOP" in p.upper() for p in src_products) or "mop" in str(src.get("id") or "").lower():
            continue
        ckan_urls = [
            str(art.get("url") or "").strip()
            for art in (src.get("artifacts") or [])
            if isinstance(art, dict) and "package_show" in str(art.get("url") or "")
        ]
        for url in ckan_urls:
            req = Request(url, headers={"Accept": "application/json", "User-Agent": "COIPO-JARVIS-Mission/1.0"})
            try:
                with op.open(req, timeout=float(timeout)) as resp:
                    payload = json.loads(resp.read(524288).decode("utf-8"))
                result = payload.get("result") if isinstance(payload, dict) else None
                resources = (result or {}).get("resources") or []
                latest_mod = max(
                    (str(r.get("last_modified") or "") for r in resources if isinstance(r, dict)),
                    default="",
                )
                signals.append({
                    "source_id": src.get("id"),
                    "source_name": src.get("source_name"),
                    "products": src_products,
                    "ckan_url": url,
                    "reachable": True,
                    "ckan_success": bool(payload.get("success")) if isinstance(payload, dict) else False,
                    "dataset_title": (result or {}).get("title") or src.get("source_name"),
                    "resources_count": len(resources),
                    "latest_resource_modified": latest_mod or (result or {}).get("metadata_modified") or "",
                    "checked_at_utc": stamp,
                })
            except Exception as exc:
                signals.append({
                    "source_id": src.get("id"),
                    "source_name": src.get("source_name"),
                    "products": src_products,
                    "ckan_url": url,
                    "reachable": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "checked_at_utc": stamp,
                })
    return signals


def _merge_ckan_signals(opportunities: list, ckan_signals: list) -> None:
    if not ckan_signals:
        return
    for opp in opportunities:
        opp_prods = {str(p).strip().lower() for p in (opp.get("products") or [])}
        added = False
        for sig in ckan_signals:
            sig_prods = {str(p).strip().lower() for p in (sig.get("products") or [])}
            if not (opp_prods & sig_prods):
                continue
            existing_urls = {s.get("ckan_url") for s in opp.get("public_data_signals") or [] if isinstance(s, dict)}
            if sig.get("ckan_url") not in existing_urls:
                opp.setdefault("public_data_signals", []).append({
                    "source_id": sig.get("source_id"),
                    "source_name": sig.get("source_name"),
                    "ckan_url": sig.get("ckan_url"),
                    "reachable": bool(sig.get("reachable")),
                    "resources_count": sig.get("resources_count"),
                    "last_modified": sig.get("latest_resource_modified"),
                    "error": sig.get("error"),
                    "observed_via": "ckan_live_probe",
                    "checked_at_utc": sig.get("checked_at_utc"),
                })
                added = True
        if added:
            opp["score"] = score_opportunity(opp)


class OpportunityStore:
    """Atomic JSON persistence for JARVIS opportunity radar."""

    def __init__(self, state_file=DEFAULT_OPPORTUNITIES_FILE):
        self.state_file = Path(state_file)

    def load(self) -> dict:
        if not self.state_file.is_file():
            return {
                "schema_version": "jarvis-opportunities-v1",
                "updated_at_utc": None,
                "last_scan_summary": {},
                "opportunities": {},
            }
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("schema_version", "jarvis-opportunities-v1")
        data.setdefault("updated_at_utc", None)
        data.setdefault("last_scan_summary", {})
        if not isinstance(data.get("opportunities"), dict):
            data["opportunities"] = {}
        return data

    def save(self, data: dict) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_name(f"{self.state_file.name}.{secrets.token_hex(4)}.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self.state_file)

    def upsert_opportunities(self, items: list, *, scan_summary=None) -> dict:
        state = self.load()
        opp_map = state["opportunities"]
        stamp = utc_now()
        for raw in items:
            item = dict(raw)
            opp_id = str(item.get("opportunity_id") or "").strip()
            if not opp_id:
                continue
            prev = opp_map.get(opp_id)
            if isinstance(prev, dict):
                item["discovered_at_utc"] = prev.get("discovered_at_utc") or item.get("discovered_at_utc") or stamp
                if item.get("policy_ok", True) and prev.get("status") in PRESERVED_LIFECYCLE_STATES:
                    item["status"] = prev["status"]
                if prev.get("deliverable_path"):
                    item["deliverable_path"] = prev["deliverable_path"]
                if prev.get("deliverable_sha256"):
                    item["deliverable_sha256"] = prev["deliverable_sha256"]
            item["updated_at_utc"] = stamp
            opp_map[opp_id] = item
        state["updated_at_utc"] = stamp
        if isinstance(scan_summary, dict):
            state["last_scan_summary"] = scan_summary
        self.save(state)
        return state

    def get(self, opportunity_id: str):
        return self.load()["opportunities"].get(opportunity_id)

    def mark_status(self, opportunity_id: str, status: str, metadata=None) -> dict:
        if status not in LIFECYCLE_STATES:
            raise ValueError(f"unsupported_lifecycle_status: {status}")
        state = self.load()
        opp = state["opportunities"].get(opportunity_id)
        if not opp:
            raise KeyError(f"opportunity_not_found: {opportunity_id}")
        opp["status"] = status
        opp["updated_at_utc"] = utc_now()
        if isinstance(metadata, dict):
            for k, v in metadata.items():
                opp[k] = v
        state["updated_at_utc"] = opp["updated_at_utc"]
        self.save(state)
        return dict(opp)

    def list_opportunities(
        self,
        *,
        priority_tier=None,
        product=None,
        status=None,
        include_excluded=False,
    ) -> list:
        state = self.load()
        results = []
        p_filter = str(product or "").strip().lower()
        t_filter = str(priority_tier or "").strip().lower()
        s_filter = str(status or "").strip().lower()
        for opp in state["opportunities"].values():
            if not include_excluded and opp.get("status") == "excluded_by_policy":
                continue
            if t_filter and str(opp.get("priority_tier") or "").lower() != t_filter:
                continue
            if s_filter and str(opp.get("status") or "").lower() != s_filter:
                continue
            if p_filter and not any(str(p).lower() == p_filter for p in (opp.get("products") or [])):
                continue
            results.append(dict(opp))
        results.sort(
            key=lambda o: (
                -int((o.get("score") or {}).get("total") or 0),
                str(o.get("opportunity_id") or ""),
            )
        )
        return results


def register_external_signal(
    store: OpportunityStore,
    *,
    title: str,
    entity: str,
    products: list,
    source_url: str,
    evidence_level: str = "unapproved_hypothesis",
    priority_tier: str = "priority_2",
    summary: str = "",
    observed_at_utc: str = None,
) -> dict:
    """Register and policy-check a new external signal with full source traceability."""
    stamp = observed_at_utc or utc_now()
    clean_products = [str(p).strip() for p in (products or []) if str(p).strip()]
    opp_id = _canonical_id_for_portfolio(f"{entity}-{title}", clean_products)
    opp = {
        "opportunity_id": opp_id,
        "title": str(title or "").strip(),
        "entity": str(entity or "").strip(),
        "priority_tier": priority_tier,
        "products": clean_products,
        "summary": str(summary or "").strip(),
        "source_url": str(source_url or "").strip(),
        "evidence_level": evidence_level,
        "required_validations": [] if priority_tier == "priority_1" else [
            "fuente_oficial_con_fecha_y_url",
            "comprador_verificado",
            "mecanismo_contratacion",
        ],
        "public_data_signals": [
            {
                "source_id": opp_id,
                "source_name": str(title or "").strip(),
                "portal_url": str(source_url or "").strip(),
                "reachable": bool(str(source_url or "").startswith("http")),
                "observed_via": "external_signal",
                "last_modified": stamp,
            }
        ],
        "actionable_gap": str(summary or "").strip() or "Validar fuente oficial y encaje de producto.",
        "status": "qualified" if (priority_tier == "priority_1" and evidence_level == "verified_real") else "discovered",
        "discovered_at_utc": stamp,
        "updated_at_utc": stamp,
    }
    policy_ok, policy_reasons = validate_opportunity_policy(opp)
    opp["policy_ok"] = policy_ok
    opp["policy_reasons"] = policy_reasons
    if not policy_ok:
        opp["status"] = "excluded_by_policy"
    opp["score"] = score_opportunity(opp)
    store.upsert_opportunities([opp])
    return opp


def run_opportunity_scan(
    repo_root: Path = DEFAULT_REPO_ROOT,
    *,
    state_file=None,
    offline: bool = False,
    opener=None,
    timeout: float = 10.0,
) -> dict:
    """Run full opportunity discovery: portfolio + catalog + optional CKAN live probe."""
    root = Path(repo_root)
    store = OpportunityStore(state_file or DEFAULT_OPPORTUNITIES_FILE)
    portfolio_items = load_portfolio_opportunities(root)
    ckan_signals = []
    if not offline:
        ckan_signals = scan_ckan_public_datasets(
            root / "docs/data-library/catalog.json",
            opener=opener,
            timeout=timeout,
        )
        _merge_ckan_signals(portfolio_items, ckan_signals)

    summary = {
        "scanned_at_utc": utc_now(),
        "offline": bool(offline),
        "portfolio_candidates": len(portfolio_items),
        "ckan_endpoints_probed": len(ckan_signals),
        "ckan_endpoints_reachable": sum(1 for s in ckan_signals if s.get("reachable")),
        "excluded_count": sum(1 for o in portfolio_items if not o.get("policy_ok", True)),
        "measurement_source": "observed_real",
    }
    store.upsert_opportunities(portfolio_items, scan_summary=summary)
    ranked = store.list_opportunities(include_excluded=False)
    return {
        "ok": True,
        "summary": summary,
        "ckan_signals": ckan_signals,
        "opportunities_count": len(ranked),
        "top_opportunities": [
            {
                "opportunity_id": o["opportunity_id"],
                "title": o["title"],
                "entity": o["entity"],
                "priority_tier": o["priority_tier"],
                "status": o["status"],
                "evidence_level": o["evidence_level"],
                "products": o["products"],
                "score": (o.get("score") or {}).get("total", 0),
            }
            for o in ranked[:10]
        ],
    }
