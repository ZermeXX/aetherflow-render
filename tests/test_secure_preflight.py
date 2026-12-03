import json, subprocess, sys, unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from secure_preflight import authorize, run_preflight, FIXTURE
P="11111111-1111-4111-8111-111111111111"
Q="22222222-2222-4222-8222-222222222222"
F="fixture_folder_12345"
S="a"*40
BASE=dict(workspace="histoviva",project=P,folder=F,actor="123",triggering_actor="123",request_id=Q,expected_sha=S,actual_sha=S)
ENTRY=dict(workspace="histoviva",project=P,folder=F,actor_ids=["123"],purpose="synthetic-preflight")
REG=dict(version=1,entries=[ENTRY])
SA=dict(type="service_account",client_email="fixture@example.invalid",private_key="fake")
class Security(unittest.TestCase):
    def test_denials_before_network(self):
        for change in (dict(project=Q),dict(folder="another_folder_12345"),dict(workspace="the_whisker_trio"),dict(actor="999"),dict(triggering_actor="999"),dict(expected_sha="b"*40),dict(request_id="bad"),dict(folder="--unsafe")):
            with self.subTest(change=change):
                transport=Mock()
                with self.assertRaises(ValueError):run_preflight(REG,{**BASE,**change},SA,transport)
                transport.assert_not_called()
        for registry in ({},dict(version=1,entries=[]),dict(version=1,entries=[ENTRY,ENTRY]),dict(version=1,entries=[ENTRY,{**ENTRY,"project":Q}])):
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
            return subprocess.CompletedProcess(cmd,0,json.dumps({"streams":[{"codec_type":"video"}],"format":{"duration":"2"}}),"")
        self.assertEqual(run_preflight(REG,BASE,SA,run)["status"],"PASS")
        self.assertEqual(len(calls),3)
        print("CI323_RENDERER_READONLY_PREFLIGHT_CONTRACT_PASS")
    def test_bad_fixture(self):
        for listing in ([],[{"Name":FIXTURE,"Path":FIXTURE,"Size":999999999}],[{"Name":FIXTURE,"Path":FIXTURE,"Size":4}]*2):
            transport=Mock(return_value=subprocess.CompletedProcess([],0,json.dumps(listing),""))
            with self.assertRaises(ValueError):run_preflight(REG,BASE,SA,transport)
            self.assertEqual(transport.call_count,1)
        print("CI323_RENDERER_FIXTURE_NEGATIVE_PASS")
if __name__=="__main__":unittest.main()
