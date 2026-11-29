"""Build skyportal/figure_db.json from Core of Light's figure catalogue.

Core of Light (github.com/tsapZ/SkylandersCoreOfLight) and its portal library
(github.com/tsapZ/skylanders-portal, branch feature/portal-menu) are MIT-licensed. This reads two of
the library's files and turns them into SkyPortal's figure list, following its rules:

- src/portal/skylander_catalog_data.h: every figure as (id, variant, name, game, category);
- src/portal/figure_info.cpp: each character's element (variants take their character's element:
  the longest character name the figure's name contains), the creation crystals' elements by toy
  id, and the traps' elements by trap id; and how a figure's version is badged.

Figures the catalogue has no element for keep the one SkyPortal's previous list gave them.

    python tools/build_figure_db.py path/to/skylander_catalog_data.h path/to/figure_info.cpp
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "skyportal" / "figure_db.json"

GAME_CODES = {"Spyro's Adventure": "SpyrosAdv", "Giants": "Giants", "Swap Force": "SwapForce",
              "Trap Team": "TrapTeam", "SuperChargers": "Superchargers", "Imaginators": "Imaginators"}
ELEMENTS = {"kMagic": "Magic", "kEarth": "Earth", "kWater": "Water", "kFire": "Fire", "kTech": "Tech",
            "kUndead": "Undead", "kLife": "Life", "kAir": "Air", "kLight": "Light", "kDark": "Dark"}
TRAP_ELEMENTS = {210: "Magic", 211: "Water", 212: "Air", 213: "Undead", 214: "Tech", 215: "Fire", 216: "Earth",
                 217: "Life", 218: "Dark", 219: "Light"}
# SkyPortal's kinds of figure, from the catalogue's categories
KINDS = {"Cores": "Skylander", "Variants": "Skylander", "Chase Variants": "Skylander", "LightCores": "Skylander",
         "Eon's Elite": "Skylander", "SuperChargers": "Skylander", "Senseis": "Skylander",
         "Sensei Variants": "Skylander", "Villain Senseis": "Skylander", "Villain Variants": "Skylander",
         "Giants": "Giant", "Swappers": "Swapper", "Traps": "Trap", "Trap Masters": "TrapMaster",
         "Minis": "Mini", "Sidekicks": "Mini", "Vehicles": "Vehicle", "Vehicle Variants": "Vehicle",
         "Items": "Item", "Creation Crystals": "Crystal", "Unreleased": "Unreleased"}
BADGES = {"Cores": "Series 1", "LightCores": "LightCore", "Giants": "Giant", "Sidekicks": "Sidekick",
          "Swappers": "Swapper", "Chase Variants": "Chase", "Variants": "Variant", "Minis": "Mini", "Traps": "Trap",
          "Trap Masters": "Trap Master", "Vehicles": "Vehicle", "Vehicle Variants": "Vehicle Variant",
          "Senseis": "Sensei", "Sensei Variants": "Sensei Variant", "Villain Senseis": "Villain Sensei",
          "Villain Variants": "Villain Variant", "Creation Crystals": "Creation Crystal", "Items": "Magic Item"}


def norm(s: str) -> str:
    return "".join(c for c in s.lower() if c.isalnum())


def display_name(name: str) -> str:
    return name.replace("_s", "'s").replace("’", "'")


def main() -> int:
    catalog_h, info_cpp = Path(sys.argv[1]), Path(sys.argv[2])
    rows = re.findall(r'\{(\d+), (\d+), "((?:[^"\\]|\\.)*)", "((?:[^"\\]|\\.)*)", "((?:[^"\\]|\\.)*)"\}',
                      catalog_h.read_text(encoding="utf-8"))
    info = info_cpp.read_text(encoding="utf-8")
    characters = [(name, ELEMENTS[el]) for name, el in re.findall(r'\{"([^"]+)", Element::(k\w+)\}', info)]
    crystals = {int(i): ELEMENTS[el] for i, el in re.findall(r"\{(\d+), Element::(k\w+)\}", info)}
    old = {}
    if OUT.exists():
        for r in json.loads(OUT.read_text(encoding="utf-8"))["figures"]:
            old[(r[0], r[1])] = r

    def element(fid: int, name: str, category: str) -> str:
        if category == "Creation Crystals":
            return crystals.get(fid, "")
        if category == "Traps":
            return TRAP_ELEMENTS.get(fid, "")
        if category in ("Items", "Unreleased"):
            return ""
        n, best = norm(name), ("", "")
        for cname, el in characters:  # the longest character name it contains
            if len(norm(cname)) > len(norm(best[0])) and norm(cname) in n:
                best = (cname, el)
        return best[1]

    def character(name: str, category: str) -> str:
        """Whose figure it is, as Core of Light's CharacterName finds it: the longest character name
        the figure's name contains ("Chop Chop" for "Legendary Chop Chop"); traps, items and the
        rest by their name without the edition in brackets."""
        base = re.sub(r"\s*\(.*\)$", "", name)
        if category in ("Items", "Traps", "Unreleased", "Creation Crystals"):
            return base
        n, best = norm(name), ""
        for cname, _el in characters:
            if len(norm(cname)) > len(norm(best)) and norm(cname) in n:
                best = cname
        if best and category == "Swappers":  # both halves of a swapper are one character
            return re.sub(r" (Top|Bottom)$", "", base)
        return best or base

    figures = []
    for fid, var, name, game, category in rows:
        fid, var = int(fid), int(var)
        name = display_name(name)
        el = element(fid, name, category) or (old.get((fid, var)) or [0, 0, "", "", ""])[4] or "Other"
        kind = KINDS.get(category, "Skylander")
        if kind == "Skylander":  # a variant of a giant, swapper, trap master or mini is still one
            prev = old.get((fid, var)) or next((r for k, r in old.items() if k[0] == fid), None)
            if prev and prev[5] in ("Giant", "Swapper", "TrapMaster", "Mini"):
                kind = prev[5]
        if kind == "Item" and "trophy" in name.lower():
            kind = "Trophy"
        m = re.search(r"\(Series (\d)\)", name)
        badge = f"Series {m.group(1)}" if m else BADGES.get(category, category)
        figures.append([fid, var, name, GAME_CODES.get(game, game), el, kind, category, badge,
                        character(name, category)])
    # a variant or chase of a toy is the same kind of figure as the toy (Patina Burn-Cycle is a vehicle)
    plain_kind = {}
    for f in figures:
        if f[6] not in ("Variants", "Chase Variants", "Unreleased"):
            plain_kind.setdefault(f[0], f[5])
    for f in figures:
        if f[6] in ("Variants", "Chase Variants") and f[0] in plain_kind:
            f[5] = plain_kind[f[0]]
    data = {"source": "Core of Light's figure catalogue (github.com/tsapZ/skylanders-portal, MIT), "
                      "built by tools/build_figure_db.py",
            "fields": ["id", "variant", "name", "game", "element", "kind", "category", "badge", "character"],
            "figures": figures}
    OUT.write_text(json.dumps(data, indent=0, ensure_ascii=False), encoding="utf-8")
    from collections import Counter
    print(len(figures), Counter(f[5] for f in figures), Counter(f[4] for f in figures))
    return 0


if __name__ == "__main__":
    sys.exit(main())
