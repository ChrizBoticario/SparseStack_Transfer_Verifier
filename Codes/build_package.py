"""Create the private source archive from the checked project files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "Assets" / "Packages" / "SparseStack_Transfer_Verifier-0.1.0.zip"


def build():
    paths = [ROOT / "README.md", ROOT / ".gitignore"]
    for name in ("Codes", "Documentation", "Assets/Portfolio"):
        paths.extend(path for path in (ROOT / name).rglob("*")
                     if path.is_file() and "__pycache__" not in path.parts)
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ARCHIVE.parent, prefix="archive-") as temporary:
        staged = Path(temporary) / ARCHIVE.name
        with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=7) as output:
            for path in sorted(paths):
                name = ROOT.name + "/" + path.relative_to(ROOT).as_posix()
                info = ZipInfo(name)
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                output.writestr(info, path.read_bytes(), compresslevel=7)
        staged.replace(ARCHIVE)
    print(ARCHIVE)


if __name__ == "__main__":
    build()
