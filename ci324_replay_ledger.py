"""Local offline replay ledger. Not a distributed authorization service."""
import sqlite3
import time
from pathlib import Path
from ci324_authorization import authorize, validate_manifest

class ReplayLedger:
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_absolute():
            raise ValueError("Absolute ledger path required")

    @classmethod
    def initialize(cls, path):
        import os
        obj = cls(path)
        fd = os.open(obj.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        with sqlite3.connect(obj.path) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE consumed (id TEXT PRIMARY KEY)")
        return obj

    def claim(self, request, trusted, actor, actual_sha, raw, now=None):
        # Validate bytes before consuming the grant; authorize repeats scope checks.
        manifest = validate_manifest(raw, request["manifest_sha256"])
        if any(manifest[k] != request[k] for k in ("workspace", "project")):
            raise ValueError("Manifest scope mismatch")
        db = None
        try:
            db = sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True, timeout=5)
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            # Never recreate a missing table in an existing ledger.
            db.execute("SELECT id FROM consumed LIMIT 0")
            result = authorize(request, trusted, actor, actual_sha, db, now)
            return result
        except sqlite3.Error:
            raise ValueError("Ledger unavailable") from None
        finally:
            if db is not None:
                db.close()
