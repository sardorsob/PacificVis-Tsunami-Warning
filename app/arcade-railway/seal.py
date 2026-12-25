import hashlib
import json
import stat
import sys
import zipfile
from pathlib import Path

out = Path(__file__).resolve().parent.parent
root = out / "package"
pins = dict(
    zip(
        [".dockerignore", "Dockerfile", "checksums.json", "server.mjs", "railway.toml"],
        [
            "28352dc55f8dbea1037815f15d5583ebb68cff8b3e3bcc292e5fac285baffe12",
            "6063e00166933ce946001a1facba5846408f7e4ede1367333d378f0211fbc0a3",
            "a134c990c3872980f388658e983112c32a8d61c1ee9ee58b406720293e120461",
            "3c9cb3f2d0c800f3f97dce927991fca6df1b0a98753a4eb6c02b29619085a1ca",
            "469c49e64ff6f6b0993f30fec558e036b7c7b420d8984b47fee74f0734eb7783",
        ],
        strict=False,
    )
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(d):
    assert not d.is_symlink() and not any(p.is_symlink() for p in d.rglob("*"))
    assert set(p.name for p in d.iterdir()) == set(pins) | {"public"}
    for f, v in pins.items():
        assert sha((d / f).read_bytes()) == v, f
    files = json.loads((d / "checksums.json").read_text())
    assert len(files) == 219 and set(files) == set(p.name for p in (d / "public").iterdir())
    for f, v in files.items():
        assert sha((d / "public" / f).read_bytes()) == v, f
    return sorted(list(pins) + ["public/" + f for f in files])


assert __debug__
files = verify(root)
path = out / "Pacific-Arcade-Railway-v4.zip"
file_mode = stat.S_IFREG | 0o644
with zipfile.ZipFile(path, "x") as z:
    for f in files:
        info = zipfile.ZipInfo(f)
        info.create_system = 3  # Unix, including when packaging on other platforms.
        info.external_attr = file_mode << 16
        z.writestr(info, (root / f).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
dest = Path(sys.argv[1])
dest.mkdir()
with zipfile.ZipFile(path) as z:
    assert z.namelist() == files and z.testzip() is None
    # Python's extractall ignores Unix modes. Check what system unzip will see.
    assert all(i.create_system == 3 and i.external_attr >> 16 == file_mode for i in z.infolist())
    z.extractall(dest)
assert verify(dest) == files
print(path.stat().st_size, sha(path.read_bytes()), len(files))
