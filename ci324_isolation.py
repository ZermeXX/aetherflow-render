"""Offline cache and credential isolation primitives; no remote operations."""
import hashlib
import hmac
import os
import re
import tempfile
from pathlib import Path
from contextlib import contextmanager
from secure_preflight import UUID, minimal_env

def cache_namespace(root, scope):
    workspace, project = scope.get("workspace"), scope.get("project")
    if workspace not in ("histoviva", "the_whisker_trio") or not isinstance(project,str) or not UUID.fullmatch(project):
        raise ValueError("Invalid cache scope")
    root = Path(root).resolve(strict=True)
    current = root
    for part in ("v2", workspace, project):
        current = current / part
        current.mkdir(mode=0o700, exist_ok=True)
        if current.is_symlink() or not current.is_dir():
            raise ValueError("Unsafe cache directory")
    return current

def cache_read(root, scope, key, trusted_digest):
    if not isinstance(key,str) or not re.fullmatch("[0-9a-f]{64}",key):
        raise ValueError("Invalid cache key")
    path = cache_namespace(root,scope) / (key+".mp4")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    import stat
    with os.fdopen(fd,"rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("Invalid cache object")
        data=f.read(8*1024*1024+1)
    if len(data)>8*1024*1024 or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),trusted_digest):
        raise ValueError("Cache integrity failure")
    return data

def cache_write(root, scope, key, data, trusted_digest):
    if not isinstance(key,str) or not re.fullmatch("[0-9a-f]{64}",key) or type(data) is not bytes or len(data)>8*1024*1024 or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),trusted_digest):
        raise ValueError("Invalid cache object")
    directory=cache_namespace(root,scope)
    fd,name=tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
        os.replace(name,directory/(key+".mp4"))
    finally:
        Path(name).unlink(missing_ok=True)

@contextmanager
def credential_context(credential, scope):
    """Synthetic test credential only; never accepts real cloud credentials."""
    if scope!="drive.readonly" or not isinstance(credential,dict) or set(credential)!={"synthetic_token"} or not isinstance(credential["synthetic_token"],str):
        raise ValueError("Credential scope denied")
    with tempfile.TemporaryDirectory(prefix="ci324-offline-") as td:
        root=Path(td)
        path=root/"credential"
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:
            f.write(credential["synthetic_token"])
        try:
            yield path,minimal_env(root)
        except Exception:
            raise RuntimeError("Offline credential operation failed") from None
        finally:
            path.unlink(missing_ok=True)
