import hashlib, json, os, subprocess, sys, unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from secure_preflight import authorize, run_preflight, FIXTURE, verify_context, check_rclone_version
P="11111111-1111-4111-8111-111111111111"
Q="22222222-2222-4222-8222-222222222222"
F="fixture_folder_12345"
S="a"*40
BASE=dict(workspace="histoviva",project=P,folder=F,actor="123",triggering_actor="123",request_id=Q,expected_sha=S,actual_sha=S)
ENTRY=dict(workspace="histoviva",project=P,folder=F,actor_ids=["123"],purpose="synthetic-preflight",fixture_sha256=hashlib.sha256(b"test").hexdigest())
REG=dict(version=2,entries=[ENTRY])
SA=dict(type="service_account",client_email="fixture@example.invalid",private_key="fake")
class Security(unittest.TestCase):
    def test_denials_before_network(self):
        for change in (dict(project=Q),dict(folder="another_folder_12345"),dict(workspace="the_whisker_trio"),dict(actor="999"),dict(triggering_actor="999"),dict(expected_sha="b"*40),dict(request_id="bad"),dict(folder="--unsafe")):
            with self.subTest(change=change):
                transport=Mock()
                with self.assertRaises(ValueError):run_preflight(REG,{**BASE,**change},SA,transport)
                transport.assert_not_called()
        for registry in ({},dict(version=2,entries=[]),dict(version=2,entries=[ENTRY,ENTRY]),dict(version=2,entries=[ENTRY,{**ENTRY,"project":Q}])):
            transport=Mock()
            with self.assertRaises(ValueError):run_preflight(registry,BASE,SA,transport)
            transport.assert_not_called()
        transport=Mock()
        with self.assertRaises(ValueError):run_preflight(REG,BASE,{},transport)
        transport.assert_not_called()
        print("CI323_RENDERER_SERVER_AUTH_NEGATIVE_PASS")
    def test_readonly_commands(self):
        calls=[]
        def run(cmd,**kwargs):
            calls.append(cmd)
            self.assertEqual(set(kwargs["env"]),{"PATH","HOME","TMPDIR","LANG","LC_ALL"})
            if cmd==["rclone","version"]:return subprocess.CompletedProcess(cmd,0,"rclone v1.60.1\n","")
            if cmd[0]=="rclone":
                cfg=Path(cmd[cmd.index("--config")+1])
                self.assertIn("scope = drive.readonly",cfg.read_text())
                self.assertEqual(cfg.stat().st_mode&0o777,0o600)
                self.assertEqual(cmd[cmd.index("--drive-root-folder-id")+1],F)
                if cmd[1]=="lsjson":return subprocess.CompletedProcess(cmd,0,json.dumps([{"Name":FIXTURE,"Path":FIXTURE,"Size":4}]),"")
                self.assertEqual(cmd[1:3],["copyto","fixture:"+FIXTURE])
                Path(cmd[3]).write_bytes(b"test")
                return subprocess.CompletedProcess(cmd,0,"","")
            self.assertEqual(cmd[0],"ffprobe")
            self.assertFalse((Path(kwargs["cwd"])/"service.json").exists())
            self.assertFalse((Path(kwargs["cwd"])/"rclone.conf").exists())
            return subprocess.CompletedProcess(cmd,0,json.dumps({"streams":[{"codec_type":"video"}],"format":{"duration":"2"}}),"")
        with patch.dict(os.environ,{"NEXUS_PREFLIGHT_REGISTRY":"sensitive","NEXUS_PREFLIGHT_READONLY_SA":"sensitive","AWS_SECRET_ACCESS_KEY":"sensitive","LD_PRELOAD":"sensitive"}):
            self.assertEqual(run_preflight(REG,BASE,SA,run)["status"],"PASS")
        self.assertEqual(len(calls),4)
        print("CI323_RENDERER_CHILD_ENV_ISOLATION_PASS")
        print("CI323_RENDERER_READONLY_PREFLIGHT_CONTRACT_PASS")
    def test_bad_fixture(self):
        for listing in ([],[{"Name":FIXTURE,"Path":FIXTURE,"Size":999999999}],[{"Name":FIXTURE,"Path":FIXTURE,"Size":4}]*2):
            transport=Mock(side_effect=[subprocess.CompletedProcess([],0,"rclone v1.60.1\n",""),subprocess.CompletedProcess([],0,json.dumps(listing),"")])
            with self.assertRaises(ValueError):run_preflight(REG,BASE,SA,transport)
            self.assertEqual(transport.call_count,2)
        print("CI323_RENDERER_FIXTURE_NEGATIVE_PASS")
    def test_digest_negative(self):
        for digest in ("bad","0"*64):
            calls=[]
            def run(cmd,**kwargs):
                calls.append(cmd)
                if cmd==["rclone","version"]:return subprocess.CompletedProcess(cmd,0,"rclone v1.60.1\n","")
                if cmd[1]=="lsjson":return subprocess.CompletedProcess(cmd,0,json.dumps([{"Name":FIXTURE,"Path":FIXTURE,"Size":4}]),"")
                if cmd[1]=="copyto":
                    Path(cmd[3]).write_bytes(b"evil")
                    return subprocess.CompletedProcess(cmd,0,"","")
                self.fail("Unverified bytes reached ffprobe")
            with self.assertRaises(ValueError):run_preflight(dict(version=2,entries=[{**ENTRY,"fixture_sha256":digest}]),BASE,SA,run)
            self.assertEqual(len(calls),0 if digest=="bad" else 3)
        print("CI323_RENDERER_FIXTURE_SHA256_PASS")
    def test_context_and_version(self):
        env=dict(GITHUB_ACTIONS="true",GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_REPOSITORY="ZermeXX/story-nexus-render",GITHUB_REF="refs/heads/feature/ci323-renderer-security",GITHUB_RUN_ATTEMPT="1",PREFLIGHT_ENVIRONMENT="ci323-readonly-preflight",NEXUS_PREFLIGHT_ENABLE="approved-v2")
        verify_context(env)
        for k in env:
            with self.assertRaises(ValueError):verify_context({**env,k:"wrong"})
        for v in ("","rclone v1.59.9","unknown"):
            with self.assertRaises(ValueError):check_rclone_version(v)
        self.assertEqual(check_rclone_version("rclone v1.60.1\n"),"rclone v1.60.1")
        transport=Mock(return_value=subprocess.CompletedProcess([],0,"rclone v1.59.9",""))
        with self.assertRaises(ValueError):run_preflight(REG,BASE,SA,transport)
        self.assertEqual(transport.call_count,1)
        print("CI323_RENDERER_ENV_CONTEXT_NEGATIVE_PASS")
        print("CI323_RENDERER_RCLONE_VERSION_NEGATIVE_PASS")
if __name__=="__main__":unittest.main()
