"""Production smoke check with the existing JARVIS access credential."""

import http.client
import json
import os
import sys
from urllib.parse import urlsplit

ORIGIN = "https://carlosvergaradelrio.online"


def verify(url, passcode):
    target = urlsplit(url)
    if (target.scheme != "https" or not target.netloc.endswith(".run.app")
            or target.netloc != target.hostname or target.path not in ("", "/")
            or target.query or target.fragment):
        raise RuntimeError("Expected a Cloud Run HTTPS service URL")

    conn = http.client.HTTPSConnection(target.hostname, timeout=20)

    def request(method, path, expected, body=None, token=None):
        headers = {"Origin": ORIGIN}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        raw = response.read()
        if response.status != expected:
            raise RuntimeError(f"{method} {path}: HTTP {response.status}, expected {expected}")
        if path != "/health" and response.getheader("Access-Control-Allow-Origin") != ORIGIN:
            raise RuntimeError(f"CORS missing for {path}")
        return json.loads(raw)

    try:
        health = request("GET", "/health", 200)
        if not health.get("ok") or not health.get("auth_configured"):
            raise RuntimeError("Backend authentication is not configured")
        request("GET", "/api/orchestra", 401)
        login = request("POST", "/api/login", 200, body=json.dumps({"passcode": passcode}))
        orchestra = request("GET", "/api/orchestra", 200, token=login["token"])["orchestra"]
        if orchestra["status"] != "available" or not orchestra["agents"] or not isinstance(orchestra["queue"], list):
            raise RuntimeError("Coordination response is unavailable or malformed")
        if health.get("pending_query") is not True:
            raise RuntimeError("Deterministic pending query unavailable")
        result = request("POST", "/api/ask", 200, token=login["token"],
                         body=json.dumps({"prompt": "¿Qué encargos tienes pendientes?"}))["result"]
        if result.get("github_live") is not True or not result.get("answer"):
            raise RuntimeError("Pending jobs query did not reach GitHub")
        print("Verified live GitHub pending jobs query")
        print("JARVIS verified: health, Hostinger CORS, private login and durable coordination read")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        verify(sys.argv[1], os.environ["ACCESS_TOKEN"])
    except (OSError, ValueError, KeyError, RuntimeError, http.client.HTTPException) as exc:
        sys.exit(str(exc))
