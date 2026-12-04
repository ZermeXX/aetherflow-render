import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import hashlib, json, tempfile, uuid, multiprocessing as mp, sqlite3, os
from ci324_replay_ledger import ReplayLedger

def fixture():
    project=str(uuid.uuid4())
    raw=json.dumps(dict(version=1,workspace="histoviva",project=project,assets=[])).encode()
    req=dict(workspace="histoviva",project=project,folder="folder12345678901234567890",request_id=str(uuid.uuid4()),manifest_sha256=hashlib.sha256(raw).hexdigest(),renderer_sha="a"*40,expires=1100)
    return req,{req["request_id"]:dict(req,actor="123",operation="offline-validation")},"123","a"*40,raw

def denied(fn):
    try: fn()
    except ValueError: return
    raise AssertionError("Expected denial")

def worker(path,args,queue):
    try:
        ReplayLedger(path).claim(*args,now=1000)
        queue.put(True)
    except ValueError:
        queue.put(False)

def crash(path,args):
    ReplayLedger(path).claim(*args,now=1000)
    os._exit(17)

def main():
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"ledger.db"
        ledger=ReplayLedger.initialize(path)
        args=fixture()
        ledger.claim(*args,now=1000)
        denied(lambda: ReplayLedger(path).claim(*args,now=1000))
        print("CI324_LEDGER_RESTART_PASS")
        print("CI324_LEDGER_REPLAY_DENIED_PASS")
        ctx=mp.get_context("spawn")
        args=fixture()
        q=ctx.Queue()
        ps=[ctx.Process(target=worker,args=(path,args,q)) for _ in range(8)]
        for p in ps:p.start()
        results=[q.get(timeout=30) for p in ps]
        for p in ps:
            p.join(30)
            assert p.exitcode==0
        assert sum(results)==1
        print("CI324_LEDGER_CONCURRENT_CLAIM_PASS")
        args=fixture()
        req, trusted, actor, sha, raw=args
        denied(lambda:ledger.claim(dict(req,workspace="the_whisker_trio"),trusted,actor,sha,raw,now=1000))
        ledger.claim(*args,now=1000)
        print("CI324_LEDGER_SCOPE_BINDING_PASS")
        args=fixture()
        denied(lambda:ledger.claim(*args,now=1100))
        print("CI324_LEDGER_EXPIRY_PASS")
        args=fixture()
        p=ctx.Process(target=crash,args=(path,args))
        p.start();p.join(30)
        assert p.exitcode==17
        denied(lambda:ledger.claim(*args,now=1000))
        print("CI324_LEDGER_CRASH_RECOVERY_PASS")
        denied(lambda:ReplayLedger(Path(td)/"missing.db").claim(*fixture(),now=1000))
        assert not (Path(td)/"missing.db").exists()
        broken=Path(td)/"broken.db"
        broken.write_bytes(b"not sqlite")
        denied(lambda:ReplayLedger(broken).claim(*fixture(),now=1000))
        print("CI324_LEDGER_UNAVAILABLE_DENIED_PASS")
        denied(lambda:ledger.claim(*args,now=1000))
        ledger.claim(*fixture(),now=1000)
        print("CI324_LEDGER_RETRY_ISOLATION_PASS")

if __name__=="__main__":
    main()
