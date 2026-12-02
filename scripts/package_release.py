"""Package the explicitly selected regular files of one committed source revision."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SELECTION = "scripts/release-files.txt"
PREFIX = "property_risk_engine/"


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def package(root, archive):
    revision = git(root, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    tree = {}
    for entry in git(root, "ls-tree", "-rz", revision).split(b"\0"):
        if entry:
            info, name = entry.split(b"\t", 1)
            mode, kind, oid = info.decode("ascii").split()
            tree[name.decode("utf-8")] = (mode, kind, oid)
    mode, kind, oid = tree[SELECTION]
    if mode != "100644" or kind != "blob":
        raise ValueError("Expected committed regular release selection file")
    selected = git(root, "cat-file", "blob", oid).decode().splitlines()
    if not selected or len(set(selected)) != len(selected) or SELECTION not in selected:
        raise ValueError("Invalid release selection")

    archive.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=archive.parent)
    os.close(fd)
    temporary = Path(temp_name)
    manifest = {"source_commit": revision, "scope": "Committed files selected by " + SELECTION,
                "files": []}
    try:
        with zipfile.ZipFile(temporary, "w") as output:
            for name in selected:
                path = PurePosixPath(name)
                if (not name or name != path.as_posix() or path.is_absolute() or ".." in path.parts
                        or "\\" in name or ":" in name or name == "file_manifest.json"):
                    raise ValueError(f"Invalid release path: {name!r}")
                mode, kind, oid = tree.get(name, (None, None, None))
                if kind != "blob" or mode not in {"100644", "100755"}:
                    raise ValueError(f"Expected committed regular file: {name}")
                body = git(root, "cat-file", "blob", oid)
                member = zipfile.ZipInfo(PREFIX + name)
                member.create_system = 3
                member.external_attr = int(mode, 8) << 16
                output.writestr(member, body, compress_type=zipfile.ZIP_DEFLATED)
                manifest["files"].append({"path": name, "bytes": len(body),
                                          "sha256": hashlib.sha256(body).hexdigest()})
            output.writestr(PREFIX + "file_manifest.json", json.dumps(manifest, indent=2) + "\n",
                            compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(temporary) as saved:
            if saved.testzip() or set(saved.namelist()) != {PREFIX + name for name in [*selected, "file_manifest.json"]}:
                raise ValueError("Archive integrity or member list mismatch")
            for row in manifest["files"]:
                if hashlib.sha256(saved.read(PREFIX + row["path"])).hexdigest() != row["sha256"]:
                    raise ValueError("Archive member checksum mismatch")
        os.replace(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    return {"archive": str(archive), "source_commit": revision, "files": len(selected) + 1,
            "bytes": archive.stat().st_size, "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "verified_manifest_entries": len(selected)}


if __name__ == "__main__":
    destination = ROOT.parent / "outputs" / "Property_Risk_Engine_v0_1.zip"
    print(json.dumps(package(ROOT, destination), indent=2))
