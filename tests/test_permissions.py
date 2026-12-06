import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from permissions import Store

class PermissionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'db'; self.s=Store(self.path,1)
    def tearDown(self): self.s.close(); self.tmp.cleanup()
    def grant(self,uid=2,mode='permanent'):
        self.assertTrue(self.s.request(uid,'Guest','nonce')); self.assertTrue(self.s.decide(1,uid,'nonce',mode))
    def test_denied(self): self.assertEqual(self.s.reserve(2,7),'denied')
    def test_admin(self): self.assertEqual(self.s.user(1)['role'],'admin'); self.assertFalse(self.s.revoke(1,1))
    def test_nonadmin(self):
        self.s.request(2,'Guest','nonce'); self.assertFalse(self.s.decide(2,2,'nonce','permanent')); self.assertIsNone(self.s.user(2))
    def test_nonce(self):
        self.s.request(2,'Guest','nonce'); self.assertFalse(self.s.decide(1,2,'wrong','day')); self.assertTrue(self.s.decide(1,2,'nonce','day')); self.assertFalse(self.s.decide(1,2,'nonce','permanent'))
    def test_once(self):
        self.grant(mode='once'); self.assertEqual(self.s.reserve(2,7),'ok'); self.assertEqual(self.s.reserve(2,7,0,0),'denied')
    def test_expiry(self):
        self.grant(mode='day'); expiry=self.s.user(2)['expires'];
        with patch('permissions.time.time',return_value=expiry+1): self.assertIsNone(self.s.user(2)); self.assertEqual(self.s.reserve(2,7),'denied')
    def test_request_expiry(self):
        self.s.request(2,'Guest','nonce'); ts=self.s.pending()[0]['created']
        with patch('permissions.time.time',return_value=ts+86401): self.assertFalse(self.s.decide(1,2,'nonce','day')); self.assertTrue(self.s.request(2,'Guest','new'))
    def test_maintenance(self):
        self.grant(); self.s.set('maintenance',1); self.assertEqual(self.s.reserve(1,7),'maintenance'); self.assertEqual(self.s.reserve(2,7),'maintenance')
    def test_cooldown(self):
        self.grant(); self.assertEqual(self.s.reserve(1,7),'ok'); self.assertEqual(self.s.reserve(2,7),'cooldown')
    def test_revocation(self):
        self.grant(); self.assertFalse(self.s.revoke(2,2)); self.assertTrue(self.s.revoke(1,2)); self.assertIsNone(self.s.user(2))
    def test_notify(self):
        self.grant(); self.grant(3,'once'); self.assertEqual(self.s.recipients(),[1,2]); self.assertFalse(self.s.toggle_notify(2)); self.assertIsNone(self.s.toggle_notify(3)); self.assertEqual(self.s.recipients(),[1])
    def test_persistence(self):
        self.grant(); another=Store(self.path,1)
        try: self.assertEqual(another.user(2)['role'],'user')
        finally: another.close()
    def test_owner_bound(self):
        with self.assertRaises(ValueError): Store(self.path,999)
    def test_atomic_across_connections(self):
        self.grant(mode='once'); other=Store(self.path,1)
        try: self.assertEqual(self.s.reserve(2,7,0,0),'ok'); self.assertEqual(other.reserve(2,7,0,0),'denied')
        finally: other.close()

if __name__=='__main__': unittest.main()
