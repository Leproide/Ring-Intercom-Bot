import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from permissions import Store, italian_time

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'db'; self.s=Store(self.path,1)
    def tearDown(self): self.s.close(); self.tmp.cleanup()
    def grant(self,uid=2,mode='permanent'):
        self.s.request(uid,'Mario Rossi','nonce'); self.s.decide(1,uid,'nonce',mode)
    def test_timezone(self):
        for month, expected in [(1,'01/01/2026 13:00:00 CET'),(7,'01/07/2026 14:00:00 CEST')]:
            self.assertEqual(italian_time(datetime(2026,month,1,12,tzinfo=timezone.utc).timestamp()),expected)
    def test_snapshot_after_revocation(self):
        self.grant(); self.s.remember_name(2,'Mario Rossi (@mario)'); self.s.audit(2,'accepted',7); self.s.revoke(1,2)
        self.assertEqual(self.s.recent_openings()[0]['actor_name'],'Mario Rossi (@mario)'); self.assertIsNone(self.s.user(2))
    def test_duplicate_persistent(self):
        self.grant(); self.assertEqual(self.s.reserve(2,7,0,0,'q:1'),'ok'); self.s.close(); self.s=Store(self.path,1)
        self.assertEqual(self.s.reserve(2,7,0,0,'q:1'),'duplicate'); self.assertEqual(self.s.reserve(2,7,0,0,'q:2'),'ok')
    def test_audit_filters(self):
        self.s.audit(1,'accepted',7); self.s.audit(0,'ring_unlock_event',7); self.s.audit(1,'reserved',7); self.s.audit(1,'uncertain',7)
        self.assertEqual([x['action'] for x in self.s.recent_openings()],['uncertain','accepted'])
    def test_legacy_migration(self):
        self.s.close(); self.path.unlink(); db=sqlite3.connect(self.path)
        db.executescript("CREATE TABLE audit(id INTEGER PRIMARY KEY, ts REAL NOT NULL, actor INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL); INSERT INTO audit VALUES(1,0,2,'accepted','7');")
        db.close(); self.s=Store(self.path,1); self.assertIsNone(self.s.recent_openings()[0]['actor_name']); self.s.audit(1,'accepted',7); self.assertEqual(len(self.s.recent_openings()),2)
    def test_admin_name(self):
        self.s.remember_name(1,'Admin reale'); self.s.audit(1,'accepted',7); self.assertEqual(self.s.recent_openings()[0]['actor_name'],'Admin reale')

    def test_device_scope_bound(self):
        self.s.bind_devices([7,8]); self.s.bind_devices([8,7]); self.s.close(); self.s=Store(self.path,1)
        with self.assertRaises(ValueError): self.s.bind_devices([7,9])
    def test_denied_request_cooldown(self):
        self.s.request(2,'Mario','n'); self.s.decide(1,2,'n','deny'); self.assertFalse(self.s.request(2,'Mario','new'))
    def test_reapproval_preserves_quota_rules(self):
        self.grant(mode='once'); self.assertEqual(self.s.reserve(2,7,0,0),'ok'); self.assertEqual(self.s.reserve(2,7,0,0),'denied')
