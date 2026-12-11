"""Durable, fenced dispatch of fixed JARVIS mailbox operations."""

import hashlib
import json
import secrets
import time

LEASE_SECONDS = 900
MAX_ATTEMPTS = 3
MAX_RECORDS = 250


def request_key(number, body):
    return "request:" + body["request_id"] if "request_id" in body else f"issue:{number}"


def fingerprint(body):
    material = {key: body.get(key) for key in ("sender", "recipient", "operation", "task")}
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


class Worker:
    def __init__(self, store, mailbox, handlers, clock=time.time):
        self.store = store
        self.mailbox = mailbox
        self.handlers = handlers
        self.clock = clock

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
            active = state.get("mailbox_reservation")
            if active and active["until"] > now:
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
            if attempt > MAX_ATTEMPTS:
                records[key]["result"] = {"status": "blocked", "evidence": {"reason": "reservation_expired"}}
                state.pop("mailbox_reservation", None)
            else:
                state["mailbox_reservation"] = {"fence": fence, "until": now + LEASE_SECONDS}
            return True

        state, _ = self.store.mutate(reserve)
        return state.get("mailbox", {}).get(key)

    def _complete(self, key, fence, result):
        def finish(state):
            active = state.get("mailbox_reservation")
            if not active or active["fence"] != fence or active["until"] <= self.clock():
                return False
            state["mailbox"][key]["result"] = result
            del state["mailbox_reservation"]
            return True

        _, changed = self.store.mutate(finish)
        return changed

    def _deliver(self, number, record):
        result = record["result"]
        evidence = dict(result["evidence"])
        if number != record["issue_number"]:
            evidence["duplicate_of"] = record["issue_number"]
        self.mailbox.report_once(number, result["status"], evidence)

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

        accepted = {"issue_number": record["issue_number"]}
        self.mailbox.report_once(record["issue_number"], "accepted", accepted)
        operation = body.get("operation")
        handler = self.handlers.get(operation) if isinstance(operation, str) else None
        if handler is None:
            result = {"status": "blocked", "evidence": {"reason": "unsupported_operation"}}
        else:
            try:
                evidence = handler()
                result = {"status": "completed", "evidence": evidence}
            except (RuntimeError, OSError, ValueError):
                result = {"status": "blocked", "evidence": {"reason": "verification_failed"}}

        if self._complete(key, fence, result):
            self._deliver(record["issue_number"], {**record, "result": result})
            if record["issue_number"] != number:
                self._deliver(number, {**record, "result": result})
