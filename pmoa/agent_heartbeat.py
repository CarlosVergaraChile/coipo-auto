"""Atomic agent heartbeat and fenced task leases."""
import argparse
import json
import secrets
import threading
import time

STATES = {"available", "busy", "blocked", "quota", "unknown"}


class HeartbeatRegistry:
    def __init__(self, store=None, board=None, clock=time.time):
        self.store, self.board, self.clock = store, board, clock
        self._lock = threading.RLock()
        self._state = {"heartbeats": {}, "leases": {}, "fences": {}}

    def _mutate(self, fn):
        if self.store:
            box = {"result": None}

            def op(state):
                state.setdefault("heartbeats", {})
                state.setdefault("leases", {})
                state.setdefault("fences", {})
                changed, result = fn(state)
                box["result"] = result
                return changed

            state, _ = self.store.mutate(op)
            self._state = state
            return box["result"]
        with self._lock:
            self._state.setdefault("heartbeats", {})
            self._state.setdefault("leases", {})
            self._state.setdefault("fences", {})
            _, result = fn(self._state)
            return result

    def _effective_state_in(self, state, agent_id):
        h = state.get("heartbeats", {}).get(agent_id)
        if not h or h["expires_at_ts"] <= self.clock():
            return "unknown"
        return h["state"]

    def register_heartbeat(self, agent_id, state="available", ttl_seconds=60, task_id=None, reason=None, request_id=None):
        if not isinstance(agent_id, str) or not agent_id or state not in STATES or state == "unknown":
            raise ValueError("invalid agent or heartbeat state")
        if not isinstance(ttl_seconds, (int, float)) or ttl_seconds <= 0:
            raise ValueError("invalid ttl")
        now = float(self.clock())
        entry = {
            "agent_id": agent_id,
            "state": state,
            "updated_at_ts": now,
            "expires_at_ts": now + ttl_seconds,
            "ttl_seconds": ttl_seconds,
            "lease_id": None,
            "fence": None,
        }
        for k, v in (("task_id", task_id), ("reason", reason), ("request_id", request_id)):
            if v is not None:
                entry[k] = v

        def put(s):
            s["heartbeats"][agent_id] = entry
            return True, dict(entry)

        return self._mutate(put)

    def effective_state(self, agent_id):
        return self._effective_state_in(self._state, agent_id)

    def acquire_lease(self, agent_id, task_id, ttl_seconds=60, request_id=None):
        if not agent_id or not task_id or ttl_seconds <= 0:
            raise ValueError("invalid lease")
        now = float(self.clock())
        lease_id = secrets.token_hex(16)

        def acquire(s):
            recovered = self._recover(s, now)
            for l in s["leases"].values():
                if request_id and l.get("request_id") == request_id:
                    return (recovered > 0), None
                if l["task_id"] == task_id:
                    return (recovered > 0), None
            if self._effective_state_in(s, agent_id) != "available":
                return (recovered > 0), None
            fence = s["fences"].get(agent_id, 0) + 1
            s["fences"][agent_id] = fence
            lease = {
                "agent_id": agent_id,
                "task_id": task_id,
                "lease_id": lease_id,
                "fence": fence,
                "updated_at_ts": now,
                "expires_at_ts": now + ttl_seconds,
                "ttl_seconds": ttl_seconds,
            }
            if request_id is not None:
                lease["request_id"] = request_id
            s["leases"][lease_id] = lease
            s["heartbeats"][agent_id] = {**lease, "state": "busy"}
            return True, dict(lease)

        return self._mutate(acquire)

    def renew_lease(self, lease_id, fence, ttl_seconds=60):
        if not isinstance(ttl_seconds, (int, float)) or ttl_seconds <= 0:
            raise ValueError("invalid ttl")
        now = float(self.clock())

        def renew(s):
            l = s["leases"].get(lease_id)
            if not l or type(fence) is not int or l["fence"] != fence or l["expires_at_ts"] <= now:
                return False, False
            l.update(updated_at_ts=now, expires_at_ts=now + ttl_seconds, ttl_seconds=ttl_seconds)
            s["heartbeats"][l["agent_id"]] = {**l, "state": "busy"}
            return True, True

        return self._mutate(renew)

    def release_lease(self, lease_id, fence):
        def release(s):
            l = s["leases"].get(lease_id)
            if not l or type(fence) is not int or l["fence"] != fence:
                return False, False
            del s["leases"][lease_id]
            h = s["heartbeats"].get(l["agent_id"])
            if h and h.get("lease_id") == lease_id:
                now = float(self.clock())
                h.update(
                    state="available",
                    lease_id=None,
                    fence=None,
                    task_id=None,
                    updated_at_ts=now,
                    expires_at_ts=now + h["ttl_seconds"],
                )
            return True, True

        return self._mutate(release)

    def _recover(self, s, now):
        expired = [k for k, v in s["leases"].items() if v["expires_at_ts"] <= now]
        for k in expired:
            l = s["leases"].pop(k)
            h = s["heartbeats"].get(l["agent_id"])
            if h and h.get("lease_id") == k:
                h.update(state="unknown", lease_id=None, task_id=None)
        return len(expired)

    def recover_expired_leases(self):
        return self._mutate(lambda s: ((n := self._recover(s, float(self.clock()))) > 0, n))
    def snapshot_agents(self):
        return [{**v,"effective_state": self.effective_state(k)} for k,v in self._state.get("heartbeats",{}).items()]


def main():
    p=argparse.ArgumentParser(); g=p.add_mutually_exclusive_group(required=True); g.add_argument("--self-test",action="store_true"); g.add_argument("--snapshot",action="store_true"); a=p.parse_args()
    r=HeartbeatRegistry()
    if a.self_test:
        r.register_heartbeat("self-test"); assert r.effective_state("self-test")=="available"; print("self-test: ok")
    else: print(json.dumps(r.snapshot_agents(),sort_keys=True))
if __name__=="__main__": main()
