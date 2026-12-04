"""Exact candidate workflow policy regression; no credentials."""
from pathlib import Path
import re
import subprocess
import importlib.metadata

def main():
    source=(Path(__file__).resolve().parents[1]/".github/workflows/renderer-regression.yml").read_text()
    actions=re.findall(r"^\s*- uses: (\S+)$",source,re.M)
    assert actions==["actions/checkout@11d5960a326750d5838078e36cf38b85af677262"]
    assert "persist-credentials: false" in source
    print("CI323_CI_ACTION_PINNING_PASS")
    for package,version in [("ffmpeg","7:8.0.1-3ubuntu2"),("rclone","1.60.1+dfsg-4ubuntu3.2"),("fonts-dejavu-core","2.37-8build1")]:
        assert subprocess.check_output(["dpkg-query","-W","-f=${Version}",package],text=True)==version
    assert importlib.metadata.version("pillow")=="13.0.0"
    lock=(Path(__file__).resolve().parents[1]/"requirements.lock").read_text()
    assert "Pillow==13.0.0 --hash=sha256:e91c2b1cbeae768c98752e67e717e283d68dae45717b41f2d91eaee648e37b7d" in lock.splitlines()
    for flag in ("--require-hashes","--force-reinstall","--no-cache-dir","--only-binary=:all:","-r requirements.lock","Acquire::AllowInsecureRepositories=false","Acquire::AllowDowngradeToInsecureRepositories=false","APT::Update::Error-Mode=any"):
        assert flag in source
    print("CI323_CI_DEPENDENCY_INTEGRITY_PASS")
    assert re.findall(r"^permissions:\n((?:  [^\n]+\n)+)",source,re.M)==["  contents: read\n"]
    assert "secrets." not in source and not re.search(r"^\s*environment\s*:", source, re.M)
    assert not re.search(r"^\s*[\w-]+\s*:\s*write\s*(?:#.*)?$", source, re.M)
    assert len(re.findall(r"^\s*permissions\s*:", source, re.M)) == 1
    print("CI323_CI_MIN_PERMISSIONS_PASS")
    assert "branches: [feature/ci324-persistent-replay-ledger]" in source
    assert "if: github.event_name == 'push' && github.ref == 'refs/heads/feature/ci324-persistent-replay-ledger'" in source
    assert "pull_request" not in source and "workflow_dispatch" not in source
    print("CI323_CI_UNTRUSTED_CONTEXT_DENIED_PASS")
if __name__=="__main__": main()
