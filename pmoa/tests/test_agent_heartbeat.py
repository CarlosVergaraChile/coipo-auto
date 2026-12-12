import threading
import unittest
from pmoa.agent_heartbeat import HeartbeatRegistry

class Clock:
    now=100.0
    def __call__(self): return self.now

class Store:
    def __init__(self):
        self.state = {}
        self.lock = threading.Lock()

    def mutate(self, fn):
        with self.lock:
            changed = bool(fn(self.state))
            return self.state, changed

class Board: pass

class HeartbeatTests(unittest.TestCase):
    def setUp(self): self.c=Clock(); self.r=HeartbeatRegistry(clock=self.c)
    def test_silence_and_ttl_are_unknown(self):
        self.assertEqual(self.r.effective_state('a'),'unknown')
        self.r.register_heartbeat('a',ttl_seconds=2); self.c.now=102
        self.assertEqual(self.r.effective_state('a'),'unknown')
    def test_competing_task_only_one_wins(self):
        r=HeartbeatRegistry(clock=self.c); barrier=threading.Barrier(2); out=[]
        def run(a):
            r.register_heartbeat(a); barrier.wait(); out.append(r.acquire_lease(a,'task'))
        ts=[threading.Thread(target=run,args=(x,)) for x in ('a','b')]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(x is not None for x in out),1)
    def test_invalid_fence_and_recovery(self):
        self.r.register_heartbeat('a'); lease=self.r.acquire_lease('a','t')
        self.assertFalse(self.r.renew_lease(lease['lease_id'],lease['fence']+1))
        self.c.now=160; self.assertEqual(self.r.recover_expired_leases(),1)
    def test_request_dedup(self):
        self.r.register_heartbeat('a'); one=self.r.acquire_lease('a','t',request_id='r')
        self.assertIsNone(self.r.acquire_lease('a','other',request_id='r'))
    def test_store_board_dispatcher_shape(self):
        r=HeartbeatRegistry(Store(),Board(),self.c); h=r.register_heartbeat('a')
        self.assertTrue({'agent_id','state','expires_at_ts','updated_at_ts','ttl_seconds','lease_id','fence'} <= h.keys())
        self.assertEqual(r.snapshot_agents()[0]['effective_state'],'available')

if __name__=='__main__': unittest.main()
