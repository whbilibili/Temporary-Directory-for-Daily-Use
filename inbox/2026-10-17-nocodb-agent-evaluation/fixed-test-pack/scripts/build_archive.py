"""Create a portable ZIP excluding environments, credentials and runtime traces."""
import hashlib
import json
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDE_PARTS = {".venv", "node_modules", "__pycache__", "runs", ".promptfoo", ".git"}


def included(path):
    relative = path.relative_to(ROOT)
    return path.is_file() and not path.is_symlink() and not any(p in EXCLUDE_PARTS for p in relative.parts) and path.name != ".env" and not path.name.endswith((".local.json", ".local.toml", ".pyc", ".zip"))


def main():
    manifest_path = ROOT / "data/file-manifest.json"
    files = []
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_PARTS]
        files += [p for name in names if included(p := Path(folder) / name) and p != manifest_path]
    files.sort()
    records = [{"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    manifest_path.write_text(json.dumps({"artifact": "fixed-test-pack", "secrets_included": False, "files": records}, ensure_ascii=False, indent=2)+"\n")
    target = ROOT.parent / "fixed-test-pack.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for p in files+[manifest_path]:
            archive.write(p, "fixed-test-pack/"+p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert len([n for n in archive.namelist() if n.startswith("fixed-test-pack/tools/") and n.endswith(".py")]) == 15
        assert not any("node_modules/" in n or ".venv/" in n or n.endswith("models.local.json") for n in archive.namelist())
    print(json.dumps({"archive": str(target), "files": len(files)+1, "bytes": target.stat().st_size, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}, ensure_ascii=False))


if __name__ == "__main__": main()
