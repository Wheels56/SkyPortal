"""Build the SD-card files for installing the SkyPortal cIOS with the d2x cIOS Installer.

Takes the stock d2x cIOS Installer (the one wii.hacks.guide links to, which
contains d2x-v11-beta3) and adds a second cIOS group "d2x-v11-beta3-sky":
base IOS56 with all normal d2x modules plus SKYPORTAL.app. The stock group is
left byte-for-byte untouched, so your existing cIOS choices keep working.

usage: python make_installer.py <path to extracted apps/d2x-cios-installer> <out dir>
"""
import re
import shutil
import sys
from pathlib import Path

GROUP = "d2x-v11-beta3-sky"
BASE = "56"
HERE = Path(__file__).resolve().parent
CR = chr(13)
LF = chr(10)


def make_ciosmaps(xml: str) -> str:
    m = re.search(r'(<base ios="%s" version="\d+" contentscount=")(\d+)(" modulescount=")(\d+)(">)(.*?)(</base>)'
                  % BASE, xml, re.S)
    if not m:
        raise ValueError("base 56 not found in ciosmaps.xml")
    body = m.group(6)
    ids = [int(x, 16) for x in re.findall(r'<content id="(0x[0-9a-fA-F]+)"', body)]
    new_id = max(ids) + 1
    contents = int(m.group(2)) + 1
    modules = int(m.group(4)) + 1
    indent = re.search(LF + r"(\t+)<content", body).group(1)
    body = (body.rstrip() + LF + indent
            + f'<content id="{new_id:#x}" module="SKYPORTAL" tmdmoduleid="-1"/>' + LF + "\t\t")
    base_block = f"{m.group(1)}{contents}{m.group(3)}{modules}{m.group(5)}{body}{m.group(7)}"
    group_version = re.search(r'<ciosgroup name="[^"]+" version="(\d+)"', xml).group(1)
    group = (f'\t<ciosgroup name="{GROUP}" version="{group_version}" basescount="1">' + LF
             + "\t\t<!-- SkyPortal: d2x-v11-beta3 base 56 + virtual Portal of Power module -->" + LF
             + "\t\t" + base_block + LF + "\t</ciosgroup>" + LF)
    count = int(re.search(r'ciosgroupscount="(\d+)"', xml).group(1))
    xml = xml.replace(f'ciosgroupscount="{count}"', f'ciosgroupscount="{count + 1}"', 1)
    return xml.replace("</ciosmaps>", group + "</ciosmaps>", 1)


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    stock = src / "d2x-v11-beta3"
    raw = (src / "ciosmaps.xml").read_bytes().decode("utf-8")
    crlf = (CR + LF) in raw
    xml = raw.replace(CR + LF, LF)
    dst = out / "apps" / "d2x-cios-installer"
    mods = dst / GROUP
    mods.mkdir(parents=True, exist_ok=True)
    new_xml = make_ciosmaps(xml)
    if crlf:  # keep the stock file's line endings
        new_xml = new_xml.replace(LF, CR + LF)
    (dst / "ciosmaps.xml").write_bytes(new_xml.encode("utf-8"))
    needed = re.findall(r'module="(\w+)"', re.search(r'<base ios="56".*?</base>', xml, re.S).group(0))
    for name in needed:
        shutil.copy2(stock / f"{name}.app", mods / f"{name}.app")
    shutil.copy2(HERE.parent.parent / "release" / "SKYPORTAL.app", mods / "SKYPORTAL.app")
    print(f"wrote {dst}: ciosmaps.xml + {GROUP}/ ({', '.join(needed + ['SKYPORTAL'])})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
