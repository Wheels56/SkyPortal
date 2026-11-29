# The rendered stage

All original, rendered in Blender from `pc_app/tools/blender/` (`build_scene.py`, which
includes the portal from `build_portal.py`), by `render_stage.py`, then trimmed by
`pack_stage.py`. No Skylanders artwork or game assets are used.

- `stage-day.jpg`, `stage-night.jpg`: the floating islands, clouds, sky and the portal.
- `portal-front-day.png`, `portal-front-night.png`: the front of the portal on its own, which the
  app draws over the figures so they stand inside the ring.
- `platform-mask.png`: the visible part of the platform (grey level = coverage), which the
  app washes in the element colours of the figures on it.
- `stage.json`: the picture's size, and where the platform sits in it.

Textures used while rendering are the CC0 photographs listed in `../photos/SOURCES.md`.
