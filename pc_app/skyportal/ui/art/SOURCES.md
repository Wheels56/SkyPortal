# Artwork in this folder

All original, made for SkyPortal in Blender by `pc_app/tools/blender/build_icons.py`.
No Skylanders artwork, characters or game assets are used.

- `element-<element>.png`: element medallions. The glyphs are SkyPortal's own
  (`skyportal/ui/glyphs.py`, exported by `tools/blender/export_glyphs.py`).
- `figure-<kind>-<element>.png`: figure stand-ins (`night/` holds the same, lit by moonlight). One for each figure kind (Skylander,
  Giant, Mini, Swapper, Trap, Trap Master, Vehicle, Item, Trophy) in each element.

Textures used while rendering are the CC0 photographs listed in `../photos/SOURCES.md`.
To rebuild: open Blender, run `build_icons.py`, then call `render_set()`, and scale
the results to 256 px.
