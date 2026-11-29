"""Render SkyPortal's Blender assets without opening Blender's window.

    blender -b --python tools/blender/cli_render.py -- stage-day
    blender -b --python tools/blender/cli_render.py -- stage-night
    blender -b --python tools/blender/cli_render.py -- icons            (day art)
    blender -b --python tools/blender/cli_render.py -- icons-night      (night figure stand-ins)

Then run `python tools/blender/pack_stage.py` to trim the stage masks.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
UI = os.path.join(PROJECT, "skyportal", "ui")


def load(name, ns):
    src = open(os.path.join(HERE, name), encoding="utf-8").read()
    exec(compile(src, name, "exec"), ns)


def main():
    mode = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "stage-day"
    ns = {"__name__": "skyportal_blender", "PROJECT": PROJECT}
    if mode.startswith("stage"):
        ns["NIGHT"] = mode == "stage-night"
        load("build_scene.py", ns)
        load("render_stage.py", ns)
        ns["render_stage"](os.path.join(UI, "stage"), ns["NIGHT"])
    elif mode.startswith("icons"):
        night = mode == "icons-night"
        ns["NIGHT_ICONS"] = night
        load("build_icons.py", ns)
        sc, meds, figs = ns["main"]()
        out = os.path.join(UI, "art", "night") if night else os.path.join(UI, "art")
        ns["render_set"](sc, meds, figs, out, None, None)
        if night:  # the night set is only figures; the medallions are the same by day and night
            for f in os.listdir(out):
                if f.startswith("element-"):
                    os.remove(os.path.join(out, f))
    print("CLI_RENDER_DONE", mode)


main()
