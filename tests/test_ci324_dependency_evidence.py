"""Real GPG signatures with an ephemeral synthetic trust root; no cloud access."""
import hashlib
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ci324_dependency_evidence import verify_chain, validate_validity

class EvidenceTests(unittest.TestCase):
    def test_policies(self):
        now = datetime.now(timezone.utc)
        release = "synthetic release"
        digest = hashlib.sha256(release.encode()).hexdigest()
        recent = {"Date": now-timedelta(days=1)}
        old = {"Date": now-timedelta(days=10)}
        for policy in ("ubuntu-release", "ubuntu-updates", "ubuntu-snapshot"):
            validate_validity(release, recent, policy, digest)
            with self.assertRaises(ValueError):
                validate_validity(release, recent, policy, "0"*64)
            with self.assertRaises(ValueError):
                validate_validity(release, recent, policy)
        for policy in ("synthetic", "ubuntu-updates"):
            with self.assertRaises(ValueError):
                validate_validity(release, old, policy, digest)
        validate_validity(release, old, "ubuntu-snapshot", digest)
        with self.assertRaises(ValueError):
            validate_validity(release, {"Date": now+timedelta(days=1)}, "ubuntu-release", digest)

    def test_chain(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = root / "gnupg"
            home.mkdir(mode=0o700)
            def gpg(*args):
                return subprocess.check_output(["gpg", "--homedir", str(home), "--batch", "--yes", *args], timeout=60)
            gpg("--passphrase", "", "--quick-generate-key", "CI324 Synthetic <ci324@example.invalid>", "ed25519", "sign", "1d")
            fingerprint = next(line.split(":")[9] for line in gpg("--with-colons", "--list-keys").decode().splitlines() if line.startswith("fpr:"))
            key = root / "trusted.gpg"
            key.write_bytes(gpg("--export"))
            deb = root / "fixture.deb"
            deb.write_bytes(b"synthetic package")
            digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
            index = root / "Packages"
            index.write_text(f"Package: fixture\nVersion: 1\nArchitecture: amd64\nSHA256: {digest(deb)}\nSize: {deb.stat().st_size}\n")
            release = root / "Release"
            now = datetime.now(timezone.utc)
            release.write_text(f"Date: {format_datetime(now-timedelta(minutes=1))}\nValid-Until: {format_datetime(now+timedelta(days=1))}\nSHA256:\n {digest(index)} {index.stat().st_size} main/binary-amd64/Packages\n")
            signed = root / "InRelease"
            gpg("--output", str(signed), "--clearsign", str(release))
            def verify():
                verify_chain(signed, key, index, "main/binary-amd64/Packages", deb, "fixture", "1", "amd64", fingerprint)
            verify()
            for path in (signed, index, deb, key):
                original = path.read_bytes()
                path.write_bytes(b"tampered")
                with self.assertRaises(ValueError):
                    verify()
                path.write_bytes(original)
            verify()
            with self.assertRaises(ValueError):
                verify_chain(signed, key, index, "main/binary-amd64/Packages", deb, "fixture", "1", "amd64", "0"*40)
            release.write_text(release.read_text().replace(format_datetime(now+timedelta(days=1)), format_datetime(now-timedelta(seconds=1))))
            gpg("--output", str(signed), "--clearsign", str(release))
            with self.assertRaises(ValueError):
                verify()
        print("CI324_DEPENDENCY_EVIDENCE_SYNTHETIC_PASS")

if __name__ == "__main__":
    unittest.main()
