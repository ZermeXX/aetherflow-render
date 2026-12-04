"""Offline candidate authorization and integrity primitives. No cloud access."""
import hashlib
import hmac
import json
import re
import sqlite3
import time
from secure_preflight import UUID, ID, ACTOR

def authorize(request, trusted, actor, actual_sha, ledger, now=None):
    fields = {"workspace", "project", "folder", "request_id", "manifest_sha256", "renderer_sha", "expires"}
    if not isinstance(request, dict) or set(request) != fields or not isinstance(trusted, dict):
        raise ValueError("Invalid authorization")
    if any(type(request[k]) is not str for k in fields - {"expires"}):
        raise ValueError("Invalid identity")
    if not UUID.fullmatch(request["request_id"]) or not UUID.fullmatch(request["project"]) or not ID.fullmatch(request["folder"]):
        raise ValueError("Invalid scope")
    if request["workspace"] not in ("histoviva", "the_whisker_trio") or not isinstance(actor, str) or not ACTOR.fullmatch(actor):
        raise ValueError("Invalid actor")
    if not re.fullmatch("[0-9a-f]{40}", actual_sha) or request["renderer_sha"] != actual_sha:
        raise ValueError("Invalid SHA")
    if not re.fullmatch("[0-9a-f]{64}", request["manifest_sha256"]):
        raise ValueError("Invalid digest")
    now = time.time() if now is None else now
    if type(request["expires"]) is not int or not now < request["expires"] <= now + 600:
        raise ValueError("Expired or invalid grant")
    grant = trusted.get(request["request_id"])
    if not isinstance(grant, dict) or grant != dict(request, actor=actor, operation="offline-validation"):
        raise ValueError("Unauthorized grant")
    with ledger:
        ledger.execute("CREATE TABLE IF NOT EXISTS consumed (id TEXT PRIMARY KEY)")
        try:
            ledger.execute("INSERT INTO consumed VALUES (?)", (request["request_id"],))
        except sqlite3.IntegrityError:
            raise ValueError("Replay denied") from None
    return dict(request)

def validate_manifest(raw, digest, max_bytes=1024*1024):
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        raise ValueError("Invalid size")
    if not isinstance(digest, str) or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), digest):
        raise ValueError("Digest mismatch")
    def pairs(items):
        result = {}
        for k,v in items:
            if k in result:
                raise ValueError("Duplicate key")
            result[k] = v
        return result
    def reject(value):
        raise ValueError("Nonfinite number")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid JSON encoding or depth") from exc
    if not isinstance(data, dict) or set(data) != {"version","workspace","project","assets"} or type(data["version"]) is not int or data["version"] != 1:
        raise ValueError("Invalid offline manifest schema")
    if data["workspace"] not in ("histoviva","the_whisker_trio") or not isinstance(data["project"],str) or not UUID.fullmatch(data["project"]):
        raise ValueError("Invalid scope")
    if not isinstance(data["assets"],list) or len(data["assets"]) > 1000:
        raise ValueError("Invalid assets")
    seen = set()
    for asset in data["assets"]:
        if not isinstance(asset,dict) or set(asset)!={"path","sha256"}:
            raise ValueError("Invalid asset")
        p = asset["path"]
        if not isinstance(p,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",p) or any(x in (".","..") for x in p.split("/")) or len(p) > 1024 or any(len(x) > 255 for x in p.split("/")) or p in seen:
            raise ValueError("Invalid path")
        if not isinstance(asset["sha256"],str) or not re.fullmatch("[0-9a-f]{64}",asset["sha256"]):
            raise ValueError("Invalid asset digest")
        seen.add(p)
    if any("/".join(p.split("/")[:i]) in seen for p in seen for i in range(1, len(p.split("/")))):
        raise ValueError("Conflicting asset paths")
    return data

def validate_request(request, trusted, actor, actual_sha, ledger, raw, now=None):
    scope = authorize(request, trusted, actor, actual_sha, ledger, now)
    manifest = validate_manifest(raw, scope["manifest_sha256"])
    if any(manifest[k] != scope[k] for k in ("workspace","project")):
        raise ValueError("Manifest scope mismatch")
    return manifest
