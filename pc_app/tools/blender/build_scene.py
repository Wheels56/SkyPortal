"""Build the SkyPortal stage in Blender: the portal on a floating island in the sky.

- the main island: a grassy top with an overhanging turf edge, a band of earth, and a
  layered rock underside that tapers to hanging spires, with roots trailing below;
- smaller islands spread into the distance, softened by haze;
- a sea of clouds far below and a few drifting clouds at island height;
- a physical sky with one sun, which also lights everything.

The portal itself comes from build_portal.py (same folder). Everything is generated:
the only images are the CC0 photographs in skyportal/ui/photos/. Builds into the scene
"SkyPortal Scene" and never touches other scenes.
"""
import math
import os
import random

import bmesh
import bpy
from mathutils import Vector, noise

try:
    PROJECT  # noqa: B018
except NameError:
    PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(PROJECT, "tools", "blender")
PHOTOS = os.path.join(PROJECT, "skyportal", "ui", "photos")

SCENE = "SkyPortal Scene"
GEAR_AT = (-6.6, 0.0, 0.0)        # the small portal's island: level with the main one, beside it
GEAR_SCALE = 0.6                  # the small portal against the main one
GEAR_TURN = math.atan2(6.6, 8.4)   # turned to face the stage camera (at 0, -8.4)
SUN_ELEV, SUN_AZIM = math.radians(33), math.radians(-128)   # low afternoon sun from the left, behind us

# the portal builder, loaded as a module-like namespace
P = {"PROJECT": PROJECT, "__name__": "build_portal"}
exec(open(os.path.join(HERE, "build_portal.py"), encoding="utf-8").read(), P)


# ---------------------------------------------------------------- materials
def _tex(nt, name, scale, proj="BOX"):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(os.path.join(PHOTOS, name), check_existing=True)
    img.projection = proj
    img.projection_blend = 0.4
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], img.inputs["Vector"])
    return img, tc


def _mix(nt, a, b, fac, mode="MIX"):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = mode
    if isinstance(fac, float):
        m.inputs["Factor"].default_value = fac
    else:
        nt.links.new(fac, m.inputs["Factor"])
    for sock, v in (("A", a), ("B", b)):
        if isinstance(v, tuple):
            m.inputs[sock].default_value = (*v, 1)
        else:
            nt.links.new(v, m.inputs[sock])
    return m.outputs["Result"]


def _bsdf(name, haze_k=None, haze=None, haze_strength=1.0):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(_haze(nt, bs.outputs["BSDF"], haze_k or HAZE_K, haze or HAZE, haze_strength), out.inputs["Surface"])
    return m, nt, bs


HAZE = (1.0, 1.0, 1.0)   # the haze is the sky itself; this only tints it
HAZE_K = 0.0032
HORIZON = 1.0  # per metre: far islands fade into the sky's blue


NIGHT = globals().get("NIGHT", False)   # set before running for the night version


def night_sky_group():
    """A night sky: deep blue at the zenith, a faint glow at the horizon, and stars."""
    ng = bpy.data.node_groups.get("Night Sky")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("Night Sky", "ShaderNodeTree")
    ng.interface.new_socket("Vector", in_out="INPUT", socket_type="NodeSocketVector")
    ng.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    N, L = ng.nodes, ng.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    nrm = N.new("ShaderNodeVectorMath")
    nrm.operation = "NORMALIZE"
    L.new(gi.outputs[0], nrm.inputs[0])
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(nrm.outputs["Vector"], sep.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.055, 0.07, 0.14, 1)      # horizon glow
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.006, 0.009, 0.028, 1)    # zenith
    L.new(sep.outputs["Z"], ramp.inputs["Fac"])
    vor = N.new("ShaderNodeTexVoronoi")                               # stars: tiny bright points
    vor.inputs["Scale"].default_value = 220
    vor.inputs["Randomness"].default_value = 1.0
    L.new(nrm.outputs["Vector"], vor.inputs["Vector"])
    star = N.new("ShaderNodeMapRange")
    star.inputs["From Min"].default_value = 0.06
    star.inputs["From Max"].default_value = 0.0
    star.inputs["To Max"].default_value = 3.0
    L.new(vor.outputs["Distance"], star.inputs["Value"])
    few = N.new("ShaderNodeMath")                                     # only some cells get a star
    few.operation = "GREATER_THAN"
    few.inputs[1].default_value = 0.72
    L.new(vor.outputs["Color"], few.inputs[0])
    up = N.new("ShaderNodeMath")                                      # none below the horizon
    up.operation = "GREATER_THAN"
    up.inputs[1].default_value = 0.02
    L.new(sep.outputs["Z"], up.inputs[0])
    m1 = N.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    L.new(star.outputs["Result"], m1.inputs[0])
    L.new(few.outputs["Value"], m1.inputs[1])
    m2 = N.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    L.new(m1.outputs["Value"], m2.inputs[0])
    L.new(up.outputs["Value"], m2.inputs[1])
    add = N.new("ShaderNodeMix")
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    L.new(m2.outputs["Value"], add.inputs["Factor"])
    L.new(ramp.outputs["Color"], add.inputs["A"])
    add.inputs["B"].default_value = (0.8, 0.85, 1.0, 1)
    L.new(add.outputs["Result"], go.inputs[0])
    return ng


def sky_node(nt, sun_disc=False):
    """The sky, as one node: the same in the world and in every material's haze."""
    if NIGHT:
        g = nt.nodes.new("ShaderNodeGroup")
        g.node_tree = night_sky_group()
        return g
    s = nt.nodes.new("ShaderNodeTexSky")
    s.sky_type = "MULTIPLE_SCATTERING"
    s.sun_elevation = SUN_ELEV
    s.sun_rotation = SUN_AZIM
    s.altitude = 4000
    s.air_density = 1.0
    s.aerosol_density = 0.15
    s.ground_albedo = 1.0
    s.sun_disc = sun_disc
    return s


SKY_STRENGTH = 1.0 if NIGHT else 0.12


def _haze(nt, shader, haze_k, haze, strength):
    """Aerial perspective: with distance from the camera, blend the surface toward the very sky
    behind it (looked up in the view direction, never below the horizon), so far things melt
    into the sky instead of into a flat colour."""
    cam = nt.nodes.new("ShaderNodeCameraData")
    k = nt.nodes.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    k.inputs[1].default_value = -haze_k
    nt.links.new(cam.outputs["View Distance"], k.inputs[0])
    ex = nt.nodes.new("ShaderNodeMath")
    ex.operation = "EXPONENT"
    nt.links.new(k.outputs["Value"], ex.inputs[0])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(ex.outputs["Value"], inv.inputs[1])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    flip = nt.nodes.new("ShaderNodeVectorMath")
    flip.operation = "SCALE"
    flip.inputs["Scale"].default_value = -1.0
    nt.links.new(geo.outputs["Incoming"], flip.inputs[0])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(flip.outputs["Vector"], sep.inputs["Vector"])
    up = nt.nodes.new("ShaderNodeMath")
    up.operation = "MAXIMUM"
    up.inputs[1].default_value = 0.015
    nt.links.new(sep.outputs["Z"], up.inputs[0])
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Y"], comb.inputs["Y"])
    nt.links.new(up.outputs["Value"], comb.inputs["Z"])
    nrm = nt.nodes.new("ShaderNodeVectorMath")
    nrm.operation = "NORMALIZE"
    nt.links.new(comb.outputs["Vector"], nrm.inputs[0])
    sk = sky_node(nt)
    nt.links.new(nrm.outputs["Vector"], sk.inputs["Vector"])
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs["Factor"].default_value = 1.0
    nt.links.new(sk.outputs["Color"], tint.inputs["A"])
    tint.inputs["B"].default_value = (*haze, 1)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(tint.outputs["Result"], em.inputs["Color"])
    em.inputs["Strength"].default_value = SKY_STRENGTH * strength
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(inv.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(shader, mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    return mix.outputs["Shader"]


def rock_material():
    """Layered cliff rock: the rock photo, warm grey, banded in strata, darker toward the tip."""
    m, nt, bs = _bsdf("Island Rock")
    img, tc = _tex(nt, "rock_dark.jpg", 0.55)
    base = _mix(nt, (0.15, 0.12, 0.10), img.outputs["Color"], 0.85, "OVERLAY")
    # strata: a stretched wave on height
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 0.9
    wave.inputs["Distortion"].default_value = 6.0
    wave.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    band = nt.nodes.new("ShaderNodeMapRange")
    band.inputs["To Min"].default_value = 0.0
    band.inputs["To Max"].default_value = 0.35
    nt.links.new(wave.outputs["Fac"], band.inputs["Value"])
    col = _mix(nt, base, (0.26, 0.19, 0.13), band.outputs["Result"])
    # depth: lit tan near the top, cool and dark toward the hanging tip
    dep = nt.nodes.new("ShaderNodeMapRange")
    dep.inputs["From Min"].default_value = 0.0
    dep.inputs["From Max"].default_value = -4.0
    nt.links.new(sep.outputs["Z"], dep.inputs["Value"])
    col = _mix(nt, col, (0.08, 0.08, 0.10), dep.outputs["Result"], "MULTIPLY")
    nt.links.new(col, bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.92
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.05
    nt.links.new(img.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    return m


def soil_material():
    m, nt, bs = _bsdf("Island Earth")
    img, _ = _tex(nt, "soil.jpg", 2.2)
    nt.links.new(_mix(nt, (0.10, 0.065, 0.04), img.outputs["Color"], 0.8, "OVERLAY"), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.95
    return m


def grass_material(name="Island Grass", tint=(0.045, 0.15, 0.03)):
    """Turf: the grass photo, with broad patches of lighter and darker green so it never tiles."""
    m, nt, bs = _bsdf(name)
    img, tc = _tex(nt, "grass.jpg", 1.4, "FLAT")
    patch = nt.nodes.new("ShaderNodeTexNoise")
    patch.inputs["Scale"].default_value = 0.6
    patch.inputs["Detail"].default_value = 3
    nt.links.new(tc.outputs["Object"], patch.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (tint[0] * 0.55, tint[1] * 0.6, tint[2] * 0.5, 1)
    ramp.color_ramp.elements[1].color = (tint[0] * 2.2, tint[1] * 1.5, tint[2] * 0.8, 1)
    nt.links.new(patch.outputs["Fac"], ramp.inputs["Fac"])
    col = _mix(nt, ramp.outputs["Color"], img.outputs["Color"], 0.9, "OVERLAY")
    nt.links.new(col, bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.9
    bs.inputs["Sheen Weight"].default_value = 0.15
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.5
    nt.links.new(img.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    return m


def foliage_material():
    m, nt, bs = _bsdf("Island Foliage")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 6
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.012, 0.035, 0.01, 1)
    ramp.color_ramp.elements[1].color = (0.06, 0.15, 0.03, 1)
    nt.links.new(n.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.8
    bs.inputs["Subsurface Weight"].default_value = 0.15
    bs.inputs["Sheen Weight"].default_value = 0.2
    leaf = nt.nodes.new("ShaderNodeTexVoronoi")
    leaf.inputs["Scale"].default_value = 40
    lb = nt.nodes.new("ShaderNodeBump")
    lb.inputs["Strength"].default_value = 0.8
    nt.links.new(leaf.outputs["Distance"], lb.inputs["Height"])
    nt.links.new(lb.outputs["Normal"], bs.inputs["Normal"])
    return m


def root_material():
    m, nt, bs = _bsdf("Island Roots")
    bs.inputs["Base Color"].default_value = (0.09, 0.06, 0.04, 1)
    bs.inputs["Roughness"].default_value = 0.9
    return m


def cloud_material(name, density=1.2, scale=1.4, falloff=True):
    """Soft volumetric cloud: noise-shaped density, fading out toward the object's edges."""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1, 1, 1, 1)
    vol.inputs["Anisotropy"].default_value = 0.35
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 6
    nz.inputs["Roughness"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    shape = nt.nodes.new("ShaderNodeMapRange")
    shape.inputs["From Min"].default_value = 0.48
    shape.inputs["From Max"].default_value = 0.68
    nt.links.new(nz.outputs["Fac"], shape.inputs["Value"])
    dens = shape.outputs["Result"]
    if falloff:  # fade out toward the edge of the (unit) object
        ln = nt.nodes.new("ShaderNodeVectorMath")
        ln.operation = "LENGTH"
        nt.links.new(tc.outputs["Object"], ln.inputs[0])
        edge = nt.nodes.new("ShaderNodeMapRange")
        edge.inputs["From Min"].default_value = 1.0
        edge.inputs["From Max"].default_value = 0.35
        nt.links.new(ln.outputs["Value"], edge.inputs["Value"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(dens, mul.inputs[0])
        nt.links.new(edge.outputs["Result"], mul.inputs[1])
        dens = mul.outputs["Value"]
    k = nt.nodes.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    k.inputs[1].default_value = density
    nt.links.new(dens, k.inputs[0])
    nt.links.new(k.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return m


def cloud_sea_material():
    """The sea of clouds: a thick layer, dense at the bottom, wispy at the top."""
    m = bpy.data.materials.new("Cloud Sea")
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Anisotropy"].default_value = 0.4
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 3.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 8
    nz.inputs["Roughness"].default_value = 0.62
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    top = nt.nodes.new("ShaderNodeMapRange")   # z in the unit cube: -1 bottom .. 1 top
    top.inputs["From Min"].default_value = 1.0
    top.inputs["From Max"].default_value = -0.2
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "MULTIPLY"
    nt.links.new(nz.outputs["Fac"], add.inputs[0])
    nt.links.new(top.outputs["Result"], add.inputs[1])
    shape = nt.nodes.new("ShaderNodeMapRange")
    shape.inputs["From Min"].default_value = 0.3
    shape.inputs["From Max"].default_value = 0.55
    shape.inputs["To Max"].default_value = 0.6
    nt.links.new(add.outputs["Value"], shape.inputs["Value"])
    nt.links.new(shape.outputs["Result"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return m


# ---------------------------------------------------------------- islands
def island_mesh(name, seed, R, depth, flat=0.0, lobes=0.12, bumps=0.12):
    """A floating island: turf top, a lip of earth, and a layered rock underside that tapers
    (unevenly) to a point. `flat` keeps a level area of that radius on top (for the portal).
    Material slots: 0 grass, 1 earth, 2 rock."""
    rnd = random.Random(seed)
    off = Vector((rnd.uniform(-50, 50), rnd.uniform(-50, 50), rnd.uniform(-50, 50)))
    seg = 128
    ph = rnd.uniform(0, 6.3)

    def edge(t):
        c, s = math.cos(t), math.sin(t)
        e = 1 + lobes * noise.fractal(Vector((c * 1.2, s * 1.2, 0)) + off, 0.8, 2.0, 4)
        e += 0.07 * math.sin(3 * t + ph) + 0.04 * math.sin(5 * t + 2 * ph)
        return R * e

    edges = [edge(2 * math.pi * i / seg) for i in range(seg)]
    tip = Vector((rnd.uniform(-0.25, 0.25) * R, rnd.uniform(-0.25, 0.25) * R, -depth))
    bm = bmesh.new()
    rings, mats = [], []
    # the turf top, from the middle out
    NT = 12
    for j in range(1, NT + 1):
        f = j / NT
        ring = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            r = edges[i] * f
            x, y = r * math.cos(t), r * math.sin(t)
            bumpy = max(0.0, (r - flat) / max(0.01, R - flat)) if flat else 1.0
            z = bumps * R * bumpy * noise.fractal(Vector((x * 0.5, y * 0.5, 3.0)) + off, 0.8, 2.0, 3)
            z -= 0.05 * R * f ** 4                   # the turf rolls over at its edge
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)
        mats.append(0)
    # the overhanging turf edge, then the earth that sits back under it
    for dz, k, m in ((-0.05, 1.0, 0), (-0.2, 0.965, 1), (-0.34, 0.95, 1)):
        ring = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            r = edges[i] * k * (1 + 0.02 * noise.noise(Vector((math.cos(t) * 4, math.sin(t) * 4, dz)) + off))
            ring.append(bm.verts.new((r * math.cos(t), r * math.sin(t), dz * (0.6 + 0.4 * R / 3))))
        rings.append(ring)
        mats.append(m)
    # the rock underside: layered (horizontal strata), lumpy, tapering to the tip
    ND = 26
    z0 = rings[-1][0].co.z
    for d in range(1, ND):
        u = d / ND
        z = z0 + (tip.z - z0) * u ** 0.85
        shrink = (1 - u) ** 1.35
        ring = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            c, s = math.cos(t), math.sin(t)
            p = Vector((c * edges[i], s * edges[i], z))
            strata = noise.fractal(Vector((p.x * 0.45, p.y * 0.45, z * 3.2)) + off, 0.9, 2.0, 4)
            lumps = noise.fractal(p * 0.35 + off * 1.7, 0.7, 2.0, 3)
            r = edges[i] * shrink * (1 + 0.16 * strata + 0.22 * lumps)
            cx, cy = tip.x * u ** 1.6, tip.y * u ** 1.6
            ring.append(bm.verts.new((cx + r * c, cy + r * s, z)))
        rings.append(ring)
        mats.append(2)
    tipv = bm.verts.new(tip)
    centre = bm.verts.new((0, 0, 0))
    faces = []
    for i in range(seg):  # middle of the top
        faces.append((bm.faces.new((centre, rings[0][i], rings[0][(i + 1) % seg])), 0))
    for k in range(len(rings) - 1):
        for i in range(seg):
            j = (i + 1) % seg
            fa = bm.faces.new((rings[k][i], rings[k + 1][i], rings[k + 1][j], rings[k][j]))
            faces.append((fa, mats[k + 1] if k + 1 < len(mats) else 2))
    for i in range(seg):
        faces.append((bm.faces.new((rings[-1][i], tipv, rings[-1][(i + 1) % seg])), 2))
    for fa, mi in faces:
        fa.material_index = mi
        fa.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me, edges


def spire_mesh(name, seed, r, length):
    """A rock spire hanging under an island."""
    rnd = random.Random(seed)
    off = Vector((rnd.uniform(-50, 50), rnd.uniform(-50, 50), 0))
    seg, nd = 24, 14
    bm = bmesh.new()
    rings = []
    for d in range(nd):
        u = d / nd
        z = -length * u
        rr = r * (1 - u) ** 1.2
        ring = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            c, s = math.cos(t), math.sin(t)
            n = noise.fractal(Vector((c, s, z * 2.5)) + off, 0.9, 2.0, 3)
            ring.append(bm.verts.new((c * rr * (1 + 0.25 * n), s * rr * (1 + 0.25 * n), z)))
        rings.append(ring)
    tip = bm.verts.new((rnd.uniform(-0.1, 0.1) * r, rnd.uniform(-0.1, 0.1) * r, -length))
    top = bm.verts.new((0, 0, 0))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((top, rings[0][j], rings[0][i]))
        for k in range(nd - 1):
            bm.faces.new((rings[k][i], rings[k + 1][i], rings[k + 1][j], rings[k][j]))
        bm.faces.new((rings[-1][i], tip, rings[-1][j]))
    for f in bm.faces:
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def roots(coll, name, seed, edges, R, mat, count=26):
    """Roots and vines trailing from under the turf edge."""
    rnd = random.Random(seed)
    seg = len(edges)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.018 * R / 3
    cu.bevel_resolution = 1
    for _ in range(count):
        i = rnd.randrange(seg)
        t = 2 * math.pi * i / seg
        r = edges[i] * rnd.uniform(0.9, 0.97)
        x, y = r * math.cos(t), r * math.sin(t)
        ln = rnd.uniform(0.3, 1.3) * R / 3
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(2)
        pts = [(x, y, -0.2), (x + rnd.uniform(-0.1, 0.1), y + rnd.uniform(-0.1, 0.1), -0.2 - ln * 0.5),
               (x + rnd.uniform(-0.15, 0.15), y + rnd.uniform(-0.15, 0.15), -0.2 - ln)]
        for bp, co in zip(sp.bezier_points, pts):
            bp.co = co
            bp.handle_left_type = bp.handle_right_type = "AUTO"
        sp.bezier_points[-1].radius = 0.15
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(mat)
    coll.objects.link(ob)
    return ob


def bush_mesh(name, seed, size):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=size)
    rnd = random.Random(seed)
    off = Vector((rnd.uniform(-9, 9), rnd.uniform(-9, 9), rnd.uniform(-9, 9)))
    for v in bm.verts:
        n = noise.fractal(v.co * (3 / size) + off, 0.6, 2.0, 3) + 0.4 * noise.fractal(v.co * (12 / size) + off, 0.5, 2.0, 2)
        v.co *= 1 + 0.3 * n
        v.co.z = max(v.co.z * 0.75, -size * 0.2)
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def boulder_mesh(name, seed, size):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=size)
    rnd = random.Random(seed)
    off = Vector((rnd.uniform(-9, 9), rnd.uniform(-9, 9), rnd.uniform(-9, 9)))
    for v in bm.verts:
        v.co *= 1 + 0.3 * noise.fractal(v.co * (1.5 / size) + off, 0.8, 2.0, 2)
        v.co.z *= 0.6
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def place_island(coll, name, seed, R, depth, loc, mats, flat=0.0, dressing=True, spires=3, rot=0.0, bumps=0.12):
    me, edges = island_mesh(name, seed, R, depth, flat, bumps=bumps)
    for m in (mats["grass"], mats["soil"], mats["rock"]):
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.rotation_euler.z = rot
    coll.objects.link(ob)
    rnd = random.Random(seed + 1)
    parts = [ob]
    for k in range(spires):  # extra spires hanging under the main body
        a = rnd.uniform(0, 2 * math.pi)
        rr = rnd.uniform(0.3, 0.6) * R
        sp = bpy.data.objects.new(f"{name} Spire {k + 1}", spire_mesh(f"{name}Spire{k}", seed * 7 + k,
                                                                      R * rnd.uniform(0.2, 0.32),
                                                                      depth * rnd.uniform(0.45, 0.8)))
        sp.data.materials.append(mats["rock"])
        sp.location = (rr * math.cos(a), rr * math.sin(a), -0.9 * depth * 0.25)
        sp.parent = ob
        coll.objects.link(sp)
    if dressing:
        parts.append(roots(coll, f"{name} Roots", seed, edges, R, mats["roots"]))
        parts[-1].parent = ob
        for k in range(int(6 + R * 3)):  # bushes and boulders around the rim, clear of the portal
            a = rnd.uniform(0, 2 * math.pi)
            i = int(a / (2 * math.pi) * len(edges)) % len(edges)
            r = edges[i] * rnd.uniform(0.62 if flat else 0.2, 0.9)
            if flat and r < flat + 0.3:
                continue
            if rnd.random() < 0.65:
                b = bpy.data.objects.new(f"{name} Bush {k}", bush_mesh(f"bush{seed}_{k}", seed * 31 + k,
                                                                     rnd.uniform(0.18, 0.4) * R / 3))
                b.data.materials.append(mats["foliage"])
            else:
                b = bpy.data.objects.new(f"{name} Boulder {k}", boulder_mesh(f"boulder{seed}_{k}", seed * 17 + k,
                                                                           rnd.uniform(0.12, 0.3) * R / 3))
                b.data.materials.append(mats["rock"])
            b.location = (r * math.cos(a), r * math.sin(a), 0.0)
            b.rotation_euler.z = rnd.uniform(0, 6.3)
            b.parent = ob
            coll.objects.link(b)
    return ob


def cloud_surface_material():
    """Cloud tops seen from above: white, soft, lit through."""
    m, nt, bs = _bsdf("Cloud Tops", haze_k=0.006)  # fades into the horizon
    bs.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1)
    bs.inputs["Roughness"].default_value = 1.0
    bs.inputs["Subsurface Weight"].default_value = 1.0
    bs.inputs["Subsurface Radius"].default_value = (1.0, 1.0, 1.2)
    bs.inputs["Subsurface Scale"].default_value = 0.25
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.4
    nz.inputs["Detail"].default_value = 6
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.5
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    bs.inputs["Sheen Weight"].default_value = 1.0
    bs.inputs["Sheen Tint"].default_value = (1, 1, 1, 1)
    return m


def cloud_sea(coll, mat, size=1200.0, n=260, z=-34.0):
    """A billowing floor of cloud far below the islands, out to the horizon."""
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=n, y_segments=n, size=size / 2)
    off = Vector((17.0, -31.0, 5.0))
    for v in bm.verts:
        p = Vector((v.co.x, v.co.y + 300, 0))
        big = noise.fractal(p * 0.010 + off, 0.8, 2.0, 4)
        puff = noise.fractal(p * 0.035 + off * 2, 0.7, 2.0, 3)
        fine = noise.fractal(p * 0.12 + off * 3, 0.6, 2.0, 2)
        h = 7.0 * max(-0.1, big) + 4.5 * abs(puff) ** 0.6 + 0.8 * abs(fine)
        v.co.z = z + h
        v.co.y += 300
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("Cloud Sea")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Cloud Sea", me)
    me.materials.append(mat)
    coll.objects.link(ob)
    # beyond it, a flat layer out to the horizon, so the sky's ground never shows
    far = bpy.data.meshes.new("Cloud Horizon")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, radius=40000, segments=96)
    bm.to_mesh(far)
    bm.free()
    fo = bpy.data.objects.new("Cloud Horizon", far)
    fo.location = (0, 0, z - 1.0)
    far.materials.append(mat)
    coll.objects.link(fo)
    return ob


def puff_cloud(coll, name, seed, loc, size, mat):
    """A cumulus puff: a cluster of lumpy spheres, flat underneath."""
    rnd = random.Random(seed * 101)
    bm = bmesh.new()
    for k in range(7):
        r = size * rnd.uniform(0.45, 0.8) * (1.0 if k else 1.2)
        c = Vector((rnd.uniform(-1.4, 1.4) * size, rnd.uniform(-0.6, 0.6) * size, rnd.uniform(0, 0.4) * size))
        tmp = bmesh.new()
        bmesh.ops.create_icosphere(tmp, subdivisions=3, radius=r)
        for v in tmp.verts:
            v.co *= 1 + 0.15 * noise.fractal(v.co * (2 / r) + Vector((seed, k, 0)), 0.7, 2.0, 3)
            v.co += c
            v.co.z = max(v.co.z, -0.25 * size)
        me_t = bpy.data.meshes.new("tmp")
        tmp.to_mesh(me_t)
        tmp.free()
        bm.from_mesh(me_t)
        bpy.data.meshes.remove(me_t)
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    me.materials.append(mat)
    coll.objects.link(ob)
    return ob


def bark_material():
    m, nt, bs = _bsdf("Tree Bark")
    img, _ = _tex(nt, "rock_dark.jpg", 2.5)
    nt.links.new(_mix(nt, (0.09, 0.055, 0.03), img.outputs["Color"], 0.6, "OVERLAY"), bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.9
    return m


def tree(coll, name, seed, loc, height, mats, parent):
    """A gnarled island tree: a leaning, tapering trunk and a crown of leafy clumps."""
    rnd = random.Random(seed)
    cu = bpy.data.curves.new(name + " Trunk", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = height * 0.06
    cu.bevel_resolution = 3
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(2)
    lean = Vector((rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), 0)) * height
    pts = [Vector((0, 0, -0.1)), lean * 0.3 + Vector((0, 0, height * 0.5)), lean + Vector((0, 0, height * 0.85))]
    for bp, co, rad in zip(sp.bezier_points, pts, (1.3, 0.8, 0.45)):
        bp.co = co
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        bp.radius = rad
    trunk = bpy.data.objects.new(name + " Trunk", cu)
    cu.materials.append(mats["bark"])
    trunk.location = loc
    trunk.parent = parent
    coll.objects.link(trunk)
    top = pts[-1]
    for k in range(5):
        c = top + Vector((rnd.uniform(-0.35, 0.35), rnd.uniform(-0.35, 0.35), rnd.uniform(-0.1, 0.3))) * height
        b = bpy.data.objects.new(f"{name} Leaves {k}", bush_mesh(f"{name}lv{k}", seed * 13 + k,
                                                                height * rnd.uniform(0.28, 0.4)))
        b.data.materials.append(mats["foliage"])
        b.location = Vector(loc) + c
        b.parent = parent
        coll.objects.link(b)


def trees(coll, mats, island, R, flat, seed, count):
    rnd = random.Random(seed)
    for k in range(count):
        a = rnd.uniform(math.radians(35), math.radians(145))   # toward the back, so they frame the portal
        r = rnd.uniform(R * 0.72, R * 0.88)
        tree(coll, f"Tree {k + 1}", seed * 7 + k, (r * math.cos(a), r * math.sin(a), 0.0), rnd.uniform(0.75, 1.1),
             mats, island)



def blade_mesh():
    """One grass blade: a slim, tapering, slightly bent strip, 1 unit tall."""
    bm = bmesh.new()
    segs, w = 4, 0.09
    left, right = [], []
    for k in range(segs + 1):
        t = k / segs
        half = w * (1 - t) ** 0.8 / 2
        y = 0.18 * t * t
        left.append(bm.verts.new((-half, y, t)))
        right.append(bm.verts.new((half, y, t)))
    for k in range(segs):
        bm.faces.new((left[k], right[k], right[k + 1], left[k + 1]))
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("Grass Blade")
    bm.to_mesh(me)
    bm.free()
    return me


def blade_material():
    """Blades: dark at the root, lighter toward the tip, each a slightly different green."""
    m, nt, bs = _bsdf("Grass Blades")
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.02, 0.07, 0.012, 1)
    ramp.color_ramp.elements[1].color = (0.10, 0.20, 0.03, 1)
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    root = nt.nodes.new("ShaderNodeMapRange")
    root.inputs["To Min"].default_value = 0.25
    nt.links.new(sep.outputs["Z"], root.inputs["Value"])
    col = _mix(nt, (0, 0, 0), ramp.outputs["Color"], root.outputs["Result"])
    nt.links.new(col, bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.55
    bs.inputs["Subsurface Weight"].default_value = 0.25
    bs.inputs["Subsurface Radius"].default_value = (0.05, 0.1, 0.02)
    return m


def grass_field(island, grass_mat, blade_mat, keep_clear=1.15, density=3400.0, height=0.06):
    """Scatter grass blades over an island's turf with Geometry Nodes, clear of the portal."""
    blade = bpy.data.objects.get("Grass Blade") or bpy.data.objects.new("Grass Blade", blade_mesh())
    blade.data.materials.clear()
    blade.data.materials.append(blade_mat)
    ng = bpy.data.node_groups.new("Grass Field", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gin, gout = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    msel = N.new("GeometryNodeMaterialSelection")
    msel.inputs["Material"].default_value = grass_mat
    pos = N.new("GeometryNodeInputPosition")
    sep = N.new("ShaderNodeSeparateXYZ")
    comb = N.new("ShaderNodeCombineXYZ")
    ln = N.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    cmp = N.new("FunctionNodeCompare")
    cmp.data_type = "FLOAT"
    cmp.operation = "GREATER_THAN"
    cmp.inputs["B"].default_value = keep_clear
    both = N.new("FunctionNodeBooleanMath")
    both.operation = "AND"
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.distribute_method = "RANDOM"
    dist.inputs["Density"].default_value = density
    obj = N.new("GeometryNodeObjectInfo")
    obj.inputs["Object"].default_value = blade
    inst = N.new("GeometryNodeInstanceOnPoints")
    rnd_s = N.new("FunctionNodeRandomValue")
    rnd_s.data_type = "FLOAT"
    rnd_s.inputs["Min"].default_value = height * 0.55
    rnd_s.inputs["Max"].default_value = height * 1.5
    rnd_r = N.new("FunctionNodeRandomValue")
    rnd_r.data_type = "FLOAT"
    rnd_r.inputs["Min"].default_value = 0.0
    rnd_r.inputs["Max"].default_value = 6.283
    rz = N.new("ShaderNodeCombineXYZ")
    rot = N.new("GeometryNodeRotateInstances")
    join = N.new("GeometryNodeJoinGeometry")
    L.new(gin.outputs[0], dist.inputs["Mesh"])
    L.new(pos.outputs["Position"], sep.inputs["Vector"])
    L.new(sep.outputs["X"], comb.inputs["X"])
    L.new(sep.outputs["Y"], comb.inputs["Y"])
    L.new(comb.outputs["Vector"], ln.inputs[0])
    L.new(ln.outputs["Value"], cmp.inputs["A"])
    L.new(msel.outputs["Selection"], both.inputs[0])
    L.new(cmp.outputs["Result"], both.inputs[1])
    L.new(both.outputs["Boolean"], dist.inputs["Selection"])
    L.new(dist.outputs["Points"], inst.inputs["Points"])
    L.new(obj.outputs["Geometry"], inst.inputs["Instance"])
    L.new(dist.outputs["Rotation"], inst.inputs["Rotation"])
    L.new(rnd_s.outputs["Value"], inst.inputs["Scale"])
    L.new(rnd_r.outputs["Value"], rz.inputs["Z"])
    L.new(inst.outputs["Instances"], rot.inputs["Instances"])
    L.new(rz.outputs["Vector"], rot.inputs["Rotation"])
    rot.inputs["Local Space"].default_value = True
    L.new(gin.outputs[0], join.inputs[0])
    L.new(rot.outputs["Instances"], join.inputs[0])
    L.new(join.outputs[0], gout.inputs[0])
    mod = island.modifiers.new("Grass", "NODES")
    mod.node_group = ng
    return mod


def cloud(coll, name, loc, size, mat):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.scale = size
    me.materials.append(mat)
    coll.objects.link(ob)
    return ob


# ---------------------------------------------------------------- the whole scene
def fresh_scene():
    old = bpy.data.scenes.get(SCENE)
    if old is not None:
        for ob in list(old.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.scenes.remove(old)
    for store in (bpy.data.meshes, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.collections,
                  bpy.data.node_groups, bpy.data.worlds, bpy.data.materials):  # users first, then what they used
        for d in list(store):
            if d.users == 0:
                store.remove(d)
    sc = bpy.data.scenes.new(SCENE)
    if bpy.context.window:  # (none when rendering from the command line)
        bpy.context.window.scene = sc
    return sc


def sky(sc):
    w = bpy.data.worlds.new("Skylands Sky")
    sc.world = w
    nt = w.node_tree
    bg = nt.nodes["Background"]
    s = sky_node(nt, sun_disc=True)
    if NIGHT:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["Generated"], s.inputs["Vector"])
    nt.links.new(s.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = SKY_STRENGTH

    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 1.7 if NIGHT else 4.5          # by night, cool moonlight from the same side
    sun.angle = math.radians(1.5)
    sun.color = (0.62, 0.72, 1.0) if NIGHT else (1.0, 0.94, 0.84)
    so = bpy.data.objects.new("Sun", sun)
    # point the light the same way as the sky's sun
    d = Vector((math.cos(SUN_ELEV) * math.sin(SUN_AZIM), math.cos(SUN_ELEV) * math.cos(SUN_AZIM),
                math.sin(SUN_ELEV)))
    so.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(so)


def build():
    sc = fresh_scene()
    mats = dict(rock=rock_material(), soil=soil_material(), grass=grass_material(), foliage=foliage_material(),
                roots=root_material(), bark=bark_material())
    world = bpy.data.collections.new("Skylands")
    sc.collection.children.link(world)

    # the portal, on the main island
    P["build"](sc)
    main = place_island(world, "Main Island", 11, 2.5, 4.2, (0, 0, -0.02), mats, flat=1.45, spires=4, rot=0.4,
                        bumps=0.015)  # the portals' islands sit level: only a little roughness on top

    # islands into the distance: (seed, radius, depth, location)
    far = [(21, 2.2, 3.2, (-15.5, 24, -0.8)), (22, 1.3, 2.2, (-5.5, 26, 2.8)), (23, 3.2, 4.0, (13, 30, -0.5)),
           (24, 1.0, 1.6, (8, 12, 2.4)), (25, 4.5, 5.5, (-24, 55, 3.0)), (26, 1.6, 2.4, (24, 18, 4.5)),
           (27, 6.0, 7.0, (35, 85, -2.0)), (28, 0.8, 1.4, (-15, 6, 4.2)), (29, 2.8, 3.6, (2, 70, 7.0))]
    for seed, R, dep, loc in far:
        place_island(world, f"Island {seed}", seed, R, dep, loc, mats, dressing=R > 1.1, spires=2,
                     rot=seed * 0.7)

    # a sea of clouds below, and a few clouds drifting at island height
    sea = cloud_sea(world, cloud_surface_material())

    # trees on the islands
    trees(world, mats, main, 2.5, 1.45, seed=5, count=3)
    grass_field(main, mats["grass"], blade_material())

    # the small portal for traps, items and vehicles, on an island of its own to the left,
    # turned to face the camera
    gear = place_island(world, "Gear Island", 31, 1.55, 3.2, GEAR_AT, mats, flat=0.9, spires=2, rot=1.1,
                        bumps=0.015)
    parts = P["build"](sc)
    parts.name = "Gear Portal Parts"
    root = bpy.data.objects.new("Gear Portal", None)
    root.location = (GEAR_AT[0], GEAR_AT[1], GEAR_AT[2] - 0.02)
    root.scale = (GEAR_SCALE,) * 3
    root.rotation_euler.z = GEAR_TURN
    world.objects.link(root)
    for ob in parts.objects:
        if ob.parent is None:
            ob.parent = root
    grass_field(gear, mats["grass"], blade_material(), keep_clear=GEAR_SCALE * 1.2 + 0.05)

    sky(sc)

    cam = bpy.data.cameras.new("Scene Camera")
    cam.lens = 30
    cam.clip_end = 60000
    co = bpy.data.objects.new("Scene Camera", cam)
    co.location = (0.0, -7.6, 1.75)           # a little above the portal, looking slightly down:
    co.rotation_euler = (math.radians(90 - 7.5), 0, 0)   # sky above, cloud sea below the horizon
    sc.collection.objects.link(co)
    sc.camera = co

    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y = 1920, 1080
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    sc.view_settings.exposure = 1.05 if NIGHT else -0.1
    e = sc.eevee
    e.use_raytracing = True
    e.volumetric_end = 400
    e.volumetric_tile_size = "4"
    e.volumetric_samples = 96
    e.use_volumetric_shadows = True
    e.taa_render_samples = 64
    return sc


if __name__ == "__main__":
    build()
