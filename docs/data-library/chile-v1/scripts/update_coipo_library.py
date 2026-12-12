#!/usr/bin/env python3
"""
COIPO Data Intelligence Library - Pipeline Reproducible de Actualización (v1.0)
Fuentes Oficiales Gratuitas de Chile:
1. Salud (HealthEye): DEIS MINSAL (REM A21, REM20, GRD) + Cuenta Pública Hospital El Carmen
2. Sanitarias (AquaEye): Superintendencia de Servicios Sanitarios (SISS - Informe de Gestión y Series)
3. Concesiones Viales: Dirección General de Concesiones MOP (Dípticos Estadísticos Mensuales SICE)
4. Postal/Logística (PostalEye): Correos Transparente (EEFF y Dotación) + Diario Oficial
"""

import os
import json
import hashlib
import urllib.request
from datetime import datetime, timezone

SOURCES = [
    {
        "id": "HEC_CUENTA_2026",
        "domain": "hospitales",
        "url": "https://www.hospitalelcarmen.cl/hec/wp-content/uploads/2026/07/CUENTA-FINAL-2026.pdf",
        "filename": "hec_cuenta_final_2026.pdf"
    },
    {
        "id": "SISS_INFORME_2025",
        "domain": "sanitarias",
        "url": "https://www.siss.gob.cl/589/articles-23735_recurso_1.pdf",
        "filename": "siss_informe_gestion_2025.pdf"
    },
    {
        "id": "MOP_SNS_2026_03",
        "domain": "concesiones",
        "url": "https://concesiones.mop.gob.cl/uploads/sites/4/2026/05/Diptico_SNS_2026_03.pdf",
        "filename": "mop_diptico_sns_2026_03.pdf"
    },
    {
        "id": "MOP_SATA_2026_01",
        "domain": "concesiones",
        "url": "https://concesiones.mop.gob.cl/uploads/sites/4/2026/03/Diptico_SATA_2026_01.pdf",
        "filename": "mop_diptico_sata_2026_01.pdf"
    }
]

def check_and_fetch(raw_dir="raw_sources"):
    os.makedirs(raw_dir, exist_ok=True)
    manifest = {"checked_at": datetime.now(timezone.utc).isoformat(), "sources": []}
    for src in SOURCES:
        out_path = os.path.join(raw_dir, src["filename"])
        status = "pending"
        sha256_hash = None
        size_bytes = 0
        try:
            req = urllib.request.Request(src["url"], headers={"User-Agent": "COIPO-DataLib/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                with open(out_path, "wb") as f:
                    f.write(data)
                sha256_hash = hashlib.sha256(data).hexdigest()
                size_bytes = len(data)
                status = "downloaded"
        except Exception as e:
            status = f"error: {str(e)}"
        manifest["sources"].append({
            "id": src["id"],
            "domain": src["domain"],
            "url": src["url"],
            "status": status,
            "size_bytes": size_bytes,
            "sha256": sha256_hash
        })
    with open(os.path.join(raw_dir, "manifest_ingesta.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest

if __name__ == "__main__":
    res = check_and_fetch()
    print(json.dumps(res, indent=2, ensure_ascii=False))
