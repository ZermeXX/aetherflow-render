import sys, json, hashlib, sqlite3, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ci324_authorization import authorize, validate_manifest, validate_request

class Security(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.p="12345678-1234-4234-8234-123456789abc"
        self.raw=json.dumps(dict(version=1,workspace="histoviva",project=self.p,assets=[])).encode()
        self.r=dict(workspace="histoviva",project=self.p,folder="folder123456",request_id="12345678-1234-4234-8234-123456789abd",manifest_sha256=self.digest(self.raw),renderer_sha="a"*40,expires=110)
        self.t={self.r["request_id"]:dict(self.r,actor="123",operation="offline-validation")}
    def tearDown(self): self.db.close()
    def digest(self,raw): return hashlib.sha256(raw).hexdigest()
    def auth(self,actor="123",**changes): return authorize(dict(self.r,**changes),self.t,actor,"a"*40,self.db,100)
    def denied(self,**changes):
        with self.assertRaises(ValueError): self.auth(**changes)
    def manifest(self,raw): return validate_manifest(raw,self.digest(raw))
    def test_actor(self): self.denied(actor="456"); print("CI323_SERVER_ACTOR_DENIED_PASS")
    def test_project(self): self.denied(project="12345678-1234-4234-8234-123456789abe"); print("CI323_SERVER_PROJECT_SCOPE_PASS")
    def test_workspace(self): self.denied(workspace="the_whisker_trio"); print("CI323_SERVER_WORKSPACE_SCOPE_PASS")
    def test_folder(self): self.denied(folder="otherfolder123"); print("CI323_SERVER_FOLDER_SCOPE_PASS")
    def test_replay(self): self.auth(); self.denied(); print("CI323_SERVER_REPLAY_DENIED_PASS")
    def test_closed(self):
        self.denied(expires=99); self.denied(renderer_sha="b"*40)
        self.t.clear(); self.denied()
        print("CI323_SERVER_FAIL_CLOSED_PASS")
    def test_digest(self):
        self.assertEqual(validate_request(self.r,self.t,"123","a"*40,self.db,self.raw,100)["project"],self.p)
        print("CI323_MANIFEST_DIGEST_PASS")
    def test_tamper(self):
        with self.assertRaises(ValueError): validate_manifest(self.raw+b" ",self.digest(self.raw))
        print("CI323_MANIFEST_TAMPER_DENIED_PASS")
    def test_version(self):
        with self.assertRaises(ValueError): self.manifest(self.raw.replace(b'"version": 1',b'"version": 2'))
        print("CI323_MANIFEST_VERSION_DENIED_PASS")
    def test_duplicate(self):
        with self.assertRaises(ValueError): self.manifest(self.raw.replace(b'"version": 1',b'"version": 1, "version": 1'))
        print("CI323_MANIFEST_DUPLICATE_KEYS_PASS")
    def test_size(self):
        with self.assertRaises(ValueError): validate_manifest(self.raw,self.digest(self.raw),max_bytes=1)
        print("CI323_MANIFEST_SIZE_LIMIT_PASS")
    def test_path(self):
        for p in ("../x","/x","a/../x","a\\x"):
            d=json.loads(self.raw); d["assets"]=[dict(path=p,sha256="a"*64)]
            with self.assertRaises(ValueError): self.manifest(json.dumps(d).encode())
        d=json.loads(self.raw); d["assets"]=[dict(path=p,sha256="a"*64) for p in ("a","a/b")]
        with self.assertRaises(ValueError): self.manifest(json.dumps(d).encode())
        with self.assertRaises(ValueError): self.manifest(b"["*2000+b"]"*2000)
        print("CI323_MANIFEST_PATH_ISOLATION_PASS")

if __name__=="__main__": unittest.main(verbosity=2)
