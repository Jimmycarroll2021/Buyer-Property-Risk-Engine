import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import zipfile

import pytest


pack = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/package_release.py"))["package"]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def commit(repo):
    git(repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "synthetic release")


def test_archive_contains_only_pinned_selected_bytes(tmp_path):
    repo = tmp_path / "input"
    (repo / "scripts").mkdir(parents=True)
    git(repo, "init", "-q")
    selection = repo / "scripts/release-files.txt"
    selection.write_text("scripts/release-files.txt\nexample.json\n")
    (repo / "example.json").write_text('{"synthetic":true}')
    (repo / "file_manifest.json").write_text("historical receipt")
    secret = "synthetic-private-household"
    (repo / "local-only.json").write_text(secret)
    git(repo, "add", ".")
    commit(repo)
    revision = git(repo, "rev-parse", "HEAD")
    (repo / "export.html").write_text(secret)
    (repo / "example.json").write_text(secret)
    selection.write_text("scripts/release-files.txt\nexample.json\nlocal-only.json\nexport.html\n")
    git(repo, "add", "scripts/release-files.txt", "example.json")
    dest = tmp_path / "release.zip"
    pack(repo, dest)
    prefix = "property_risk_engine/"
    with zipfile.ZipFile(dest) as archive:
        assert set(archive.namelist()) == {prefix + p for p in ("example.json", "scripts/release-files.txt", "file_manifest.json")}
        manifest = json.loads(archive.read(prefix + "file_manifest.json"))
        assert manifest["source_commit"] == revision
        for row in manifest["files"]:
            body = archive.read(prefix + row["path"])
            assert secret.encode() not in body
            assert row["sha256"] == hashlib.sha256(body).hexdigest()
            assert row["bytes"] == len(body)
        assert archive.read(prefix + "example.json") == b'{"synthetic":true}'
    assert (repo / "file_manifest.json").read_text() == "historical receipt"

    original = dest.read_bytes()
    selection.write_text("scripts/release-files.txt\nmissing.json\n")
    git(repo, "add", "scripts/release-files.txt")
    commit(repo)
    with pytest.raises(ValueError, match="Expected committed regular file"):
        pack(repo, dest)
    assert dest.read_bytes() == original
