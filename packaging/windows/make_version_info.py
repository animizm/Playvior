"""Write the Windows version resource that PyInstaller embeds in Playvior.exe.

It fills in the Details tab of the executable's Properties (company, product
name, description, version, copyright). The version comes from the top-level
VERSION file.

    python packaging/windows/make_version_info.py [output-path]

The default output path is build/version_info.txt; pass it to PyInstaller
with --version-file.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

PUBLISHER = "Scott Atkins"
PRODUCT = "Playvior"
DESCRIPTION = "Playvior"
COPYRIGHT = "Copyright (C) 2026 Scott Atkins"

TEMPLATE = """\
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, 0),
    prodvers=({major}, {minor}, {patch}, 0),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', {company!r}),
        StringStruct('FileDescription', {description!r}),
        StringStruct('FileVersion', '{major}.{minor}.{patch}.0'),
        StringStruct('InternalName', {product!r}),
        StringStruct('LegalCopyright', {copyright!r}),
        StringStruct('OriginalFilename', 'Playvior.exe'),
        StringStruct('ProductName', {product!r}),
        StringStruct('ProductVersion', '{major}.{minor}.{patch}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main() -> int:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not match:
        print(f"VERSION does not hold a plain x.y.z number: {version!r}", file=sys.stderr)
        return 1
    major, minor, patch = match.groups()
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "version_info.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        TEMPLATE.format(
            major=major, minor=minor, patch=patch, company=PUBLISHER,
            description=DESCRIPTION, product=PRODUCT, copyright=COPYRIGHT,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
