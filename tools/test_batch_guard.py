import unittest
from datetime import datetime
from batch_guard import decision, ET, MIB

def run(id,num,created,branch="main"):
    return {"id":id,"run_number":num,"created_at":created,"head_branch":branch}

class GuardTests(unittest.TestCase):
    now=datetime(2026,12,5,3,37,tzinfo=ET)
    pilot=run(1,1,"2026-12-04T16:19:36Z")
    current=run(2,2,"2026-12-05T08:37:00Z")
    artifact={"expired":False,"size_in_bytes":191588621}
    def check(self,now=None,attempt=1,runs=None,artifacts=None,current=2,number=2):
        return decision(now or self.now,current,number,attempt,
            runs if runs is not None else [self.pilot,self.current],
            artifacts if artifacts is not None else [self.artifact])[0]
    def test_before_midnight(self):
        self.assertFalse(self.check(now=datetime(2026,12,4,23,59,tzinfo=ET)))
    def test_initial_attempt(self):
        self.assertTrue(self.check())
    def test_rerun(self):
        self.assertFalse(self.check(attempt=2))
    def test_previous_batch_attempt(self):
        self.assertFalse(self.check(runs=[self.pilot,self.current],current=3,number=3))
    def test_expired_artifact_ignored(self):
        self.assertTrue(self.check(artifacts=[self.artifact,{"expired":True,"size_in_bytes":999*MIB}]))
    def test_storage_ceiling(self):
        self.assertFalse(self.check(artifacts=[{"expired":False,"size_in_bytes":201*MIB}]))
    def test_future_queued_run_does_not_block_first(self):
        self.assertTrue(self.check(runs=[self.pilot,self.current,run(3,3,"2026-12-05T08:38:00Z")]))
    def test_other_branch_not_counted(self):
        self.assertTrue(self.check(runs=[self.pilot,run(1,1,"2026-12-05T08:35:00Z","experiment"),self.current]))

if __name__=="__main__":unittest.main()
