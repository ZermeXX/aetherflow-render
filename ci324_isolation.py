"""Offline cache and credential isolation primitives; no remote operations."""
import hashlib
import hmac
import os
import re
import tempfile
from pathlib import Path
from contextlib import contextmanager
from secure_preflight import UUID, minimal_env

import stat
import secrets

@contextmanager
def cache_directory(root, scope):
    workspace, project = scope.get("workspace"), scope.get("project")
    if workspace not in ("histoviva", "the_whisker_trio") or not isinstance(project,str) or not UUID.fullmatch(project):
        raise ValueError("Invalid cache scope")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    # Walk every component without following symlinks, including root parents.
    absolute = Path(os.path.abspath(root))
    fd = os.open("/", flags)
    try:
        for part in absolute.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd); fd = child
        for part in ("v2", workspace, project):
            try: os.mkdir(part, mode=0o700, dir_fd=fd)
            except FileExistsError: pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd); fd = child
            st = os.fstat(fd)
            if st.st_uid != os.geteuid() or st.st_mode & 0o077:
                raise ValueError("Unsafe cache permissions")
        yield fd
    finally:
        os.close(fd)

def cache_namespace(root, scope):
    with cache_directory(root, scope):
        return Path(root)/"v2"/scope["workspace"]/scope["project"]

def cache_read(root, scope, key, trusted_digest):
    if not isinstance(key,str) or not re.fullmatch("[0-9a-f]{64}",key):
        raise ValueError("Invalid cache key")
    with cache_directory(root,scope) as directory:
        try:
            fd = os.open(key+".mp4", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return None
        with os.fdopen(fd,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid() or st.st_mode & 0o077:
                raise ValueError("Invalid cache object")
            data=f.read(8*1024*1024+1)
    if len(data)>8*1024*1024 or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),trusted_digest):
        raise ValueError("Cache integrity failure")
    return data

def cache_write(root, scope, key, data, trusted_digest):
    if not isinstance(key,str) or not re.fullmatch("[0-9a-f]{64}",key) or type(data) is not bytes or len(data)>8*1024*1024 or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),trusted_digest):
        raise ValueError("Invalid cache object")
    with cache_directory(root,scope) as directory:
        name=".tmp-"+secrets.token_hex(16)
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=directory)
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name,key+".mp4",src_dir_fd=directory,dst_dir_fd=directory)
        finally:
            try: os.unlink(name,dir_fd=directory)
            except FileNotFoundError: pass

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
