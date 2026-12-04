"""Collect real archive evidence from APT's authenticated local indexes.
Run after apt-get update, on Ubuntu only. No credentials or package installation.
"""
import hashlib
import json
import subprocess
import tempfile
import re
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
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
        if not re.fullmatch(r"_etc_apt_apt-mirrors\.txt_dists_resolute(?:-updates|-security)?_InRelease", path.name):
            continue
        p = subprocess.run(["gpgv", "--keyring", KEYRING, "--status-fd", "2", "--output", "-", str(path)], capture_output=True, timeout=30)
        if p.returncode:
            raise ValueError("Archive signature rejected")
        signers = [x.split()[2] for x in p.stderr.decode().splitlines() if x.startswith("[GNUPG:] VALIDSIG ")]
        if FINGERPRINT not in signers:
            raise ValueError("Archive signer not pinned")
        release = p.stdout.decode()
        fields = {}
        for line in release.splitlines():
            key, sep, value = line.partition(":")
            if key in ("Origin", "Suite", "Date", "Valid-Until"):
                if key in fields:
                    raise ValueError("Duplicate release field")
                fields[key] = value.strip()
        suite = path.name.split("_dists_")[1].removesuffix("_InRelease")
        if fields.get("Origin") != "Ubuntu" or fields.get("Suite") != suite:
            raise ValueError("Archive identity mismatch")
        now = datetime.now(timezone.utc)
        date = parsedate_to_datetime(fields["Date"])
        if date > now or (suite != "resolute" and now-date > timedelta(days=7)):
            raise ValueError("Archive date rejected")
        if "Valid-Until" in fields and now >= parsedate_to_datetime(fields["Valid-Until"]):
            raise ValueError("Archive expired")
        releases[path.name.removesuffix("_InRelease")] = release
        print(json.dumps({"release":path.name,"signers":signers,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}))
    if {p.split("_dists_")[1] for p in releases} != {"resolute", "resolute-updates", "resolute-security"}:
        raise ValueError("Incomplete Ubuntu archive evidence")
    staging_dir = Path("verified-debs")
    staging_dir.mkdir(mode=0o700, exist_ok=False)
    targets = run("apt-get", "indextargets", "--format", "$(FILENAME)|$(METAKEY)|$(RELEASE)|$(SITE)", text=True).splitlines()
    print(json.dumps({"apt_index_targets": targets}))
    for package, version in (("ffmpeg","7:8.0.1-3ubuntu2"), ("rclone","1.60.1+dfsg-4ubuntu3.2"), ("fonts-dejavu-core","2.37-8build1")):
        if version is None:
            version = run("apt-cache","policy",package,text=True).split("Candidate: ")[1].splitlines()[0]
        arch = "all" if package == "fonts-dejavu-core" else "amd64"
        with tempfile.TemporaryDirectory() as td:
            run("apt-get","download",package+"="+version,cwd=td)
            deb, = Path(td).glob("*.deb")
            arch = run("dpkg-deb", "-f", str(deb), "Architecture", text=True).strip()
            if arch not in ("amd64", "amd64v3", "all"):
                raise ValueError("Unexpected package architecture")
            found = False
            for prefix, release in releases.items():
                suite = prefix.split("_dists_")[1]
                for index_target in targets:
                    parts = index_target.split("|")
                    if len(parts) != 4:
                        continue
                    filename, name, target_suite, site = parts
                    if site != "mirror+file:/etc/apt/apt-mirrors.txt" or target_suite != suite or not re.fullmatch(r"(main|universe|restricted|multiverse)/binary-(amd64v3|amd64|all)/Packages", name):
                        continue
                    path = Path(filename)
                    if not path.is_file():
                        candidates = [Path(str(path)+suffix) for suffix in (".lz4", ".xz", ".gz", ".zst") if Path(str(path)+suffix).is_file()]
                        if len(candidates) != 1:
                            continue
                        path = candidates[0]
                    try:
                        expected, size = index_digest(release, name)
                    except ValueError:
                        continue
                    data = run("/usr/lib/apt/apt-helper","cat-file",str(path))
                    if len(data)!=size or hashlib.sha256(data).hexdigest()!=expected:
                        continue
                    try:
                        digest, size = package_digest(data.decode(),package,version,arch)
                    except ValueError as exc:
                        if str(exc)=="Missing or ambiguous package":
                            continue
                        raise
                    verify_sha256(deb,digest,size)
                    print(json.dumps({"package":package,"version":version,"architecture":arch,"sha256":digest,"size":size,"index":name,"release":prefix}))
                    staged = staging_dir / deb.name
                    with staged.open("xb") as out:
                        out.write(deb.read_bytes())
                    verify_sha256(staged, digest, size)
                    found=True
                    break
                if found:
                    break
            if not found:
                raise ValueError(f"Package not found in signed index: {package}={version} ({arch})")
    print("CI324_REAL_UBUNTU_ARCHIVE_EVIDENCE_PASS")

if __name__ == "__main__":
    main()
