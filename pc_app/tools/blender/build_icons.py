"""Original SkyPortal artwork, made in Blender: element medallions and figure stand-ins.

Nothing here copies Skylanders artwork or characters. The glyphs are the app's own
(exported from skyportal/ui/glyphs.py by export_glyphs.py); everything else is generic
shapes - stone, steel, enamel and crystal - in the style of the portal model.

- Element medallions: the glyph raised in polished steel over element-coloured enamel,
  in a steel rim.
- Figure stand-ins: a stone display base carrying the element medallion on its front,
  and above it a glowing crystal piece whose shape says what kind of figure it is
  (Skylander, Giant, Mini, Swapper, Trap, Trap Master, Vehicle, Item, Trophy). The
  crystal's arrangement is seeded by the figure, so no two figures look the same.

Builds into its own scene, "SkyPortal Icons". render_set() writes transparent PNGs.
"""
import json
import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

try:
    PROJECT  # noqa: B018
except NameError:
    PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(PROJECT, "tools", "blender")
PHOTOS = os.path.join(PROJECT, "skyportal", "ui", "photos")
SCENE = "SkyPortal Icons"

ELEMENT_COLORS = {  # the app's element colours (sRGB hex)
    "Magic": "#b76cf2", "Water": "#3fa9f5", "Fire": "#ff6a3d", "Earth": "#b88346", "Air": "#8fdcff",
    "Life": "#68d445", "Undead": "#a59ac8", "Tech": "#f5a524", "Light": "#ffe36b", "Dark": "#7b62d6",
    "Other": "#c7cde6",
}
ELEMENTS = list(ELEMENT_COLORS)
KINDS = ["Skylander", "Giant", "Mini", "Swapper", "Trap", "TrapMaster", "Vehicle", "Item", "Trophy"]


def srgb(hexstr, boost=1.0):
    h = hexstr.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [(v / 12.92) if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return tuple(min(1.0, v * boost) for v in lin)


# ---------------------------------------------------------------- materials (cached by name)
def _mat(name):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m, None
    m = bpy.data.materials.new(name)
    return m, m.node_tree


def steel(polished=True):
    m, nt = _mat("Icon Steel" + (" Polished" if polished else ""))
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.80, 0.82, 0.85, 1)
    bs.inputs["Metallic"].default_value = 1.0
    bs.inputs["Roughness"].default_value = 0.14 if polished else 0.32
    if not polished:
        img = nt.nodes.new("ShaderNodeTexImage")
        img.image = bpy.data.images.load(os.path.join(PHOTOS, "metal_brushed.jpg"), check_existing=True)
        img.projection = "BOX"
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (5, 5, 5)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], img.inputs["Vector"])
        rr = nt.nodes.new("ShaderNodeMapRange")
        rr.inputs["To Min"].default_value = 0.2
        rr.inputs["To Max"].default_value = 0.38
        nt.links.new(img.outputs["Color"], rr.inputs["Value"])
        nt.links.new(rr.outputs["Result"], bs.inputs["Roughness"])
    return m


def gilt():
    """Polished gold, for the raised glyphs."""
    m, nt = _mat("Icon Gilt")
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (1.0, 0.70, 0.26, 1)
    bs.inputs["Metallic"].default_value = 1.0
    bs.inputs["Roughness"].default_value = 0.12
    hammer = nt.nodes.new("ShaderNodeTexVoronoi")   # a faint hammered finish, so light breaks across it
    hammer.inputs["Scale"].default_value = 60
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(hammer.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    return m


def stone():
    m, nt = _mat("Icon Stone")
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(os.path.join(PHOTOS, "rock_dark.jpg"), check_existing=True)
    img.projection = "BOX"
    img.projection_blend = 0.3
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], img.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "OVERLAY"
    mix.inputs["Factor"].default_value = 0.8
    mix.inputs["A"].default_value = (0.42, 0.43, 0.46, 1)
    nt.links.new(img.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.85
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.4
    nt.links.new(img.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    return m


def enamel(element):
    """Glossy enamel over an engraved guilloche: a fine sunburst crossed by rings, richer
    in colour toward the rim. Works at any size (it uses the object's own bounds)."""
    m, nt = _mat(f"Icon Enamel {element}")
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    col = srgb(ELEMENT_COLORS[element])
    deep = tuple(v * 0.45 for v in col)
    L = nt.links
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ctr = nt.nodes.new("ShaderNodeVectorMath")       # bounds 0..1 -> -1..1 about the centre
    ctr.operation = "MULTIPLY_ADD"
    ctr.inputs[1].default_value = (2, 2, 0)
    ctr.inputs[2].default_value = (-1, -1, 0)
    L.new(tc.outputs["Generated"], ctr.inputs[0])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    L.new(ctr.outputs["Vector"], ln.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    L.new(ctr.outputs["Vector"], sep.inputs["Vector"])
    ang = nt.nodes.new("ShaderNodeMath")
    ang.operation = "ARCTAN2"
    L.new(sep.outputs["Y"], ang.inputs[0])
    L.new(sep.outputs["X"], ang.inputs[1])
    rays = nt.nodes.new("ShaderNodeMath")            # 72 fine rays
    rays.operation = "MULTIPLY"
    rays.inputs[1].default_value = 36.0
    L.new(ang.outputs["Value"], rays.inputs[0])
    wob = nt.nodes.new("ShaderNodeMath")             # rays that wave as they go out
    wob.operation = "MULTIPLY_ADD"
    wob.inputs[1].default_value = 9.0
    L.new(ln.outputs["Value"], wob.inputs[0])
    L.new(rays.outputs["Value"], wob.inputs[2])
    sray = nt.nodes.new("ShaderNodeMath")
    sray.operation = "SINE"
    L.new(wob.outputs["Value"], sray.inputs[0])
    rings = nt.nodes.new("ShaderNodeMath")
    rings.operation = "MULTIPLY"
    rings.inputs[1].default_value = 70.0
    L.new(ln.outputs["Value"], rings.inputs[0])
    sring = nt.nodes.new("ShaderNodeMath")
    sring.operation = "SINE"
    L.new(rings.outputs["Value"], sring.inputs[0])
    pat = nt.nodes.new("ShaderNodeMath")
    pat.operation = "MULTIPLY_ADD"
    pat.inputs[1].default_value = 0.35
    L.new(sring.outputs["Value"], pat.inputs[0])
    L.new(sray.outputs["Value"], pat.inputs[2])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*col, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (*deep, 1)
    L.new(ln.outputs["Value"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.25
    bs.inputs["Coat Weight"].default_value = 0.55
    bs.inputs["Coat Roughness"].default_value = 0.08
    bs.inputs["Coat IOR"].default_value = 1.55
    L.new(ramp.outputs["Color"], bs.inputs["Emission Color"])
    bs.inputs["Emission Strength"].default_value = 0.18
    return m


def gilt_satin():
    m, nt = _mat("Icon Gilt Satin")
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.85, 0.52, 0.16, 1)
    bs.inputs["Metallic"].default_value = 1.0
    bs.inputs["Roughness"].default_value = 0.34
    return m


def crystal(element):
    """Glowing crystal: clear and refractive, lit from within in the element's colour."""
    m, nt = _mat(f"Icon Crystal {element}")
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    col = srgb(ELEMENT_COLORS[element])
    bs.inputs["Base Color"].default_value = (*col, 1)
    bs.inputs["Roughness"].default_value = 0.05
    bs.inputs["Transmission Weight"].default_value = 0.75
    bs.inputs["IOR"].default_value = 1.6
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    glow = nt.nodes.new("ShaderNodeMath")       # brighter at the facet edges, like light caught inside
    glow.operation = "MULTIPLY_ADD"
    glow.inputs[1].default_value = 3.0
    glow.inputs[2].default_value = 0.8
    nt.links.new(lw.outputs["Facing"], glow.inputs[0])
    bs.inputs["Emission Color"].default_value = (*col, 1)
    nt.links.new(glow.outputs["Value"], bs.inputs["Emission Strength"])
    m.surface_render_method = "BLENDED" if hasattr(m, "surface_render_method") else None
    return m


# ---------------------------------------------------------------- shapes
GLYPHS = json.load(open(os.path.join(HERE, "glyphs.json"), encoding="utf-8"))


def _inside(pt, poly):
    x, y, inside = pt.x, pt.y, False
    for i in range(len(poly)):
        a, b = poly[i], poly[i - 1]
        if (a.y > y) != (b.y > y) and x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x:
            inside = not inside
    return inside


def _outlines_with_holes(polys):
    """Group polygons as (outline, [holes]): a polygon inside an odd number of others is a hole."""
    depth = [sum(_inside(p[0], q) for q in polys if q is not p) for p in polys]
    groups = []
    for i, p in enumerate(polys):
        if depth[i] % 2 == 0:
            holes = [q for j, q in enumerate(polys) if depth[j] == depth[i] + 1 and _inside(q[0], p)]
            groups.append((p, holes))
    return groups


def glyph_object(coll, name, element, size, depth, bevel, mat, face_mat=None, step=0.0, inset=0.0):
    """The app's glyph as a solid mesh: the outline (with its holes) filled, extruded by
    `depth`; then its top face inset by `inset` and raised by `step` (in `face_mat`), so it
    reads as a stepped, chased piece of metal. Edges are softly bevelled."""
    from mathutils.geometry import tessellate_polygon
    polys = [[Vector((x * size, y * size, 0.0)) for x, y in poly] for poly in GLYPHS[element]]
    bm = bmesh.new()
    # fill each outline with only the holes inside it (one outline at a time keeps the
    # triangulation clean: separate pieces never get bridged together)
    for outer, holes in _outlines_with_holes(polys):
        group = [outer] + holes
        flat = [v for poly in group for v in poly]
        verts = [bm.verts.new(v) for v in flat]
        for a, b, c in tessellate_polygon(group):
            try:
                bm.faces.new((verts[a], verts[b], verts[c]))
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=size * 1e-4)
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    base = list(bm.faces)
    ext = bmesh.ops.extrude_face_region(bm, geom=base)
    top = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.translate(bm, vec=(0, 0, depth), verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)])
    for f in base:  # the bottom faces look down
        f.normal_flip()
    if step and inset:
        ins = bmesh.ops.inset_region(bm, faces=top, thickness=inset, depth=0.0, use_even_offset=True)
        ext2 = bmesh.ops.extrude_face_region(bm, geom=top)
        bmesh.ops.translate(bm, vec=(0, 0, step),
                            verts=[g for g in ext2["geom"] if isinstance(g, bmesh.types.BMVert)])
        for f in [g for g in ext2["geom"] if isinstance(g, bmesh.types.BMFace)]:
            f.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    me.materials.append(mat)
    me.materials.append(face_mat or mat)
    coll.objects.link(ob)
    if bevel:
        m = ob.modifiers.new("Bevel", "BEVEL")
        m.width, m.segments, m.limit_method, m.angle_limit = bevel, 4, "ANGLE", math.radians(40)
        m.profile = 0.6
        m.harden_normals = True
    return ob


def cylinder(name, r, h, seg=96, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    return me


def add(coll, name, me, mat, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, seg=3):
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.rotation_euler = rot
    me.materials.append(mat)
    coll.objects.link(ob)
    if bevel:
        m = ob.modifiers.new("Bevel", "BEVEL")
        m.width, m.segments, m.limit_method = bevel, seg, "ANGLE"
        m.harden_normals = True
    return ob


def medallion(coll, element, radius=1.0, loc=(0, 0, 0), rot=(math.radians(90), 0, 0), prefix="Medallion"):
    """Steel rim, enamel field, raised glyph. Faces +Z before `rot` is applied."""
    parent = bpy.data.objects.new(f"{prefix} {element}", None)
    parent.location = loc
    parent.rotation_euler = rot
    coll.objects.link(parent)
    rim_me = bpy.data.meshes.new("rim")
    bm = bmesh.new()  # a ring: a lathe of a rounded profile
    prof = [(0.80, 0.02), (1.0, 0.0), (1.0, 0.16), (0.94, 0.22), (0.86, 0.22), (0.80, 0.16)]
    seg = 128
    rings = [[bm.verts.new((r * radius * math.cos(2 * math.pi * k / seg), r * radius * math.sin(2 * math.pi * k / seg),
                            z * radius)) for r, z in prof] for k in range(seg)]
    for k in range(seg):
        a, b = rings[k], rings[(k + 1) % seg]
        for i in range(len(prof)):
            j = (i + 1) % len(prof)
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.to_mesh(rim_me)
    bm.free()
    for f in rim_me.polygons:
        f.use_smooth = True
    rim = add(coll, f"{prefix} {element} Rim", rim_me, steel(False))
    rim.parent = parent
    field = add(coll, f"{prefix} {element} Enamel", cylinder("field", radius * 0.82, radius * 0.1),
                enamel(element), loc=(0, 0, radius * 0.06))
    field.parent = parent
    # the portal's five-arm swirl, moulded into the enamel as a low rounded ridge
    for arm in range(5):
        cu = bpy.data.curves.new(f"{prefix} swirl{arm}", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = radius * 0.03
        cu.bevel_resolution = 4
        sp = cu.splines.new("POLY")
        n = 90
        sp.points.add(n - 1)
        for k in range(n):
            t = k / (n - 1)
            r = radius * 0.78 * (0.04 + 0.92 * t)
            a = 2 * math.pi * arm / 5 + 3.4 * t + 0.25 * math.sin(t * 9 + arm)
            sp.points[k].co = (r * math.cos(a), r * math.sin(a), 0, 1)
            sp.points[k].radius = 0.3 + 0.7 * math.sin(math.pi * min(1.0, t * 1.1)) ** 0.6
        sw = bpy.data.objects.new(f"{prefix} {element} Swirl {arm + 1}", cu)
        sw.location = (0, 0, radius * 0.11)
        sw.scale = (1, 1, 0.4)
        sw.parent = parent
        cu.materials.append(enamel(element))
        coll.objects.link(sw)
    # the emblem: one piece of polished silver, softly rounded, no stepped edge
    g = glyph_object(coll, f"{prefix} {element} Glyph", element, radius * 0.56, radius * 0.07, radius * 0.02,
                     silver())
    g.location = (0, 0, radius * 0.11)
    g.parent = parent
    return parent


def silver():
    m, nt = _mat("Icon Silver")
    if nt is None:
        return m
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.95, 0.96, 0.98, 1)
    bs.inputs["Metallic"].default_value = 1.0
    bs.inputs["Roughness"].default_value = 0.14
    # shade it as if gently domed, so the light rolls across the face instead of sitting flat
    L = nt.links
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ctr = nt.nodes.new("ShaderNodeVectorMath")
    ctr.operation = "MULTIPLY_ADD"
    ctr.inputs[1].default_value = (0.7, 0.7, 0.0)
    ctr.inputs[2].default_value = (-0.35, -0.35, 0.0)
    L.new(tc.outputs["Generated"], ctr.inputs[0])
    to_world = nt.nodes.new("ShaderNodeVectorTransform")
    to_world.vector_type = "VECTOR"
    to_world.convert_from = "OBJECT"
    to_world.convert_to = "WORLD"
    L.new(ctr.outputs["Vector"], to_world.inputs["Vector"])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    add_n = nt.nodes.new("ShaderNodeVectorMath")
    add_n.operation = "ADD"
    L.new(geo.outputs["Normal"], add_n.inputs[0])
    L.new(to_world.outputs["Vector"], add_n.inputs[1])
    nrm = nt.nodes.new("ShaderNodeVectorMath")
    nrm.operation = "NORMALIZE"
    L.new(add_n.outputs["Vector"], nrm.inputs[0])
    L.new(nrm.outputs["Vector"], bs.inputs["Normal"])
    return m


def studs(name, n, ring_r, r, z, flat=1.0, phase=0.0, seg=12, skip_every=0):
    """n small domes evenly round a circle, as one mesh."""
    bm = bmesh.new()
    for k in range(n):
        if skip_every and k % skip_every == 1:
            continue
        a = phase + 2 * math.pi * k / n
        m = Matrix.Translation((ring_r * math.cos(a), ring_r * math.sin(a), z)) @ Matrix.Diagonal((1, 1, flat, 1))
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(6, seg // 2), radius=r, matrix=m)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    return me


def crystal_mesh(name, r, h, tip, sides=6, seed=0, lean=0.0):
    """A crystal shard: a slightly irregular prism with a faceted point."""
    rnd = random.Random(seed)
    bm = bmesh.new()
    bot, top = [], []
    for k in range(sides):
        a = 2 * math.pi * k / sides + rnd.uniform(-0.12, 0.12)
        rr = r * rnd.uniform(0.85, 1.1)
        bot.append(bm.verts.new((rr * math.cos(a) * 0.9, rr * math.sin(a) * 0.9, 0)))
        top.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), h)))
    apex = bm.verts.new((rnd.uniform(-0.15, 0.15) * r, rnd.uniform(-0.15, 0.15) * r, h + tip))
    for k in range(sides):
        j = (k + 1) % sides
        bm.faces.new((bot[k], bot[j], top[j], top[k]))
        bm.faces.new((top[k], top[j], apex))
    bm.faces.new(list(reversed(bot)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if lean:
        bmesh.ops.transform(bm, matrix=Matrix.Shear("XZ", 4, (lean, 0)), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def cluster(coll, parent, element, seed, scale=1.0, count=4, height=1.0):
    """A few crystal shards growing out of a point, the tallest in the middle."""
    rnd = random.Random(seed)
    mat = crystal(element)
    for k in range(count):
        main = k == 0
        r = (0.26 if main else rnd.uniform(0.12, 0.19)) * scale
        h = (1.0 if main else rnd.uniform(0.35, 0.7)) * height * scale
        me = crystal_mesh(f"shard{seed}_{k}", r, h, r * 1.6, seed=seed * 13 + k)
        a = rnd.uniform(0, 2 * math.pi)
        tilt = 0.0 if main else rnd.uniform(0.35, 0.7)
        off = 0.0 if main else rnd.uniform(0.12, 0.22) * scale
        ob = add(coll, f"Shard {k}", me, mat, loc=(off * math.cos(a), off * math.sin(a), 0),
                 rot=(tilt * math.sin(a) * -1, tilt * math.cos(a), rnd.uniform(0, 6.3)))
        ob.parent = parent


def lathe(name, prof, seg=96):
    bm = bmesh.new()
    rings = [[bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z))
              for r, z in prof] for k in range(seg)]
    for k in range(seg):
        a, b = rings[k], rings[(k + 1) % seg]
        for i in range(len(prof) - 1):
            if prof[i][0] == 0 and prof[i + 1][0] == 0:
                continue
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    return me


def figure(coll, element, kind, seed):
    """A figure stand-in: stone base with the element medallion, and a crystal piece
    shaped by the figure's kind."""
    root = bpy.data.objects.new(f"Figure {element} {kind}", None)
    coll.objects.link(root)
    big = {"Giant": 1.25, "Mini": 0.7}.get(kind, 1.0)
    br = 1.0 * big
    # the base: a stone drum with a bevelled steel band at its top
    base = add(coll, "Base", lathe("base", [(0, 0), (br, 0), (br * 1.02, 0.05), (br * 1.02, 0.36), (br * 0.97, 0.36),
                                            (0, 0.36)]), stone(), bevel=0.0)
    base.parent = root
    band = add(coll, "Band", lathe("band", [(br * 0.93, 0.355), (br * 1.0, 0.355), (br * 1.0, 0.40),
                                            (br * 0.95, 0.43), (br * 0.93, 0.43), (br * 0.93, 0.355)]),
               steel(False))
    band.parent = root
    medallion(coll, element, radius=0.24 * big, loc=(0, -br * 1.04, 0.19), prefix=f"Base {kind}").parent = root
    top = bpy.data.objects.new("Top", None)
    top.location = (0, 0, 0.43)
    top.parent = root
    coll.objects.link(top)
    rnd = random.Random(seed)
    cmat = crystal(element)
    if kind in ("Skylander", "Giant", "Mini"):
        cluster(coll, top, element, seed, scale=big, count={"Giant": 5, "Mini": 3}.get(kind, 4),
                height=1.35 if kind == "Giant" else 1.15)
    elif kind == "Swapper":  # one crystal, split across the middle, the halves turned apart
        lo = add(coll, "Lower", crystal_mesh("lo", 0.3, 0.55, 0.0, seed=seed), cmat)
        hi = add(coll, "Upper", crystal_mesh("hi", 0.3, 0.45, 0.5, seed=seed + 1), cmat,
                 loc=(0, 0, 0.66), rot=(0, 0, math.radians(30)))
        lo.parent = hi.parent = top
    elif kind == "Trap":  # a cut gem held in steel claws
        gem = add(coll, "Gem", lathe("gem", [(0, 0.0), (0.42, 0.42), (0.36, 0.56), (0.18, 0.62), (0, 0.62)], seg=10),
                  cmat, loc=(0, 0, 0.12))
        gem.parent = top
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            claw = add(coll, f"Claw {k}", crystal_mesh(f"claw{k}", 0.05, 0.5, 0.12, sides=4, seed=k), steel(True),
                       loc=(0.38 * math.cos(a), 0.38 * math.sin(a), 0.0),
                       rot=(-0.35 * math.sin(a), 0.35 * math.cos(a) * -1 * -1, 0))
            claw.parent = top
    elif kind == "TrapMaster":  # a crystal cluster ringed by steel points, like the portal's
        cluster(coll, top, element, seed, count=4, height=1.1)
        for k in range(6):
            a = k * math.pi / 3
            sp = add(coll, f"Point {k}", crystal_mesh(f"pt{k}", 0.07, 0.18, 0.22, sides=4, seed=k), steel(True),
                     loc=(0.55 * math.cos(a), 0.55 * math.sin(a), 0))
            sp.parent = top
    elif kind == "Vehicle":  # a crystal heart inside an upright steel wheel
        ring = add(coll, "Wheel", lathe("wheel", [(0.5, -0.07), (0.62, -0.07), (0.66, 0.0), (0.62, 0.07), (0.5, 0.07),
                                                  (0.5, -0.07)]), steel(False),
                   loc=(0, 0, 0.68), rot=(math.radians(90), 0, 0))
        ring.parent = top
        core = add(coll, "Core", lathe("core", [(0, -0.3), (0.3, 0), (0, 0.3)], seg=8), cmat, loc=(0, 0, 0.68))
        core.parent = top
        for k in range(6):  # spokes
            a = k * math.pi / 3
            sp = add(coll, f"Spoke {k}", cylinder(f"spoke{k}", 0.025, 0.24, 12), steel(True),
                     loc=(0.38 * math.cos(a), 0, 0.68 + 0.38 * math.sin(a)), rot=(0, math.pi / 2 - a, 0))
            sp.parent = top
    elif kind == "Item":  # an orb on a short steel stand
        stand = add(coll, "Stand", lathe("stand", [(0, 0), (0.3, 0), (0.12, 0.12), (0.1, 0.3), (0.2, 0.38), (0, 0.38)]),
                    steel(False))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=0.36)
        me = bpy.data.meshes.new("orb")
        bm.to_mesh(me)
        bm.free()
        for f in me.polygons:
            f.use_smooth = True
        orb = add(coll, "Orb", me, cmat, loc=(0, 0, 0.72))
        stand.parent = orb.parent = top
    else:  # Trophy: a steel cup holding a crystal
        cup = add(coll, "Cup", lathe("cup", [(0, 0), (0.32, 0), (0.1, 0.1), (0.08, 0.38), (0.42, 0.62), (0.45, 0.7),
                                             (0.38, 0.66), (0, 0.5)]), steel(True))
        cup.parent = top
        cluster(coll, top, element, seed, scale=0.6, count=3, height=1.0)
        for ob in [o for o in coll.objects if o.parent == top and o.name.startswith("Shard")]:
            ob.location.z += 0.55
    return root


# ---------------------------------------------------------------- scene, lights, render
def fresh_scene():
    old = bpy.data.scenes.get(SCENE)
    if old is not None:
        for ob in list(old.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.scenes.remove(old)
    for store in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.worlds,
                  bpy.data.materials):
        for d in list(store):
            if d.users == 0:
                store.remove(d)
    sc = bpy.data.scenes.new(SCENE)
    if bpy.context.window:  # (none when rendering from the command line)
        bpy.context.window.scene = sc
    w = bpy.data.worlds.new("Icon Studio")
    sc.world = w
    # a neutral studio: bright overhead, falling to a soft grey below, so metals reflect clean light
    nt = w.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.22, 0.22, 0.24, 1)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs["From Min"].default_value = -1.0
    nt.links.new(sep.outputs["Z"], rng.inputs["Value"])
    nt.links.new(rng.outputs["Result"], ramp.inputs["Fac"])
    bg = nt.nodes["Background"]
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    night = globals().get("NIGHT_ICONS", False)   # moonlit: dim, cool light; the crystals still glow
    if night:
        ramp.color_ramp.elements[0].color = (0.004, 0.006, 0.014, 1)
        ramp.color_ramp.elements[1].color = (0.06, 0.08, 0.16, 1)
    for name, energy, loc, size in (("Key", 900, (-3.0, -4.0, 5.0), 3.0), ("Fill", 250, (4.5, -3.0, 2.0), 4.0),
                                    ("Rim", 700, (1.5, 4.5, 4.0), 2.0),
                                    ("Softbox", 900, (-1.5, -7.0, 3.5), 6.0)):  # for the metal to mirror
        li = bpy.data.lights.new(name, "AREA")
        li.energy = energy * (0.16 if night else 1.0)
        if night:
            li.color = (0.62, 0.72, 1.0)
        li.size = size
        lo = bpy.data.objects.new(name, li)
        lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 0.6)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(lo)
    cam = bpy.data.cameras.new("Icon Camera")
    cam.type = "ORTHO"
    co = bpy.data.objects.new("Icon Camera", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.film_transparent = True
    r.resolution_x = r.resolution_y = 512
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"   # keeps gold gold and enamel vivid
    sc.view_settings.look = "Medium High Contrast"
    sc.eevee.use_raytracing = True
    sc.eevee.taa_render_samples = 64
    return sc


def aim(sc, target, distance, elev_deg, ortho_scale):
    co = sc.camera
    e = math.radians(elev_deg)
    co.location = Vector(target) + Vector((0, -distance * math.cos(e), distance * math.sin(e)))
    co.rotation_euler = (Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
    co.data.ortho_scale = ortho_scale


def only(sc, root):
    """Show just this object tree in renders."""
    keep = set()

    def walk(o):
        keep.add(o.name)
        for c in o.children:
            walk(c)
    walk(root)
    for o in sc.objects:
        if o.type in ("MESH", "CURVE", "EMPTY"):
            o.hide_render = o.name not in keep


def build(sc):
    coll = bpy.data.collections.new("Icons")
    sc.collection.children.link(coll)
    meds, figs = {}, {}
    for i, el in enumerate(ELEMENTS):
        meds[el] = medallion(coll, el, 1.0, loc=(i * 3.0, 40, 0))
    if globals().get("ONLY_MEDALLIONS"):  # quick test renders
        return meds, figs
    for i, kind in enumerate(KINDS):
        for j, el in enumerate(ELEMENTS):
            f = figure(coll, el, kind, seed=i * 31 + j)
            f.location = (j * 3.5, -10 - i * 4.0, 0)
            figs[(el, kind)] = f
    return meds, figs


def render_set(sc, meds, figs, out_dir, elements=None, kinds=None):
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for el in elements or ELEMENTS:
        m = meds[el]
        only(sc, m)
        aim(sc, m.location, 10, 0, 2.3)
        sc.render.filepath = os.path.join(out_dir, f"element-{el.lower()}.png")
        bpy.ops.render.render(write_still=True, scene=sc.name)
        written.append(sc.render.filepath)
    for kind in KINDS if kinds is None else kinds:
        for el in elements or ELEMENTS:
            f = figs[(el, kind)]
            only(sc, f)
            aim(sc, f.location + Vector((0, 0, 0.95)), 12, 18, 2.9 if kind != "Giant" else 3.4)
            sc.render.filepath = os.path.join(out_dir, f"figure-{kind.lower()}-{el.lower()}.png")
            bpy.ops.render.render(write_still=True, scene=sc.name)
            written.append(sc.render.filepath)
    return written


def main():
    sc = fresh_scene()
    meds, figs = build(sc)
    return sc, meds, figs


if __name__ == "__main__":
    main()
