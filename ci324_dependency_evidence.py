"""Offline verification of a supplied signed Debian archive evidence chain."""
import hashlib
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

def verify_sha256(path, expected, size):
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or size < 0:
        raise ValueError("Invalid digest metadata")
    h = hashlib.sha256()
    count = 0
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            count += len(chunk)
            if count > size:
                raise ValueError("Size mismatch")
            h.update(chunk)
    if count != size or h.hexdigest() != expected:
        raise ValueError("Digest mismatch")

def verify_release(inrelease, keyring, fingerprint, *, policy='synthetic', release_sha256=None):
    if not re.fullmatch(r'[0-9A-F]{40}|[0-9A-F]{64}', fingerprint):
        raise ValueError('Invalid trusted fingerprint')
    result = subprocess.run(
        ["/usr/bin/gpgv", "--keyring", str(Path(keyring).resolve()),
         "--status-fd", "2", "--output", "-", str(Path(inrelease).resolve())],
        capture_output=True, timeout=30, check=False,
        env={"PATH": "/usr/bin:/bin", "LANG": "C"})
    if result.returncode or not result.stdout:
        raise ValueError("Release signature rejected")
    signatures = [line.split() for line in result.stderr.decode("ascii", errors="replace").splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    if len(signatures) != 1 or signatures[0][2] != fingerprint:
        raise ValueError("Signer fingerprint mismatch")
    release = result.stdout.decode("utf-8", errors="strict")
    dates = {}
    for line in release.splitlines():
        key, sep, value = line.partition(":")
        if key in ("Date", "Valid-Until"):
            if key in dates or not sep:
                raise ValueError("Ambiguous release date")
            dates[key] = parsedate_to_datetime(value.strip())
    validate_validity(release, dates, policy, release_sha256)

    return release

def validate_validity(release, dates, policy, release_sha256=None):
    if policy not in ("synthetic", "ubuntu-release", "ubuntu-updates", "ubuntu-snapshot"):
        raise ValueError("Unknown release policy")
    if "Date" not in dates or any(d is None or d.tzinfo is None for d in dates.values()):
        raise ValueError("Missing release date")
    now = datetime.now(timezone.utc)
    date = dates["Date"]
    expiry = dates.get("Valid-Until")
    if date > now or (expiry is not None and expiry <= date):
        raise ValueError("Invalid release dates")
    if policy == "synthetic":
        if expiry is None or now >= expiry or expiry-date > timedelta(days=30):
            raise ValueError("Release validity rejected")
    else:
        if not isinstance(release_sha256, str) or not re.fullmatch("[0-9a-f]{64}", release_sha256):
            raise ValueError("Trusted release digest required")
        if hashlib.sha256(release.encode("utf-8")).hexdigest() != release_sha256:
            raise ValueError("Release digest mismatch")
        if policy == "ubuntu-updates" and (now-date > timedelta(days=7) or (expiry is not None and now >= expiry)):
            raise ValueError("Updates metadata stale")
        if policy == "ubuntu-release" and expiry is not None and now >= expiry:
            raise ValueError("Release expired")
        # Historical snapshots are accepted only by an externally trusted exact digest.

def index_digest(release, name):
    matches = []
    active = False
    for line in release.splitlines():
        if not line.startswith((" ", "\t")):
            active = line == "SHA256:"
        elif active:
            fields = line.split()
            if len(fields) == 3 and fields[2] == name:
                matches.append((fields[0], int(fields[1])))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous index")
    return matches[0]

def package_digest(index, package, version, architecture):
    matches = []
    for paragraph in index.split("\n\n"):
        fields = {}
        for line in paragraph.splitlines():
            if line.startswith((" ", "\t")) or not line:
                continue
            key, sep, value = line.partition(":")
            if not sep or key in fields:
                raise ValueError("Invalid package index")
            fields[key] = value.strip()
        if (fields.get("Package"), fields.get("Version"), fields.get("Architecture")) == (package, version, architecture):
            matches.append((fields["SHA256"], int(fields["Size"])))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous package")
    return matches[0]

def verify_chain(inrelease, keyring, index, index_name, deb, package, version, architecture, fingerprint, *, policy='synthetic', release_sha256=None):
    release = verify_release(inrelease, keyring, fingerprint, policy=policy, release_sha256=release_sha256)
    verify_sha256(index, *index_digest(release, index_name))
    verify_sha256(deb, *package_digest(Path(index).read_text(encoding="utf-8"), package, version, architecture))
