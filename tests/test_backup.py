import json
import zipfile
import pytest
from documind.backup import create_backup, inspect_backup, restore_backup


def test_backup_restore_round_trip_and_manifest(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "metadata.json").write_text('{"docs": []}', encoding="utf8")
    (source / "uploads").mkdir()
    (source / "uploads" / "sample.pdf").write_bytes(b"sample-pdf")
    archive = tmp_path / "workspace.zip"
    details = create_backup(source, archive)
    assert details["files"] == 2
    assert len(inspect_backup(archive)["files"]) == 2
    target = tmp_path / "restored"
    result = restore_backup(archive, target)
    assert result["restored_files"] == 2
    assert (target / "metadata.json").read_text(encoding="utf8") == '{"docs": []}'
    assert (target / "uploads" / "sample.pdf").read_bytes() == b"sample-pdf"


def test_backup_rejects_tampered_content_before_restore(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "data.txt").write_text("original")
    archive = tmp_path / "backup.zip"
    create_backup(source, archive)
    target = tmp_path / "target"
    with zipfile.ZipFile(archive, "a") as zf:
        zf.writestr("data.txt", "tampered")
    with pytest.raises(ValueError, match="integrity"):
        restore_backup(archive, target)
    assert not target.exists() or not list(target.iterdir())


def test_backup_rejects_path_traversal(tmp_path):
    archive = tmp_path / "unsafe.zip"
    manifest = {"format": 1, "files": [{"path": "../outside.txt", "size": 1, "sha256": "x"}]}
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../outside.txt", "x")
        zf.writestr("documind-backup-manifest.json", json.dumps(manifest))
    with pytest.raises(ValueError, match="unsafe"):
        inspect_backup(archive)
