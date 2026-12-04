"""Download the archived REMASEP source snapshot with SHA-256 verification."""
import csv
import hashlib
import json
import re
import shutil
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
HOME = "https://deis.minsal.cl/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": HOME,
    "Accept": "application/json, text/javascript, */*; q=0.01",
}


def public_catalog_urls():
    with urlopen(Request(HOME, headers=HEADERS), timeout=30) as response:
        html = response.read().decode("utf-8")
    tables = re.findall(r"window\['ninja_table_instance_\d+'\] = (.+);", html)
    return {
        item["table_id"]: item["init_config"]["data_request_url"]
        for definition in tables if (item := json.loads(definition))
    }


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main():
    urls = None
    with (ROOT / "06_evidencias" / "fuentes_remasep.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            destination = ROOT / row["ruta"]
            if destination.exists() and sha256(destination) == row["sha256"]:
                continue
            url = row["url"]
            if destination.name.startswith("catalogo_deis_"):
                urls = urls or public_catalog_urls()
                url = urls[destination.stem.rsplit("_", 1)[1]]
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".part")
            with urlopen(Request(url, headers=HEADERS), timeout=120) as response, temporary.open("wb") as out:
                shutil.copyfileobj(response, out)
            if sha256(temporary) != row["sha256"]:
                raise ValueError(f"La publicación cambió. Revisar {temporary} y {url}")
            temporary.replace(destination)


if __name__ == "__main__":
    main()
