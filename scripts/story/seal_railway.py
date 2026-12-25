"""Seal the reviewed Railway candidate only. This never contacts Railway."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from scripts.story.retain_travel import digest

PINS = {
    "checksums.json": "c7bff0cd0459f2f1d57e798bac92abc4214b8413b76bf27ef04491973b66d8d7",
    "server.mjs": "d36553b21cafa51d7de86e973725898bc6c4b0629a49d51a07615fed60c9edba",
    "railway.toml": "469c49e64ff6f6b0993f30fec558e036b7c7b420d8984b47fee74f0734eb7783",
    "Dockerfile": "74277e28249d1c64f6fa597e31c83ff6f5cf043659c335030cf1029d31909b15",
    ".dockerignore": "28352dc55f8dbea1037815f15d5583ebb68cff8b3e3bcc292e5fac285baffe12",
}


def check(folder: Path) -> dict[str, str]:
    if folder.is_symlink() or (folder / "public").is_symlink():
        raise ValueError("Linked directory")
    if {p.name for p in folder.iterdir()} != set(PINS) | {"public"}:
        raise ValueError("Unexpected root files")
    for name, pin in PINS.items():
        p = folder / name
        if p.is_symlink() or not p.is_file() or digest(p) != pin:
            raise ValueError("Changed root file " + name)
    public: dict[str, str] = json.loads((folder / "checksums.json").read_bytes())
    if set(public) != {p.name for p in (folder / "public").iterdir()}:
        raise ValueError("Unexpected public files")
    pins = {**PINS, **{"public/" + k: v for k, v in public.items()}}
    for name, pin in pins.items():
        p = folder / name
        if p.is_symlink() or not p.is_file() or digest(p) != pin:
            raise ValueError("Changed package file " + name)
    return pins


def seal(folder: Path, target: Path) -> None:
    pins = check(folder)
    if target.resolve().is_relative_to(folder.resolve()):
        raise ValueError("Save outside the package")
    with ZipFile(target, "x") as archive:
        for name, pin in sorted(pins.items()):
            content = (folder / name).read_bytes()
            if sha256(content).hexdigest() != pin:
                raise ValueError("File changed during packaging")
            entry = ZipInfo(name)
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content)
    with ZipFile(target) as archive:
        if archive.namelist() != sorted(pins) or any(
            sha256(archive.read(name)).hexdigest() != pin for name, pin in pins.items()
        ):
            raise ValueError("Package readback failed")
    print(len(pins), "files", digest(target))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    seal(args.folder, args.zip)
