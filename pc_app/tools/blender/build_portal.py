"""Build the SkyPortal Portal of Power in Blender: the approved design in 3D.

The same shape as the app's 2D artwork (`skyportal/ui/portal_art.py`, design "ten 1"):

- a ring wall of big flat stones in a lighter grey, standing on a sloped band of two
  brick rows that tucks in under a ledge;
- ten square buttresses in a darker grey stone, with the same undercut-and-ledge
  profile, each topped with a polished steel point;
- a milky-white platform with a moulded five-arm swirl, which can take on the element
  colours of the figures on it (one colour, or split in half with a soft seam).

Stone uses the CC0 rock photograph from `skyportal/ui/photos/` (ambientCG Rock023),
the points use the brushed-metal one (Metal032). No game artwork is used.

Run it inside Blender (Text editor > Run Script), or from outside through the Blender
MCP add-on. It builds into its own scene, "SkyPortal Portal", and never touches others.
Set PROJECT to the repo's pc_app folder if Blender cannot work it out.
"""
import math
import os

import bmesh
import bpy
from mathutils import Vector

try:
    PROJECT  # noqa: B018  (may be set by whoever runs this)
except NameError:
    PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PHOTOS = os.path.join(PROJECT, "skyportal", "ui", "photos")

# ---------------------------------------------------------------- the approved shape (R = 1 m)
HEIGHT = 0.42 - (0.42 - 0.17) / 3       # wall height
TOP_COURSE = 0.17                        # the big stones above the ledge
LEDGE, BATTER = 0.06, 0.08               # how far the band tucks in, and its slope
ROWS = 2                                 # brick rows in the band
N_BUTT = 10
BUTT_ANGLE = 0.2                         # angular width the 2D design used
BUTT_PROUD, BUTT_EXTRA, POINT = 0.075, 0.06, 0.10
BLOCK_SPAN, BRICK_SPAN = 0.26, 0.13
R_IN = 0.84                              # inner radius of the wall = the platform's edge
SPIN = math.radians(8.0)                 # the buttresses' rotation, as in the app

H = HEIGHT
LT = H - TOP_COURSE                      # the ledge's height
Z_FLOOR = H - TOP_COURSE * 0.45          # the platform's surface
P_TOP = H + BUTT_EXTRA                   # top of the buttresses
P_OUT = 1.0 + BUTT_PROUD
R_BAND_TOP = 1.0 - LEDGE
R_BAND_BOT = R_BAND_TOP - BATTER
HW = math.sin(BUTT_ANGLE / 2)            # buttress half-width
PB_TOP = P_OUT - LEDGE
PB_BOT = PB_TOP - BATTER
SEAM = 0.004                             # the joint between stones, in radians at r = 1

WALL_GREY = (0.50, 0.52, 0.55)           # the two greys, as linear colour
BUTT_GREY = (0.11, 0.115, 0.125)
GROUT = (0.035, 0.037, 0.042)
MILKY = (0.86, 0.86, 0.83)

SCENE = "SkyPortal Portal"


def angle_of(k: int) -> float:
    """World angle of buttress k; the front of the portal faces the camera (-Y)."""
    return BUTT_ANGLE + 2 * math.pi * k / N_BUTT + SPIN


def xy(a: float, r: float):
    return r * math.cos(a), -r * math.sin(a)


# ---------------------------------------------------------------- scene
def fresh_scene() -> bpy.types.Scene:
    old = bpy.data.scenes.get(SCENE)
    if old is not None:
        for ob in list(old.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.scenes.remove(old)
    # and everything a previous build made, so names stay stable and nothing piles up
    for store in (bpy.data.materials, bpy.data.worlds, bpy.data.cameras, bpy.data.lights):
        for d in list(store):
            if d.name.startswith(("Portal", "Studio")) and d.users == 0 or d.name.startswith("Portal"):
                store.remove(d)
    for store in (bpy.data.meshes, bpy.data.curves, bpy.data.collections):
        for d in list(store):
            if d.users == 0:
                store.remove(d)
    sc = bpy.data.scenes.new(SCENE)
    if bpy.context.window:  # (none when rendering from the command line)
        bpy.context.window.scene = sc
    return sc


def link(sc, name, mesh, mat, coll):
    ob = bpy.data.objects.new(name, mesh)
    coll.objects.link(ob)
    if mat is not None:
        ob.data.materials.append(mat)
    return ob


def bevel(ob, width=0.008, segments=2):
    m = ob.modifiers.new("Bevel", "BEVEL")
    m.width, m.segments, m.limit_method = width, segments, "ANGLE"
    m.harden_normals = True
    return m


# ---------------------------------------------------------------- materials
def _img(nt, name):
    path = os.path.join(PHOTOS, name)
    img = bpy.data.images.get(name) or bpy.data.images.load(path, check_existing=True)
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = img
    n.projection = "BOX"
    n.projection_blend = 0.3
    return n


def stone_material(name, grey, scale):
    """A flat grey stone with the rock photograph laid over it (overlay, like the 2D art)."""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    img = _img(nt, "rock_dark.jpg")
    col = nt.nodes.new("ShaderNodeRGB")
    col.outputs[0].default_value = (*grey, 1.0)
    ov = nt.nodes.new("ShaderNodeMix")
    ov.data_type = "RGBA"
    ov.blend_type = "OVERLAY"
    ov.inputs["Factor"].default_value = 0.75
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.004
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = 0.72
    rough.inputs["To Max"].default_value = 0.95
    L = nt.links
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    L.new(mp.outputs["Vector"], img.inputs["Vector"])
    L.new(col.outputs[0], ov.inputs["A"])
    L.new(img.outputs["Color"], ov.inputs["B"])
    L.new(ov.outputs["Result"], bs.inputs["Base Color"])
    L.new(img.outputs["Color"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bs.inputs["Normal"])
    L.new(img.outputs["Color"], rough.inputs["Value"])
    L.new(rough.outputs["Result"], bs.inputs["Roughness"])
    L.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def steel_material():
    m = bpy.data.materials.new("Portal Steel")
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = (0.78, 0.80, 0.83, 1)
    bs.inputs["Metallic"].default_value = 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (6, 6, 6)
    img = _img(nt, "metal_brushed.jpg")
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = 0.16
    rough.inputs["To Max"].default_value = 0.32
    L = nt.links
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    L.new(mp.outputs["Vector"], img.inputs["Vector"])
    L.new(img.outputs["Color"], rough.inputs["Value"])
    L.new(rough.outputs["Result"], bs.inputs["Roughness"])
    L.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def plain_material(name, rgb, rough=0.9):
    m = bpy.data.materials.new(name)
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*rgb, 1)
    bs.inputs["Roughness"].default_value = rough
    return m


def platform_material():
    """Milky white, a little translucent, washed in the element colours from two inputs
    ("Player 1 colour", "Player 2 colour") with a soft seam, and a "Tint" amount (0 = white)."""
    m = bpy.data.materials.new("Portal Platform")
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Roughness"].default_value = 0.32
    bs.inputs["Subsurface Weight"].default_value = 0.25
    bs.inputs["Subsurface Radius"].default_value = (0.2, 0.2, 0.2)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    seam = nt.nodes.new("ShaderNodeMapRange")    # x from -0.08..0.08 m -> 0..1: the soft seam
    seam.inputs["From Min"].default_value = -0.08
    seam.inputs["From Max"].default_value = 0.08
    c1 = nt.nodes.new("ShaderNodeRGB")
    c1.name = c1.label = "Player 1 colour"
    c1.outputs[0].default_value = (1, 1, 1, 1)
    c2 = nt.nodes.new("ShaderNodeRGB")
    c2.name = c2.label = "Player 2 colour"
    c2.outputs[0].default_value = (1, 1, 1, 1)
    split = nt.nodes.new("ShaderNodeMix")
    split.data_type = "RGBA"
    milky = nt.nodes.new("ShaderNodeRGB")
    milky.outputs[0].default_value = (*MILKY, 1)
    amt = nt.nodes.new("ShaderNodeValue")
    amt.name = amt.label = "Tint"
    amt.outputs[0].default_value = 0.0
    wash = nt.nodes.new("ShaderNodeMix")
    wash.data_type = "RGBA"
    wash.blend_type = "MIX"
    glow = nt.nodes.new("ShaderNodeMath")
    glow.operation = "MULTIPLY"
    glow.inputs[1].default_value = 1.2
    L = nt.links
    L.new(tc.outputs["Object"], sep.inputs["Vector"])
    L.new(sep.outputs["X"], seam.inputs["Value"])
    L.new(seam.outputs["Result"], split.inputs["Factor"])
    L.new(c1.outputs[0], split.inputs["A"])
    L.new(c2.outputs[0], split.inputs["B"])
    L.new(milky.outputs[0], wash.inputs["A"])
    L.new(split.outputs["Result"], wash.inputs["B"])
    L.new(amt.outputs[0], wash.inputs["Factor"])
    L.new(wash.outputs["Result"], bs.inputs["Base Color"])
    L.new(split.outputs["Result"], bs.inputs["Emission Color"])  # light from inside the platform
    L.new(amt.outputs[0], glow.inputs[0])
    L.new(glow.outputs[0], bs.inputs["Emission Strength"])
    L.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return m


def set_platform_colours(left=None, right=None, tint=0.9):
    """Show element colours on the platform: one colour, two (split), or none (white)."""
    nt = bpy.data.materials["Portal Platform"].node_tree
    if left is None and right is None:
        nt.nodes["Tint"].outputs[0].default_value = 0.0
        return
    left = left or right
    right = right or left
    nt.nodes["Player 1 colour"].outputs[0].default_value = (*left, 1)
    nt.nodes["Player 2 colour"].outputs[0].default_value = (*right, 1)
    nt.nodes["Tint"].outputs[0].default_value = tint


# ---------------------------------------------------------------- geometry
def sector(a0, a1, profile, steps=10):
    """A curved stone: `profile` is its cross-section [(r, z), ...] (counter-clockwise),
    swept from angle a0 to a1. a0/a1 may be functions of r, so the stone's ends can sit
    flat against a buttress."""
    A0 = a0 if callable(a0) else (lambda r, v=a0: v)
    A1 = a1 if callable(a1) else (lambda r, v=a1: v)
    bm = bmesh.new()
    rings = []
    for k in range(steps + 1):
        t = k / steps
        ring = []
        for r, z in profile:
            a = A0(r) + (A1(r) - A0(r)) * t
            x, y = xy(a, r)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)
    n = len(profile)
    for k in range(steps):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("stone")
    bm.to_mesh(me)
    bm.free()
    return me


def prism(a, profile, half):
    """A square-sided block facing angle `a`: `profile` [(u, z), ...] across the radius,
    extruded `half` either side."""
    ca, sa = math.cos(a), -math.sin(a)          # radial direction (x, y)
    tx, ty = -sa, ca                             # across
    bm = bmesh.new()
    sides = []
    for s in (-half, half):
        sides.append([bm.verts.new((u * ca + s * tx, u * sa + s * ty, z)) for u, z in profile])
    n = len(profile)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((sides[0][i], sides[0][j], sides[1][j], sides[1][i]))
    bm.faces.new(sides[0])
    bm.faces.new(list(reversed(sides[1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("buttress")
    bm.to_mesh(me)
    bm.free()
    return me


def pyramid(a, half, u0, u1, z, height):
    ca, sa = math.cos(a), -math.sin(a)
    tx, ty = -sa, ca
    bm = bmesh.new()
    base = [bm.verts.new((u * ca + s * tx, u * sa + s * ty, z)) for u, s in
            ((u0, -half), (u1, -half), (u1, half), (u0, half))]
    um = (u0 + u1) / 2
    apex = bm.verts.new((um * ca, um * sa, z + height))
    for i in range(4):
        bm.faces.new((base[i], base[(i + 1) % 4], apex))
    bm.faces.new(list(reversed(base)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("point")
    bm.to_mesh(me)
    bm.free()
    return me


def side_angle(r):
    return math.asin(min(1.0, HW / r))


def build(sc):
    coll = bpy.data.collections.new("Portal")
    sc.collection.children.link(coll)
    wall_m = stone_material("Portal Wall Stone", WALL_GREY, 1.6)
    butt_m = stone_material("Portal Buttress Stone", BUTT_GREY, 1.6)
    steel_m = steel_material()
    grout_m = plain_material("Portal Grout", GROUT, 1.0)
    plat_m = platform_material()

    # grout: a solid core just inside every stone, so each joint shows dark mortar, never a hole
    core = [(R_IN + 0.004, 0.0), (R_BAND_BOT - 0.008, 0.0), (R_BAND_TOP - 0.008, LT),
            (0.992, LT), (0.992, H - 0.006), (R_IN + 0.004, H - 0.006)]
    # in two halves, front and back, so the front of the portal can be rendered on its own
    link(sc, "Grout Front", sector(0, math.pi, core, 80), grout_m, coll)
    link(sc, "Grout Back", sector(math.pi, 2 * math.pi, core, 80), grout_m, coll)

    # under the platform: a plain drum, out of sight
    link(sc, "Portal Base", sector(0, 2 * math.pi, [(0.0, 0.0), (R_BAND_BOT, 0.0), (R_IN + 0.01, Z_FLOOR - 0.01),
                                                     (0.0, Z_FLOOR - 0.01)], 96), grout_m, coll)

    # the platform: milky white with the moulded swirl
    disc = sector(0, 2 * math.pi, [(0.0, Z_FLOOR - 0.03), (R_IN + 0.006, Z_FLOOR - 0.03), (R_IN + 0.006, Z_FLOOR),
                                   (0.0, Z_FLOOR)], 128)
    plat = link(sc, "Platform", disc, plat_m, coll)
    for f in plat.data.polygons:
        f.use_smooth = False
    for arm in range(5):
        cu = bpy.data.curves.new(f"swirl{arm}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.022
        cu.bevel_resolution = 3
        sp = cu.splines.new("POLY")
        n = 90
        sp.points.add(n - 1)
        for k in range(n):
            t = k / (n - 1)
            r = R_IN * (0.04 + 0.86 * t)
            a = 2 * math.pi * arm / 5 + 3.4 * t + 0.25 * math.sin(t * 9 + arm)
            sp.points[k].co = (r * math.cos(a), r * math.sin(a), 0.0, 1)
            sp.points[k].radius = 0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 1.15)) ** 0.6
        s_ob = bpy.data.objects.new(f"Swirl {arm + 1}", cu)
        s_ob.scale = (1, 1, 0.45)      # a low, rounded ridge
        s_ob.location.z = Z_FLOOR - 0.002
        coll.objects.link(s_ob)
        cu.materials.append(plat_m)

    # the big stones and the brick band, each span ending square against its buttresses
    for k in range(N_BUTT):
        pa, pb = angle_of(k), angle_of(k + 1)

        def S(r, pa=pa):
            return pa + side_angle(r) + SEAM / r

        def E(r, pb=pb):
            return pb - side_angle(r) - SEAM / r

        span = pb - pa - BUTT_ANGLE
        m = max(2, round(span / BLOCK_SPAN))
        for q in range(m):
            def a0(r, q=q, m=m, S=S, E=E):
                return S(r) + (E(r) - S(r)) * q / m + (SEAM / r if q else 0)

            def a1(r, q=q, m=m, S=S, E=E):
                return S(r) + (E(r) - S(r)) * (q + 1) / m - (SEAM / r if q < m - 1 else 0)

            prof = [(R_IN, LT + 0.004), (1.0, LT + 0.004), (1.0, H), (R_IN, H)]
            st = link(sc, f"Stone {k + 1}.{q + 1}", sector(a0, a1, prof, 8), wall_m, coll)
            bevel(st, 0.01)
        # bricks: two staggered rows on the band that slopes in under the ledge
        zb = LT / ROWS
        for j in range(ROWS):
            z0, z1 = j * zb + 0.003, (j + 1) * zb - 0.003
            r0 = R_BAND_BOT + (R_BAND_TOP - R_BAND_BOT) * z0 / LT
            r1 = R_BAND_BOT + (R_BAND_TOP - R_BAND_BOT) * z1 / LT
            nb = max(2, round(span / BRICK_SPAN))
            off = 0.5 if j % 2 else 0.0
            for b in range(nb + 1):
                t0, t1 = max(0.0, (b - off) / nb), min(1.0, (b + 1 - off) / nb)
                if t1 - t0 < 0.08:
                    continue

                def ba0(r, t0=t0, S=S, E=E):
                    return S(r) + (E(r) - S(r)) * t0 + (SEAM / r if t0 > 0 else 0)

                def ba1(r, t1=t1, S=S, E=E):
                    return S(r) + (E(r) - S(r)) * t1 - (SEAM / r if t1 < 1 else 0)

                prof = [(R_IN + 0.02, z0), (r0, z0), (r1, z1), (R_IN + 0.02, z1)]
                br = link(sc, f"Brick {k + 1}.{j + 1}.{b + 1}", sector(ba0, ba1, prof, 4), wall_m, coll)
                bevel(br, 0.006)

    # the buttresses: darker stone, square, the same undercut-and-ledge profile, a steel point each
    for k in range(N_BUTT):
        a = angle_of(k)
        u_in = math.sqrt(R_IN ** 2 - HW ** 2)
        prof = [(u_in, 0.0), (PB_BOT, 0.0), (PB_TOP, LT), (P_OUT, LT), (P_OUT, P_TOP), (u_in, P_TOP)]
        bt = link(sc, f"Buttress {k + 1}", prism(a, prof, HW), butt_m, coll)
        bevel(bt, 0.012)
        pt = link(sc, f"Point {k + 1}", pyramid(a, HW * 0.82, u_in + 0.025, P_OUT - 0.025, P_TOP, POINT),
                  steel_m, coll)
        bevel(pt, 0.003, 1)
    return coll


# ---------------------------------------------------------------- camera, light, render
def stage(sc):
    w = bpy.data.worlds.new("Portal Sky")
    sc.world = w
    nt = w.node_tree
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = 0.9
    env = nt.nodes.new("ShaderNodeTexEnvironment")      # the app's daytime sky photo (CC0, Poly Haven)
    env.image = bpy.data.images.load(os.path.join(PHOTOS, "sky_day.jpg"), check_existing=True)
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])

    sun = bpy.data.lights.new("Key", "SUN")
    sun.energy = 3.2
    sun.angle = math.radians(3)
    sun.color = (1.0, 0.96, 0.9)
    so = bpy.data.objects.new("Key Light", sun)
    so.rotation_euler = (math.radians(48), 0, math.radians(-38))  # from the upper left, like the app
    sc.collection.objects.link(so)

    ground = bpy.data.meshes.new("Ground")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, radius=6, segments=64)
    bm.to_mesh(ground)
    bm.free()
    g = bpy.data.objects.new("Ground", ground)
    g.data.materials.append(plain_material("Studio Ground", (0.32, 0.33, 0.35), 0.95))
    sc.collection.objects.link(g)

    cam = bpy.data.cameras.new("Portal Camera")
    cam.lens = 70
    co = bpy.data.objects.new("Portal Camera", cam)
    elev, dist = math.radians(16), 4.9
    target = Vector((0, 0, 0.2))
    co.location = target + Vector((0, -dist * math.cos(elev), dist * math.sin(elev)))
    co.rotation_euler = (target - co.location).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(co)
    sc.camera = co

    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y = 1600, 1000
    r.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    try:
        sc.eevee.use_raytracing = True
        sc.eevee.use_shadows = True
    except AttributeError:
        pass


def main():
    sc = fresh_scene()
    build(sc)
    stage(sc)
    return sc


if __name__ == "__main__":
    main()
