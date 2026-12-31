# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, atomic files and a write-ahead undo log. All persisted backups are private."""

import base64
import contextlib
import fcntl
import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path


class Error(Exception):
    """An actionable error safe to print on the terminal."""


class Skip(Error):
    """The detected installation cannot safely use this component."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return base64.b64encode(data).decode("ascii")


def decode(text):
    return base64.b64decode(text, validate=True)


def dump(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def read_json(path):
    check_path(path)
    return json.loads(path.read_bytes())


def check_path(path):
    """Only replace independent regular files, never follow an alias on write."""
    if not path.is_absolute() or ".." in path.parts:
        raise Error(f"Expected an absolute path: {path}")
    for parent in reversed(path.parents):
        if parent.is_symlink():
            raise Error(f"Refusing symlink: {parent}")
        if os.geteuid() == 0 and parent.exists():
            st = parent.stat()
            if st.st_uid or st.st_mode & 0o022:
                raise Error(f"Unsafe system directory: {parent}")
    try:
        st = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o7000:
        raise Error(f"Refusing non-regular or linked file: {path}")
    if os.geteuid() == 0 and (st.st_uid or st.st_mode & 0o022):
        raise Error(f"Unsafe system file: {path}")


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def record(data, mode=0o644):
    return {"bytes": encode(data), "mode": mode}


def snapshot(path):
    check_path(path)
    if not path.exists():
        return None
    st = path.stat()
    if st.st_size > 8 * 1024 * 1024:
        raise Error(f"Unexpectedly large file: {path}")
    result = record(path.read_bytes(), stat.S_IMODE(st.st_mode))
    result["uid"], result["gid"] = st.st_uid, st.st_gid
    result["attrs"] = {k: encode(os.getxattr(path, k)) for k in os.listxattr(path)}
    return result


def put(path, value):
    """Commit with rename in the target directory; preserve original ACLs and labels."""
    check_path(path)
    if value is None:
        if path.exists():
            path.unlink()
            sync_dir(path.parent)
        return
    missing = [p for p in path.parents if not p.exists()]
    for parent in reversed(missing):
        parent.mkdir(mode=0o755)
        parent.chmod(0o755)
    fd, name = tempfile.mkstemp(prefix=".dollarbird-", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(decode(value["bytes"]))
            out.flush()
            if "uid" in value:
                os.fchown(fd, value["uid"], value["gid"])
            os.fchmod(fd, value["mode"])
            for key, b64 in value.get("attrs", {}).items():
                content = decode(b64)
                if key not in os.listxattr(fd) or os.getxattr(fd, key) != content:
                    os.setxattr(fd, key, content)
            os.fsync(fd)
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        tmp.unlink(missing_ok=True)


def new_dirs(paths):
    return sorted({str(p) for path in paths for p in path.parents if not p.exists()},
                  key=len, reverse=True)


def cleanup_dirs(dirs):
    for name in sorted(dirs, key=len, reverse=True):
        try:
            Path(name).rmdir()  # Only remove our own now-empty directories.
        except OSError:
            pass


@contextlib.contextmanager
def locked(state, mode):
    check_path(state / "pending.json")
    state.mkdir(mode=mode, parents=True, exist_ok=True)
    if state.stat().st_uid != os.geteuid() or state.stat().st_mode & 0o022:
        raise Error(f"Unsafe backup directory: {state}")
    # No lock file to remove or recreate while another process is waiting.
    fd = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Error("Another Dollarbird transaction is running") from exc
        yield
    finally:
        os.close(fd)


class Journal:
    """Persist pre-transaction files and component-specific undo data before any edits."""

    def __init__(self, state):
        self.path = state / "pending.json"

    def begin(self, paths, extra):
        if self.path.exists():
            raise Error("Interrupted operation. Run recover first.")
        data = {"files": {str(p): snapshot(p) for p in paths},
                "dirs": new_dirs(paths), "extra": extra}
        put(self.path, record(dump(data), 0o600))

    def rollback(self, restore, before_files=None):
        if not self.path.exists():
            return
        data = read_json(self.path)
        if before_files:
            before_files(data["extra"])
        for name, value in data["files"].items():
            put(Path(name), value)
        restore(data["extra"])
        cleanup_dirs(data["dirs"])
        self.commit()

    def commit(self):
        self.path.unlink()
        sync_dir(self.path.parent)
