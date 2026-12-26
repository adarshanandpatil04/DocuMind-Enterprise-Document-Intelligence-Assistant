"""Verified workspace backup and restore helpers."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import zipfile
import sqlite3

MANIFEST = "documind-backup-manifest.json"


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def create_backup(data_dir, output_path):
    """Create a ZIP backup with a SHA-256 manifest; returns file metadata."""
    root = Path(data_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError("Workspace data directory does not exist.")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            relative = path.relative_to(root).as_posix()
            if relative == MANIFEST or "__pycache__" in Path(relative).parts:
                continue
            suffixes = path.suffixes
            if path.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
                fd, snapshot_name = tempfile.mkstemp(suffix=path.suffix, prefix="documind-sqlite-snapshot-")
                os.close(fd)
                try:
                    with sqlite3.connect(str(path)) as source_db, sqlite3.connect(snapshot_name) as snapshot_db:
                        source_db.backup(snapshot_db)
                    snapshot = Path(snapshot_name)
                    archive.write(snapshot, relative)
                    entries.append({"path": relative, "size": snapshot.stat().st_size, "sha256": _digest(snapshot)})
                finally:
                    try: os.unlink(snapshot_name)
                    except OSError: pass
            else:
                archive.write(path, relative)
                entries.append({"path": relative, "size": path.stat().st_size, "sha256": _digest(path)})
        archive.writestr(MANIFEST, json.dumps({"format": 1, "files": entries}, indent=2))
    return {"path": str(output), "files": len(entries), "bytes": output.stat().st_size}


def inspect_backup(backup_path):
    """Validate archive paths and all checksums before any restore writes occur."""
    path = Path(backup_path)
    with zipfile.ZipFile(path, "r") as archive:
        names = archive.namelist()
        if MANIFEST not in names:
            raise ValueError("This ZIP does not contain a DocuMind backup manifest.")
        manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
        if manifest.get("format") != 1 or not isinstance(manifest.get("files"), list):
            raise ValueError("Unsupported or invalid backup manifest.")
        seen = set()
        for item in manifest["files"]:
            name = item.get("path", "")
            member = PurePosixPath(name)
            if not name or member.is_absolute() or ".." in member.parts or "\\" in name or name in seen:
                raise ValueError("Backup contains an unsafe or duplicate path.")
            seen.add(name)
            if name not in names:
                raise ValueError(f"Backup file is missing: {name}")
            data = archive.read(name)
            if len(data) != int(item.get("size", -1)) or hashlib.sha256(data).hexdigest() != item.get("sha256"):
                raise ValueError(f"Backup integrity check failed: {name}")
        unexpected = set(names) - seen - {MANIFEST}
        if unexpected:
            raise ValueError("Backup contains unlisted files.")
    return manifest


def restore_backup(backup_path, data_dir):
    """Restore a verified backup into the workspace, preserving relative paths."""
    manifest = inspect_backup(backup_path)
    root = Path(data_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    restored = 0
    with zipfile.ZipFile(backup_path, "r") as archive:
        for item in manifest["files"]:
            destination = (root / PurePosixPath(item["path"])).resolve()
            if root != destination and root not in destination.parents:
                raise ValueError("Restore destination escaped the workspace.")
            destination.parent.mkdir(parents=True, exist_ok=True)
            data = archive.read(item["path"])
            fd, temporary = tempfile.mkstemp(prefix=".documind-restore-", dir=str(destination.parent))
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, destination)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            restored += 1
    return {"restored_files": restored, "destination": str(root)}
