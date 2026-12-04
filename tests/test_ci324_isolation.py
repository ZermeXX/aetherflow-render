import hashlib, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ci324_isolation import cache_read, cache_write, cache_namespace, credential_context

class Isolation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.a=dict(workspace="histoviva",project="12345678-1234-4234-8234-123456789abc")
        self.b=dict(self.a,workspace="the_whisker_trio")
        self.c=dict(self.a,project="12345678-1234-4234-8234-123456789abd")
        self.data=b"synthetic"; self.digest=hashlib.sha256(self.data).hexdigest(); self.key="a"*64
    def tearDown(self): self.tmp.cleanup()
    def write(self): cache_write(self.root,self.a,self.key,self.data,self.digest)
    def read(self,scope): return cache_read(self.root,scope,self.key,self.digest)
    def test_workspace(self):
        self.write(); self.assertIsNone(self.read(self.b))
        with self.assertRaises(ValueError): self.read(dict(self.a,workspace="../other"))
        print("CI323_CACHE_WORKSPACE_DENIED_PASS")
    def test_project(self):
        self.write(); self.assertIsNone(self.read(self.c))
        with self.assertRaises(ValueError): self.read(dict(self.a,project="../other"))
        print("CI323_CACHE_PROJECT_DENIED_PASS")
    def test_legacy(self):
        (self.root/(self.key+".mp4")).write_bytes(self.data)
        self.assertIsNone(self.read(self.a))
        print("CI323_CACHE_LEGACY_DENIED_PASS")
    def test_tamper(self):
        self.write(); (cache_namespace(self.root,self.a)/(self.key+".mp4")).write_bytes(b"tampered")
        with self.assertRaises(ValueError): self.read(self.a)
        print("CI323_CACHE_TAMPER_DENIED_PASS")
    def test_isolation(self):
        self.write(); other=b"other"; digest=hashlib.sha256(other).hexdigest()
        cache_write(self.root,self.b,self.key,other,digest)
        self.assertEqual(self.read(self.a),self.data)
        self.assertEqual(cache_read(self.root,self.b,self.key,digest),other)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: self.write(),range(32)))
        self.assertEqual(self.read(self.a),self.data)
        alias=self.root/"alias"; alias.symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(OSError): cache_read(alias,self.a,self.key,self.digest)
        print("CI323_CACHE_PROJECT_ISOLATION_PASS")
    def context(self): return credential_context({"synthetic_token":"fake-test-only"},"drive.readonly")
    def test_env(self):
        from unittest.mock import patch
        with patch.dict(os.environ,{"SECRET_TEST":"fake-test-only"}):
            with self.context() as (p,env):
                self.assertNotIn("SECRET_TEST",env); self.assertNotIn("fake-test-only",str(env))
        print("CI323_SECRET_ENV_DENIED_PASS")
    def test_redaction(self):
        with self.assertRaisesRegex(RuntimeError,"^Offline credential operation failed$") as caught:
            with self.context(): raise ValueError("fake-test-only")
        self.assertNotIn("fake-test-only",str(caught.exception))
        print("CI323_SECRET_LOG_REDACTION_PASS")
    def test_failure(self):
        with self.assertRaises(RuntimeError):
            with self.context() as (p,env): raise ValueError("failure")
        self.assertFalse(p.exists()); self.assertFalse(p.parent.exists())
        print("CI323_SECRET_FAILURE_CLEANUP_PASS")
    def test_scope(self):
        with self.assertRaises(ValueError):
            with credential_context({"synthetic_token":"fake"},"drive"): pass
        with self.assertRaises(ValueError):
            with credential_context({"private_key":"fake"},"drive.readonly"): pass
        print("CI323_SECRET_SCOPE_DENIED_PASS")
    def test_cleanup(self):
        with self.context() as (p,env):
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
        self.assertFalse(p.exists()); self.assertFalse(p.parent.exists())
        print("CI323_SECRET_CLEANUP_PASS")
if __name__=="__main__": unittest.main(verbosity=2)
