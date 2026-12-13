"""Durable, fenced dispatch of fixed JARVIS mailbox operations."""

import hashlib
import json
import secrets
import subprocess
import time

from pmoa.jarvis_agent_routes import select_route

LEASE_SECONDS = 900
MAX_ATTEMPTS = 3
MAX_RECORDS = 250


def request_key(number, body):
    return "request:" + body["request_id"] if "request_id" in body else f"issue:{number}"


def fingerprint(body):
    material = {key: body.get(key) for key in ("sender", "recipient", "operation", "task")}
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


class Worker:
    def __init__(self, store, mailbox, handlers, clock=time.time, routes=(), board=None):
        self.store = store
        self.mailbox = mailbox
        self.handlers = handlers
        self.clock = clock
        self.routes = routes
        self.board = board

    def _reserve(self, key, number, body, fence):
        digest = fingerprint(body)

        def reserve(state):
            now = int(self.clock())
            records = state.setdefault("mailbox", {})
            record = records.get(key, {})
            if record and (record["digest"] != digest or record.get("result") is not None):
                return False
            if state["modes"].get("jarvis") == "OFF":
                return False
            legacy = state.get("mailbox_reservation")
            if legacy and legacy["until"] > now:
                return False
            reservations = state.setdefault("mailbox_reservations", {})
            active = reservations.get(key)
            if active and active["until"] > now:
                return False
            if sum(v["until"] > now for v in reservations.values()) >= 4:
                return False
            if len(records) >= MAX_RECORDS and not record:
                return False

            attempt = record.get("attempt", 0) + 1
            records[key] = {
                "issue_number": record.get("issue_number", number),
                "digest": digest,
                "attempt": attempt,
                "fence": fence,
            }
            operation = body.get("operation")
            if isinstance(operation, str) and operation not in self.handlers:
                route = select_route(self.routes, operation, state["modes"])
                if route is not None:
                    records[key]["agent"] = route.agent
            if attempt > MAX_ATTEMPTS:
                records[key]["result"] = {"status": "blocked", "evidence": {"reason": "reservation_expired"}}
                reservations.pop(key, None)
            else:
                reservations[key] = {"fence": fence, "until": now + LEASE_SECONDS}
            return True

        state, _ = self.store.mutate(reserve)
        return state.get("mailbox", {}).get(key)

    def _complete(self, key, fence, result):
        def finish(state):
            reservations = state.setdefault("mailbox_reservations", {})
            active = reservations.get(key)
            if not active or active["fence"] != fence or active["until"] <= self.clock():
                return False
            state["mailbox"][key]["result"] = result
            del reservations[key]
            return True

        _, changed = self.store.mutate(finish)
        return changed

    def _deliver(self, number, record):
        result = record["result"]
        evidence = dict(result["evidence"])
        if number != record["issue_number"]:
            evidence["duplicate_of"] = record["issue_number"]
        self.mailbox.report_once(number, result["status"], evidence)
        if self.board and evidence.get("paperclip_id"):
            self.board.finish(evidence["paperclip_id"], result)

    def process(self, number, body):
        key = request_key(number, body)
        fence = secrets.token_hex(16)
        record = self._reserve(key, number, body, fence)
        if not record:
            return
        if record["digest"] != fingerprint(body):
            self.mailbox.report_once(number, "blocked", {"reason": "request_id_collision"})
            return
        if record.get("result") is not None:
            self._deliver(number, record)
            return
        if record["fence"] != fence:
            return

        ticket = self.board.claim(record, body) if self.board else None
        accepted = {"issue_number": record["issue_number"]}
        self.mailbox.report_once(record["issue_number"], "accepted", accepted)
        operation = body.get("operation")
        handler = self.handlers.get(operation) if isinstance(operation, str) else None
        if handler is None and record.get("agent"):
            handler = next(route.execute for route in self.routes
                           if route.agent == record["agent"] and route.operation == operation)
        if handler is None:
            matching = [route for route in self.routes if route.operation == operation]
            reason = "unsupported_operation"
            if matching:
                reason = ("agent_off_or_ineligible" if any(route.available for route in matching)
                          else "verified_free_tier_credential_missing")
            result = {"status": "blocked", "evidence": {"reason": reason}}
        else:
            try:
                evidence = handler()
                result = {"status": "completed", "evidence": evidence}
            except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                result = {"status": "blocked", "evidence": {"reason": "verification_failed"}}

        if ticket:
            result["evidence"]["paperclip_id"] = ticket["id"]
        if self._complete(key, fence, result):
            self._deliver(record["issue_number"], {**record, "result": result})
            if record["issue_number"] != number:
                self._deliver(number, {**record, "result": result})
        elif ticket and hasattr(self.board, "release"):
            try:
                self.board.release(ticket["id"])
            except Exception:
                pass
