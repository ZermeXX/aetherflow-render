"""Collect real archive evidence from APT's authenticated local indexes.
Run after apt-get update, on Ubuntu only. No credentials or package installation.
"""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from ci324_dependency_evidence import index_digest, package_digest, verify_sha256

KEYRING = "/usr/share/keyrings/ubuntu-archive-keyring.gpg"
FINGERPRINT = "F6ECB3762474EDA9D21B7022871920D1991BC93C"

def run(*args, **kwargs):
    return subprocess.check_output(args, timeout=180, **kwargs)

def main():
    root = Path("/var/lib/apt/lists")
    releases = {}
    for path in sorted(root.glob("*_InRelease")):
        if not any(x in path.name for x in ("_dists_resolute_", "_dists_resolute-updates_", "_dists_resolute-security_")):
            continue
        p = subprocess.run(["gpgv", "--keyring", KEYRING, "--status-fd", "2", "--output", "-", str(path)], capture_output=True, timeout=30)
        if p.returncode:
            raise ValueError("Archive signature rejected")
        signers = [x.split()[2] for x in p.stderr.decode().splitlines() if x.startswith("[GNUPG:] VALIDSIG ")]
        if FINGERPRINT not in signers:
            raise ValueError("Archive signer not pinned")
        releases[path.name.removesuffix("_InRelease")] = p.stdout.decode()
        print(json.dumps({"release":path.name,"signers":signers,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}))
    if not releases:
        raise ValueError("No Ubuntu archive evidence")
    for package in ("ffmpeg", "rclone", "fonts-dejavu-core"):
        version = run("dpkg-query","-W","-f=${Version}",package,text=True)
        arch = run("dpkg-query","-W","-f=${Architecture}",package,text=True)
        with tempfile.TemporaryDirectory() as td:
            run("apt-get","download",package+"="+version,cwd=td)
            deb, = Path(td).glob("*.deb")
            found = False
            for prefix, release in releases.items():
                for path in root.glob(prefix+"_*_binary-amd64_Packages*"):
                    name = path.name[len(prefix)+1:].split("_Packages")[0].replace("_","/")+"/Packages"
                    data = run("/usr/lib/apt/apt-helper","cat-file",str(path))
                    expected,size = index_digest(release,name)
                    if len(data)!=size or hashlib.sha256(data).hexdigest()!=expected:
                        raise ValueError("Index digest mismatch")
                    try:
                        digest, size = package_digest(data.decode(),package,version,arch)
                    except ValueError as exc:
                        if str(exc)=="Missing or ambiguous package":
                            continue
                        raise
                    verify_sha256(deb,digest,size)
                    print(json.dumps({"package":package,"version":version,"architecture":arch,"sha256":digest,"size":size,"index":name,"release":prefix}))
                    found=True
                    break
                if found:
                    break
            if not found:
                raise ValueError("Package not found in signed index")
    print("CI324_REAL_UBUNTU_ARCHIVE_EVIDENCE_PASS")

if __name__ == "__main__":
    main()
