"""Dedicated test-folder preflight. No production manifest or write-capable remote."""
import json, os, re, subprocess, tempfile
from pathlib import Path

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
ID = re.compile(r"[A-Za-z0-9_-]{10,200}")
ACTOR = re.compile(r"[1-9][0-9]*")
FIXTURE = "ci323-preflight-fixture.mp4"
MAX_BYTES = 8 * 1024 * 1024

def authorize(registry, workspace, project, folder, actor, triggering_actor, request_id, expected_sha, actual_sha):
    if not UUID.fullmatch(request_id) or not UUID.fullmatch(project):
        raise ValueError("Invalid request/project identity")
    if not re.fullmatch(r"[0-9a-f]{40}", expected_sha) or expected_sha != actual_sha:
        raise ValueError("Renderer SHA mismatch")
    if workspace not in ("histoviva", "the_whisker_trio") or not ID.fullmatch(folder):
        raise ValueError("Invalid scope")
    if not ACTOR.fullmatch(actor) or actor != triggering_actor:
        raise ValueError("Untrusted actor or rerun")
    if not isinstance(registry, dict) or set(registry) != {"version","entries"} or registry["version"] != 1 or not isinstance(registry["entries"], list):
        raise ValueError("Invalid trusted registry")
    seen_scopes, seen_folders, matches = set(), set(), []
    for e in registry["entries"]:
        if not isinstance(e,dict) or set(e)!={"workspace","project","folder","actor_ids","purpose"}:
            raise ValueError("Invalid registry entry")
        if e["workspace"] not in ("histoviva","the_whisker_trio") or not isinstance(e["project"],str) or not UUID.fullmatch(e["project"]) or not isinstance(e["folder"],str) or not ID.fullmatch(e["folder"]) or e["purpose"]!="synthetic-preflight":
            raise ValueError("Invalid registry scope")
        actors=e["actor_ids"]
        if not isinstance(actors,list) or not actors or any(not isinstance(a,str) or not ACTOR.fullmatch(a) for a in actors) or len(set(actors))!=len(actors):
            raise ValueError("Invalid actor allowlist")
        scope=(e["workspace"],e["project"])
        if scope in seen_scopes or e["folder"] in seen_folders:
            raise ValueError("Ambiguous registry")
        seen_scopes.add(scope);seen_folders.add(e["folder"])
        if scope==(workspace,project) and e["folder"]==folder and actor in actors:
            matches.append(e)
    if len(matches)!=1:
        raise ValueError("Scope not authorized")
    return folder

def run_preflight(registry, scope, service_account, run=subprocess.run):
    folder=authorize(registry, **scope)
    # Do not accept a generic rclone configuration or production credentials.
    if not isinstance(service_account,dict) or service_account.get("type")!="service_account" or not service_account.get("client_email") or not service_account.get("private_key"):
        raise ValueError("Dedicated read-only service account required")
    with tempfile.TemporaryDirectory(prefix="ci323-preflight-") as td:
        root=Path(td); key=root/"service.json"; cfg=root/"rclone.conf"
        key.write_text(json.dumps(service_account));key.chmod(0o600)
        cfg.write_text("[fixture]\ntype = drive\nscope = drive.readonly\nservice_account_file = "+str(key)+"\n");cfg.chmod(0o600)
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("RCLONE_","GOOGLE_","GDRIVE_"))}
        common=["--config",str(cfg),"--drive-root-folder-id",folder,"--drive-skip-shortcuts","--contimeout","15s","--timeout","30s","--retries","1","--low-level-retries","1"]
        def invoke(cmd):
            return run(cmd,check=True,capture_output=True,text=True,timeout=90,env=env,cwd=td)
        listing=json.loads(invoke(["rclone","lsjson","fixture:","--files-only","--max-depth","1"]+common).stdout)
        matches=[x for x in listing if x.get("Name")==FIXTURE and x.get("Path")==FIXTURE]
        if len(matches)!=1 or type(matches[0].get("Size")) is not int or not 0<matches[0]["Size"]<=MAX_BYTES:
            raise ValueError("Missing, ambiguous or oversized fixture")
        dest=root/FIXTURE
        invoke(["rclone","copyto","fixture:"+FIXTURE,str(dest),"--max-size","8M","--max-transfer","8M","--cutoff-mode","hard"]+common)
        if not dest.is_file() or dest.stat().st_size!=matches[0]["Size"]:
            raise ValueError("Fixture size mismatch")
        probe=json.loads(invoke(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(dest)]).stdout)
        if not any(s.get("codec_type")=="video" for s in probe.get("streams",[])) or not 0<float(probe["format"]["duration"])<=10:
            raise ValueError("Invalid fixture video")
        return {"status":"PASS","request_id":scope["request_id"],"renderer_sha":scope["actual_sha"],"read_only":True,"production_render":False}

def main():
    try:
        scope=dict(workspace=os.environ["PREFLIGHT_WORKSPACE"],project=os.environ["PREFLIGHT_PROJECT"],folder=os.environ["PREFLIGHT_FOLDER"],actor=os.environ["GITHUB_ACTOR_ID"],triggering_actor=os.environ["PREFLIGHT_TRIGGERING_ACTOR_ID"],request_id=os.environ["PREFLIGHT_REQUEST"],expected_sha=os.environ["PREFLIGHT_EXPECTED_SHA"],actual_sha=os.environ["GITHUB_SHA"])
        registry=json.loads(os.environ["NEXUS_PREFLIGHT_REGISTRY"])
        # Authorization precedes even parsing the credential.
        authorize(registry,**scope)
        result=run_preflight(registry,scope,json.loads(os.environ["NEXUS_PREFLIGHT_READONLY_SA"]))
        print(json.dumps(result))
        print("CI323_LIVE_READONLY_PREFLIGHT_PASS")
    except Exception:
        # Never print credentials, folder identifiers, rclone stderr or registry.
        raise SystemExit("Secure preflight denied or failed; no production render invoked") from None

if __name__=="__main__":
    main()
