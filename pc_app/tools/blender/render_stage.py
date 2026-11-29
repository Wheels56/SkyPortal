"""Render the app's stage from the Skylands scene: a backdrop for each portal, a mask of its
platform, the front of its ring on its own, and where its platform sits in the picture.

Run after build_scene.py has been loaded (it uses build(), NIGHT and the portal's shape).
Each portal gets its own shot, from the same place, with the camera turned to face it
squarely, so its island stands level (a wide lens leans anything far off to the side).
The app's pan slides from one shot to the other. Writes into skyportal/ui/stage/:

- stage-day.jpg / stage-night.jpg, and stage-gear-day.jpg / stage-gear-night.jpg (the small
  portal's shot): sky, islands, clouds and the portal (platform white);
- portal-front-*.png and gear-portal-front-*.png: the front of each ring, drawn over figures;
- platform-mask.png and gear-platform-mask.png: the visible part of each platform (alpha);
- stage.json: each shot's size, and its platform's centre and axes in its pixels.
"""
import json
import math
import os

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

STAGE_W, STAGE_H = 3200, 1800
CAMERA_AT = (0.0, -8.4, 2.05)
PITCH = math.radians(8.5)  # looking a little down


def aim(sc, yaw=0.0):
    """The stage camera, turned by `yaw` (to the left for positive) from facing the main portal."""
    co = sc.camera
    co.data.lens = 24
    co.data.sensor_fit = "AUTO"
    co.location = CAMERA_AT
    co.rotation_euler = (math.pi / 2 - PITCH, 0, yaw)
    for vl in sc.view_layers:  # (positions are only worked out on an update)
        vl.update()


def gear_yaw(sc):
    root = sc.objects.get("Gear Portal")
    d = root.matrix_world.translation - Vector(CAMERA_AT)
    return math.atan2(-d.x, d.y)


def project(sc, co):
    v = world_to_camera_view(sc, sc.camera, Vector(co))
    return [v.x * STAGE_W, (1 - v.y) * STAGE_H]


def portal_info(sc, m):
    """One portal's platform in the current shot; `m` places the portal (its own metres) in the world."""
    zf = P["Z_FLOOR"]

    def at(x, y, z):
        return project(sc, m @ Vector((x, y, z)))
    c = at(0, 0, zf)
    ex = at(1, 0, zf)         # one (portal) metre across the platform, to the right
    ey = at(0, -1, zf)        # one metre toward the camera
    ez = at(0, 0, zf + 1)     # one metre up from the platform
    top = at(0, 0, P["P_TOP"] + P["POINT"])
    rim = [at(math.cos(a) * 1.08, -math.sin(a) * 1.08, z) for a in [k * math.pi / 8 for k in range(16)]
           for z in (0, P["P_TOP"] + P["POINT"])]
    return dict(size=[STAGE_W, STAGE_H], platform_center=c, platform_radius=P["R_IN"],
                axis_x=[ex[0] - c[0], ex[1] - c[1]], axis_toward=[ey[0] - c[0], ey[1] - c[1]],
                axis_up=[ez[0] - c[0], ez[1] - c[1]], portal_top=top,
                portal_bounds=[min(p[0] for p in rim), min(p[1] for p in rim),
                               max(p[0] for p in rim), max(p[1] for p in rim)])


def render_to(sc, path, transparent):
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = STAGE_W, STAGE_H, 100
    r.film_transparent = transparent
    if transparent:
        r.image_settings.file_format = "PNG"
        r.image_settings.color_mode = "RGBA"
    else:
        r.image_settings.file_format = "JPEG"
        r.image_settings.color_mode = "RGB"
        r.image_settings.quality = 88
    r.filepath = path
    bpy.ops.render.render(write_still=True, scene=sc.name)


def front_objects(sc, which):
    """The parts of a portal in front of its own platform (front wall, bricks, buttresses, points)."""
    if which == "main":
        coll, to_local = bpy.data.collections.get("Portal"), Matrix.Identity(4)
    else:
        coll = bpy.data.collections.get("Gear Portal Parts")
        to_local = sc.objects["Gear Portal"].matrix_world.inverted()
    front = set()
    for ob in coll.all_objects:
        if ob.type not in ("MESH", "CURVE"):
            continue
        if ob.name.split(".")[0].startswith(("Platform", "Swirl", "Portal Base")):
            continue
        centre = to_local @ (ob.matrix_world @ (sum((Vector(c) for c in ob.bound_box), Vector()) / 8))
        if centre.y < -0.12:
            front.add(ob.name)
    return front


def render_front(sc, path, which):
    """That portal's front, lit exactly as in its backdrop, everything else held out: the app
    draws it over the figures, so they stand inside the ring."""
    front = front_objects(sc, which)
    for ob in sc.objects:
        if ob.type in ("MESH", "CURVE"):
            ob.is_holdout = ob.name not in front
    render_to(sc, path, True)
    for ob in sc.objects:
        ob.is_holdout = False


def render_platform_masks(sc, out_dir, shots):
    """Alpha = where a platform shows: the platforms lit flat white, everything else held out."""
    white = bpy.data.materials.new("Mask White")
    nt = white.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    keep = {"Platform"} | {f"Swirl {k}" for k in range(1, 6)}
    for ob in sc.objects:
        if ob.name.split(".")[0] in keep:   # (copies of the portal carry .001 names)
            for slot in ob.material_slots:
                slot.material = white
        elif ob.type in ("MESH", "CURVE"):
            ob.is_holdout = True
    for prefix, yaw in shots:
        aim(sc, yaw)
        render_to(sc, os.path.join(out_dir, f"{prefix}platform-mask.png"), True)


def render_stage(out_dir, night):
    os.makedirs(out_dir, exist_ok=True)
    sc = build()
    for vl in sc.view_layers:
        vl.update()
    tod = "night" if night else "day"
    shots = [("", 0.0)]
    has_gear = sc.objects.get("Gear Portal") is not None
    if has_gear:
        shots.append(("gear-", gear_yaw(sc)))
    info = {}
    for prefix, yaw in shots:
        aim(sc, yaw)
        name = "stage" if not prefix else "stage-gear"
        render_to(sc, os.path.join(out_dir, f"{name}-{tod}.jpg"), False)
        render_front(sc, os.path.join(out_dir, f"{prefix}portal-front-{tod}.png"), "gear" if prefix else "main")
        if prefix:
            info["gear"] = portal_info(sc, sc.objects["Gear Portal"].matrix_world)
        else:
            info.update(portal_info(sc, Matrix.Identity(4)))
    if not night:
        with open(os.path.join(out_dir, "stage.json"), "w", encoding="utf-8") as fh:
            json.dump(info, fh, indent=1)
        render_platform_masks(sc, out_dir, shots)
    return info
