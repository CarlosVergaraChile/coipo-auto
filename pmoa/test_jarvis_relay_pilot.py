import unittest
from pmoa.jarvis_relay_pilot import enqueue_successor, valid_parent_lease
class TestRelay(unittest.TestCase):
    def setUp(self):
        self.p=dict(task_id="p",status="completed",exit_code=0,output="COIPO_RELAY_OK",relay_plan=dict(remaining=1,budget_verified=True,enabled=True))
        self.s={"tasks":{"p":self.p}}
    def test_chain(self):
        k=enqueue_successor(self.s,self.p,1)
        self.assertEqual(self.s["tasks"][k]["status"],"queued")
        self.assertEqual(enqueue_successor(self.s,self.p,2),k)
        self.assertEqual(len(self.s["tasks"]),2)
        self.assertIsNone(enqueue_successor(self.s,self.s["tasks"][k],3))
    def test_fail_closed(self):
        for patch in (dict(status="failed"),dict(exit_code=1),dict(output="bad"),dict(relay_plan=dict(remaining=1,enabled=True)),dict(relay_plan=dict(remaining=0,enabled=True,budget_verified=True))):
            self.assertIsNone(enqueue_successor(self.s,self.p|patch,1))
    def test_lease(self):
        t=dict(status="running",lease_id="l",worker_id="w",leased_until_ts=10)
        self.assertTrue(valid_parent_lease(t,"w","l",9))
        self.assertFalse(valid_parent_lease(t,"w","",9))
        self.assertFalse(valid_parent_lease(t,"w","l",10))
        self.assertFalse(valid_parent_lease(t,"x","l",9))
        self.assertFalse(valid_parent_lease(t|dict(status="queued"),"w","l",9))

    def test_seed_to_finish(self):
        from pmoa.jarvis_relay_pilot import seed_pilot
        s={}
        with self.assertRaises(ValueError): seed_pilot(s,0)
        k=seed_pilot(s,0,authorized=True,local_executor_verified=True)
        self.assertEqual(seed_pilot(s,1,authorized=True,local_executor_verified=True),k)
        p=s["tasks"][k]
        p.update(status="running",worker_id="w",lease_id="l",leased_until_ts=10)
        self.assertTrue(valid_parent_lease(p,"w","l",2))
        p.update(status="completed",exit_code=0,output="COIPO_RELAY_OK")
        child=enqueue_successor(s,p,2)
        c=s["tasks"][child]
        c.update(status="running",worker_id="w2",lease_id="l2",leased_until_ts=20)
        self.assertTrue(valid_parent_lease(c,"w2","l2",3))
        c.update(status="completed",exit_code=0,output="COIPO_RELAY_DONE")
        self.assertIsNone(enqueue_successor(s,c,3))
        self.assertEqual(len(s["tasks"]),2)
        self.assertTrue(all(t["status"]=="completed" for t in s["tasks"].values()))
