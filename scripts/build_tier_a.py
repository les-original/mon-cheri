#!/usr/bin/env python3
"""Build Tier A mon-cheri shapes and update FCStd + STLs."""
import os
import math
import traceback
import FreeCAD as App
import Part
import MeshPart

GUARD = "/tmp/tier_a_guard"
if os.path.exists(GUARD):
    raise SystemExit(0)
open(GUARD, "w").close()

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC_PATH = f"{REPO}/src/mon-cheri.FCStd"
LOG_PATH = "/tmp/tier_a_log.txt"

def log(*a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")

open(LOG_PATH, "w").close()

CABLE_R = 1.0
LIP_R = 0.175
OUTER_R = 1.0
CONE_H = 1.0 / math.tan(math.radians(59))
# After the 1 mm outside fillet, the cable mouth sits this far in from the flat side (matches square-m3).
MOUTH_INSET = 0.175

KEEP = {
    "tri-m3": 287.487,
    "tri-m4": 396.422,
    "ball-m3": 140.597,
    "ball-m4": 208.352,
    "barrel-m3": 242.173,
    "barrel-m4": 240.469,
    "square-m3": 653.160,
    "square-m4": 899.363,
}


def unit(v):
    v = App.Vector(v)
    if v.Length < 1e-12:
        raise ValueError("zero vector")
    v.normalize()
    return v


def curve_of(edge):
    try:
        return edge.Curve
    except Exception:
        return None


def vertical_fillet(solid, thick, radius=OUTER_R):
    verts = [
        e
        for e in solid.Edges
        if e.BoundBox.ZLength > thick * 0.45 and e.Length > 0.2
    ]
    if verts:
        try:
            solid = solid.makeFillet(radius, verts)
        except Exception:
            pass
    for z in (0.0, -thick):
        ring = [
            e
            for e in solid.Edges
            if abs(e.BoundBox.ZMin - z) < 0.06
            and abs(e.BoundBox.ZMax - z) < 0.06
            and e.Length > 0.35
        ]
        if ring:
            try:
                solid = solid.makeFillet(radius, ring)
            except Exception:
                pass
    return solid


def rot_z(v, deg):
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return App.Vector(v.x * c - v.y * s, v.x * s + v.y * c, v.z)


def outer_fillet(solid, thick, radius=OUTER_R):
    return vertical_fillet(solid, thick, radius)


def cable_circles_at_zmid(solid, zmid):
    circles = []
    for e in solid.Edges:
        c = curve_of(e)
        if c is None or type(c).__name__ != "Circle":
            continue
        if abs(c.Radius - CABLE_R) > 0.05 or abs(c.Center.z - zmid) > 0.12:
            continue
        circles.append(e)
    return circles


def lip_fillet_by_center(solid, cable_center, screw_center, bolt_r, zmid, mouth_x_min=0.0):
    """Cable lip on curved or barrel sides (bean); picks mouth circle by position."""
    cable_e, screw_e = [], []
    mouth_xy = App.Vector(cable_center.x, cable_center.y, 0)
    for e in solid.Edges:
        c = curve_of(e)
        if c is None or type(c).__name__ != "Circle":
            continue
        cc = c.Center
        if abs(c.Radius - CABLE_R) < 0.05 and abs(cc.z - zmid) < 0.15:
            if cc.x >= mouth_x_min and (
                App.Vector(cc.x, cc.y, 0) - mouth_xy
            ).Length < 1.2:
                cable_e.append(e)
        if abs(c.Radius - bolt_r) < 0.06 and abs(cc.x - screw_center.x) < 0.2 and abs(cc.y - screw_center.y) < 0.2:
            if abs(cc.z) < 0.15 and abs(e.Length - 2 * math.pi * bolt_r) < 0.15:
                screw_e.append(e)
    if not cable_e:
        for e in solid.Edges:
            c = curve_of(e)
            if c is None or type(c).__name__ != "Circle":
                continue
            if abs(c.Radius - CABLE_R) > 0.05:
                continue
            cc = c.Center
            if abs(cc.z - zmid) > 0.15:
                continue
            if (App.Vector(cc.x, cc.y, 0) - mouth_xy).Length > 1.5:
                continue
            cable_e.append(e)
    if not cable_e or len(screw_e) != 1:
        raise RuntimeError(f"lip edges cable={len(cable_e)} screw={len(screw_e)}")
    cable_e.sort(
        key=lambda e: (App.Vector(e.Curve.Center.x, e.Curve.Center.y, 0) - mouth_xy).Length
    )
    try:
        solid = solid.makeFillet(LIP_R, [cable_e[0], screw_e[0]])
    except Exception:
        solid = solid.makeFillet(LIP_R, screw_e)
        solid = solid.makeFillet(LIP_R, [cable_e[0]])
    try:
        solid = solid.removeSplitter()
    except Exception:
        pass
    return solid


def lip_fillet(solid, bolt_r, zmid, outward):
    """Blend the outer cable mouth and top screw opening (square-style)."""
    outward = unit(outward)
    cable_full = [
        e
        for e in cable_circles_at_zmid(solid, zmid)
        if abs(e.Length - 2 * math.pi) < 0.12
    ]
    if not cable_full:
        raise RuntimeError("no full cable mouth circle for lip")
    cable_full.sort(
        key=lambda e: -(
            App.Vector(e.Curve.Center.x, e.Curve.Center.y, 0).dot(outward)
        )
    )
    cable_e = cable_full[0]
    screw_e = []
    for e in solid.Edges:
        c = curve_of(e)
        if c is None or type(c).__name__ != "Circle":
            continue
        cc = c.Center
        if abs(c.Radius - bolt_r) < 0.06 and abs(cc.x) < 0.2 and abs(cc.y) < 0.2:
            if abs(cc.z) < 0.15 and abs(e.Length - 2 * math.pi * bolt_r) < 0.15:
                screw_e.append(e)
    if len(screw_e) != 1:
        raise RuntimeError(f"screw lip edges {len(screw_e)}")
    solid = solid.makeFillet(LIP_R, [cable_e, screw_e[0]])
    try:
        solid = solid.removeSplitter()
    except Exception:
        pass
    return solid


def positive_x_mouth_on_solid(solid, zmid, inset=MOUTH_INSET, prefer_flat_center=True):
    """Outermost +X cable mouth on the zmid slice (after outer fillet), inset for lip."""
    plane = Part.makePlane(30, 30, App.Vector(-15, -15, zmid), App.Vector(0, 0, 1))
    sec = solid.section(plane)
    verts = [v for v in sec.Vertexes if v.X > 0]
    if not verts:
        raise RuntimeError("no +X profile on solid slice")
    if prefer_flat_center:
        max_x = max(v.X for v in verts)
        band = [v for v in verts if v.X >= max_x - 0.35]
        band.sort(key=lambda v: (abs(v.Y), -v.X))
        v = band[0]
    else:
        v = max(verts, key=lambda v: v.X)
    return App.Vector(v.X - inset, v.Y, zmid)


def side_top_pinch(
    solid,
    thick,
    bolt_r,
    face_x=6.0,
    face_y=0.0,
    tilt_deg=0.0,
    verify=True,
    mouth_override=None,
    inward_override=None,
    already_filleted=False,
):
    """Square-style: cable into +X side face, screw down through top center."""
    if not already_filleted:
        solid = outer_fillet(solid, thick)
    zmid = -thick / 2.0
    screw_depth = thick - 1.0
    if mouth_override is not None:
        mouth = App.Vector(mouth_override.x, mouth_override.y, zmid)
        if inward_override is not None:
            inward = unit(inward_override)
        else:
            inward = App.Vector(-1, 0, 0)
            if abs(tilt_deg) > 0.01:
                inward = rot_z(inward, tilt_deg)
            inward = unit(inward)
        outward = inward * -1
    else:
        mouth_xy = App.Vector(face_x - MOUTH_INSET, face_y, 0)
        inward = App.Vector(-1, 0, 0)
        if abs(tilt_deg) > 0.01:
            mouth_xy = rot_z(mouth_xy, tilt_deg)
            inward = rot_z(inward, tilt_deg)
        inward = unit(inward)
        outward = inward * -1
        mouth = App.Vector(mouth_xy.x, mouth_xy.y, zmid)
    dist = (mouth - App.Vector(0, 0, zmid)).dot(outward)
    if dist < 2.5:
        raise RuntimeError(f"cable side too shallow {dist:.2f}")
    cable_depth = dist + bolt_r + 0.45
    if cable_depth + CONE_H > 2 * dist - 1.0:
        raise RuntimeError("cable would break out the far side")
    start = mouth - inward * 0.25
    solid = solid.cut(Part.makeCylinder(CABLE_R, cable_depth + 0.25, start, inward))
    cone_at = mouth + inward * cable_depth
    solid = solid.cut(Part.makeCone(CABLE_R, 0.0, CONE_H, cone_at, inward))
    solid = solid.cut(
        Part.makeCylinder(
            bolt_r,
            screw_depth + 0.25,
            App.Vector(0, 0, 0.25),
            App.Vector(0, 0, -1),
        )
    )
    if verify:
        solid = lip_fillet(solid, bolt_r, zmid, outward)
        verify_cable_mouth(solid, zmid, outward, mouth)
    else:
        solid = lip_fillet_by_center(
            solid,
            mouth,
            App.Vector(0, 0, 0),
            bolt_r,
            zmid,
            mouth_x_min=mouth.x - 1.5,
        )
    return solid, mouth, screw_depth


def verify_cable_mouth(solid, zmid, outward, mouth, center_tol=0.3):
    outward = unit(outward)
    full = [
        e
        for e in cable_circles_at_zmid(solid, zmid)
        if abs(e.Length - 2 * math.pi) < 0.12
    ]
    if not full:
        raise RuntimeError("no full cable mouth circle")
    best = max(
        full,
        key=lambda e: App.Vector(e.Curve.Center.x, e.Curve.Center.y, 0).dot(outward),
    )
    c = best.Curve.Center
    if (App.Vector(c.x, c.y, 0) - App.Vector(mouth.x, mouth.y, 0)).Length > center_tol:
        raise RuntimeError(
            f"cable mouth at ({c.x:.2f},{c.y:.2f}) expected near ({mouth.x:.2f},{mouth.y:.2f})"
        )
    for e in cable_circles_at_zmid(solid, zmid):
        if abs(e.Length - 2 * math.pi) < 0.12:
            continue
        if e.Length < 0.35:
            continue
        cc = e.Curve.Center
        if App.Vector(cc.x, cc.y, 0).dot(outward) > App.Vector(c.x, c.y, 0).dot(outward) - 0.5:
            raise RuntimeError(f"split cable opening arc length {e.Length:.2f}")


def mesh_topology_check(mesh, name):
    from collections import defaultdict

    topo = mesh.Topology
    pts = topo[0]
    adj = defaultdict(int)
    for fac in topo[1]:
        for a, b in ((fac[0], fac[1]), (fac[1], fac[2]), (fac[2], fac[0])):
            adj[tuple(sorted((a, b)))] += 1
    boundary = sum(1 for n in adj.values() if n != 2)
    if boundary:
        raise RuntimeError(f"{name} mesh has {boundary} open edges")
    if mesh.hasNonManifolds():
        raise RuntimeError(f"{name} non-manifold mesh")
    if mesh.hasSelfIntersections():
        raise RuntimeError(f"{name} self-intersecting mesh")


def hex_wire(flat_to_flat=12.0):
    """Regular hex with flat-to-flat = 12 mm; a flat face on +X for the cable (square-style)."""
    a = flat_to_flat / 2.0  # apothem from origin to the +X flat
    b = a / math.sqrt(3)  # half-length of each flat edge
    # Build with horizontal flats, then rotate so the right flat sits on +X.
    raw = [
        (-b, a),
        (b, a),
        (2 * b, 0),
        (b, -a),
        (-b, -a),
        (-2 * b, 0),
    ]

    def rot90(x, y):
        return App.Vector(y, -x, 0)

    pts = [rot90(x, y) for x, y in raw]
    segs = [Part.LineSegment(pts[i], pts[(i + 1) % 6]).toShape() for i in range(6)]
    return Part.Wire(segs)


def squircle_wire(size=12.0, corner_r=3.0, tilt_deg=8.0):
    h = size / 2.0
    r = min(corner_r, h - 0.5)
    x0, y0 = -h, -h
    x1, y1 = h, h
    edges = [
        Part.LineSegment(App.Vector(x0 + r, y0, 0), App.Vector(x1 - r, y0, 0)).toShape(),
        Part.ArcOfCircle(
            Part.Circle(App.Vector(x1 - r, y0 + r, 0), App.Vector(0, 0, 1), r), -math.pi / 2, 0
        ).toShape(),
        Part.LineSegment(App.Vector(x1, y0 + r, 0), App.Vector(x1, y1 - r, 0)).toShape(),
        Part.ArcOfCircle(
            Part.Circle(App.Vector(x1 - r, y1 - r, 0), App.Vector(0, 0, 1), r), 0, math.pi / 2
        ).toShape(),
        Part.LineSegment(App.Vector(x1 - r, y1, 0), App.Vector(x0 + r, y1, 0)).toShape(),
        Part.ArcOfCircle(
            Part.Circle(App.Vector(x0 + r, y1 - r, 0), App.Vector(0, 0, 1), r), math.pi / 2, math.pi
        ).toShape(),
        Part.LineSegment(App.Vector(x0, y1 - r, 0), App.Vector(x0, y0 + r, 0)).toShape(),
        Part.ArcOfCircle(
            Part.Circle(App.Vector(x0 + r, y0 + r, 0), App.Vector(0, 0, 1), r), math.pi, 3 * math.pi / 2
        ).toShape(),
    ]
    wire = Part.Wire(edges)
    return wire


def extrude_profile(wire, thick):
    face = Part.Face(wire)
    if not face.isValid():
        raise RuntimeError("invalid profile face")
    return Part.Face(wire).extrude(App.Vector(0, 0, -thick))


def build_hex(thick, bolt_r):
    wire = hex_wire(12.0)
    solid = extrude_profile(wire, thick)
    return side_top_pinch(solid, thick, bolt_r, face_x=6.0, face_y=0.0)


def build_squircle(thick, bolt_r):
    wire = squircle_wire(12.0, 3.0, 0.0)
    solid = extrude_profile(wire, thick)
    solid, mouth, screw_d = side_top_pinch(solid, thick, bolt_r, face_x=6.0, face_y=0.0)
    zmid = -thick / 2.0
    mouth_xy = App.Vector(mouth.x, mouth.y, 0)
    solid.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 8.0)
    mouth = rot_z(mouth_xy, 8.0)
    mouth.z = zmid
    return solid, mouth, screw_d


# Heart and drop: soft outlines with pillowed faces. The drop's tip leans away from the cable side. That
# side holds a short straight stretch, square to the cable, which is the side the print stands on.
# Outlines are chains of Bezier curves, clockwise from the top, with the screw at (0, 0).
SOFT = {
    "heart": {
        # proportions of the Apple Health heart, mirrored left to right
        "outline": (
            ((0, 6.0), (0.8, 6.6), (1.8, 8.1), (3.9, 8.1)),
            ((3.9, 8.1), (6.4, 8.1), (8.2, 6.0), (8.2, 3.2)),
            ((8.2, 3.2), (8.2, 1.0), (7.0, -1.15), (5.2, -3.0)),
            ((5.2, -3.0), (3.5, -4.75), (1.2, -7.05), (0, -7.05)),
            ((0, -7.05), (-1.2, -7.05), (-3.5, -4.75), (-5.2, -3.0)),
            ((-5.2, -3.0), (-7.0, -1.15), (-8.2, 1.0), (-8.2, 3.2)),
            ((-8.2, 3.2), (-8.2, 6.0), (-6.4, 8.1), (-3.9, 8.1)),
            ((-3.9, 8.1), (-1.8, 8.1), (-0.8, 6.6), (0, 6.0)),
        ),
        "inset": {5.0: 1.2, 7.0: 1.5},
        "trim": 0.45,
        "cable": (0.80902, -0.58779, 0),  # from the screw out through the mouth
    },
    "drop": {
        "outline": (
            ((0, 6.0), (3.6, 6.0), (6.1, 3.6), (6.1, 0.5)),
            ((6.1, 0.5), (6.1, -2.5), (3.9, -4.2), (2.8, -5.8)),
            ((2.8, -5.8), (2.25, -6.6), (1.55, -7.4), (0.6, -7.4)),
            ((0.6, -7.4), (-0.7, -7.4), (-2.35, -6.03), (-3.31, -4.75)),
            ((-3.31, -4.75), (-3.95, -3.9), (-4.59, -3.04), (-5.23, -2.19)),  # straight, on the bed
            ((-5.23, -2.19), (-5.77, -1.47), (-6.1, -0.7), (-6.1, 0.5)),
            ((-6.1, 0.5), (-6.1, 3.6), (-3.6, 6.0), (0, 6.0)),
        ),
        "cable": (-0.79836, -0.60218, 0),
    },
}
SOFT_TRIM = 0.25  # shaved off the straight stretch to make a true flat
SOFT_INSET = {5.0: 1.7, 7.0: 2.1}  # how far the outline draws in at the faces, by thickness
SOFT_POWER = 3.0  # side profile: 2 is an ellipse, higher is boxier


def soft_outline(curves, n=72):
    """Evenly spaced points around a closed chain of Bezier curves."""
    pts = []
    for a, b, c, d in curves:
        for i in range(200):
            t = i / 200.0
            w = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3)
            pts.append(tuple(sum(k * p[m] for k, p in zip(w, (a, b, c, d))) for m in (0, 1)))
    pts.append(pts[0])
    run = [0.0]
    for p, q in zip(pts, pts[1:]):
        run.append(run[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    even, k = [], 0
    for i in range(n):
        target = run[-1] * i / n
        while run[k + 1] < target:
            k += 1
        t = (target - run[k]) / (run[k + 1] - run[k])
        even.append(tuple(pts[k][m] + t * (pts[k + 1][m] - pts[k][m]) for m in (0, 1)))
    return even


def soft_body(outline, thick, inset):
    """Loft of the outline, drawn in towards both faces so that the edges are full and round."""
    n = len(outline)
    mid = thick / 2.0
    normals, limit = [], []
    for i in range(n):
        (x0, y0), (x1, y1), (x2, y2) = outline[i - 1], outline[i], outline[(i + 1) % n]
        tx, ty = x2 - x0, y2 - y0
        size = math.hypot(tx, ty)
        normals.append((ty / size, -tx / size))  # inwards, the outline runs clockwise
        turn = (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
        bend = -2 * turn / (math.hypot(x1 - x0, y1 - y0) * math.hypot(x2 - x1, y2 - y1) * size)
        # draw in less at tight corners, so the outline never folds over itself
        limit.append(1 / math.sqrt(1 + (max(0.0, bend) * inset / 0.6) ** 2))
    for _ in range(20):
        limit = [(limit[i - 1] + 2 * limit[i] + limit[(i + 1) % n]) / 4 for i in range(n)]
    levels = []
    for deg in (90, 78, 66, 53, 39, 22, 0, -22, -39, -53, -66, -78, -90):
        p = math.radians(abs(deg))
        z = mid * math.sin(p) ** (2 / SOFT_POWER) * (1 if deg >= 0 else -1) - mid
        levels.append((z, 1 - math.cos(p) ** (2 / SOFT_POWER)))
    wires = []
    for z, d in levels:
        pts = [
            App.Vector(x + nx * inset * d * k, y + ny * inset * d * k, z)
            for (x, y), (nx, ny), k in zip(outline, normals, limit)
        ]
        c = Part.BSplineCurve()
        c.interpolate(Points=pts, PeriodicFlag=True, Parameters=[i / n for i in range(n + 1)])
        wires.append(Part.Wire([c.toShape()]))
    return Part.makeLoft(wires, True, False)


def build_soft(style, thick, bolt_r):
    spec = SOFT[style]
    outline = soft_outline(spec["outline"])
    solid = soft_body(outline, thick, spec.get("inset", SOFT_INSET)[thick])
    out, up = unit(spec["cable"]), App.Vector(0, 0, 1)
    cross = App.Vector(0, 0, -thick / 2.0)
    face = max(x * out.x + y * out.y for x, y in outline) - spec.get("trim", SOFT_TRIM)
    waste = Part.makeBox(40, 40, 40, App.Vector(-20, -20, 0))
    waste.Placement = App.Placement(cross + out * face, App.Rotation(up, out))
    solid = solid.cut(waste)
    blind = bolt_r + 0.45
    solid = solid.cut(Part.makeCylinder(CABLE_R, 20.0 + blind, cross + out * 20.0, out * -1))
    solid = solid.cut(Part.makeCone(CABLE_R, 0.0, CONE_H, cross - out * blind, out * -1))
    solid = solid.cut(Part.makeCylinder(bolt_r, thick - 1.0 + 5.0, up * 5.0, up * -1))
    solid = solid.makeFillet(
        LIP_R, hole_mouth_edges(solid, CABLE_R, out) + hole_mouth_edges(solid, bolt_r, up)
    )
    return solid, cross + out * face, thick - 1.0


def build_heart(thick, bolt_r):
    return build_soft("heart", thick, bolt_r)


def build_drop(thick, bolt_r):
    return build_soft("drop", thick, bolt_r)


# Pinto bean. Seen along Y it is a kidney outline; the screw enters its convex back (+Z), the
# cable enters one end (+X). -Y is a flat to print on, so layers run along the screw, not across it.
BEAN_LENGTH = 14.0
BEAN_THICK = {1.45: 7.0, 1.9: 8.0}  # along Y, by screw hole radius
BEAN_HALF_WIDTH = 4.4  # along Z, before the ends droop
BEAN_DROOP = 0.8  # how far the ends curl down
BEAN_EYE = 0.8  # depth of the hollow on the belly
BEAN_EYE_W = 2.6
BEAN_TAPER = 0.09  # cable end slimmer than the blind end
BEAN_FLAT = 0.64  # flat size relative to the widest section
BEAN_WIDEST_Y = -0.4
BEAN_BORE_Z = -0.2  # hole crossing, leaves room for a 4 mm grub screw above the cable
BEAN_SCREW_PAST = 1.5  # screw hole depth past the bore axis


def bean_body(thick):
    """Smooth loft of kidney sections stacked along Y, from the print flat to the crown."""
    n = 36
    a = BEAN_LENGTH / 2.0
    outline = []
    for i in range(n):
        t = 2 * math.pi * (i + 0.5) / n
        x, s = a * math.cos(t), math.sin(t)
        u = x / a
        z = BEAN_HALF_WIDTH * (1 - BEAN_TAPER * u) * s - BEAN_DROOP * u * u
        if s < 0:
            z += BEAN_EYE * math.exp(-((x / BEAN_EYE_W) ** 2)) * min(1.0, -1.5 * s)
        outline.append((x, z))

    # (y, section size, spine length), all relative to the widest section
    levels = []
    rise = BEAN_WIDEST_Y + thick / 2.0
    for t in (0, 0.2, 0.42, 0.68, 1):  # leaves the bed at about 45 degrees
        levels.append((-thick / 2.0 + t * rise, BEAN_FLAT + (1 - BEAN_FLAT) * (1 - (1 - t) ** 2), 1.0))
    for deg in (18, 34, 49, 62, 73, 82, 87):  # domed crown
        p = math.radians(deg)
        size = math.cos(p) ** (2 / 2.3)
        y = BEAN_WIDEST_Y + (thick / 2.0 - BEAN_WIDEST_Y) * math.sin(p) ** (2 / 2.3)
        levels.append((y, size, size**0.6))

    def spine_z(x):
        return 0.15 - BEAN_DROOP * (x / a) ** 2

    wires = []
    for y, size, spine in levels:
        pts = []
        for x, z in outline:
            sx = 0.55 * x
            pts.append(
                App.Vector(
                    sx * spine + (x - sx) * size,
                    y,
                    spine_z(sx * spine) + (z - spine_z(sx)) * size,
                )
            )
        c = Part.BSplineCurve()
        c.interpolate(Points=pts, PeriodicFlag=True, Parameters=[i / n for i in range(n + 1)])
        wires.append(Part.Wire([c.toShape()]))
    return Part.makeLoft(wires, True, False)


def hole_mouth_edges(solid, radius, axis):
    """Outermost edges of a hole along +axis. On a curved skin they are not circles."""
    found = []
    for face in solid.Faces:
        surf = face.Surface
        if type(surf).__name__ != "Cylinder" or abs(surf.Radius - radius) > 0.01:
            continue
        if abs(surf.Axis.dot(axis)) < 0.999:
            continue
        for e in face.Edges:
            if type(curve_of(e)).__name__ != "Line":
                found.append((e.CenterOfMass.dot(axis), e))
    if not found:
        raise RuntimeError(f"no hole mouth r={radius}")
    far = max(d for d, _ in found)
    return [e for d, e in found if d > far - 0.3]


def build_bean(thick, bolt_r):
    # keep the holes crossing where the other shapes have them
    zmid = -thick / 2.0
    solid = bean_body(BEAN_THICK[bolt_r])
    solid.translate(App.Vector(0, 0, zmid - BEAN_BORE_Z))
    ex, ez = App.Vector(1, 0, 0), App.Vector(0, 0, 1)
    cross = App.Vector(0, 0, zmid)
    blind = bolt_r + 0.45
    # both cutters start well outside the body so the mouths are open
    solid = solid.cut(Part.makeCylinder(CABLE_R, BEAN_LENGTH + blind, cross + ex * BEAN_LENGTH, ex * -1))
    solid = solid.cut(Part.makeCone(CABLE_R, 0.0, CONE_H, cross - ex * blind, ex * -1))
    solid = solid.cut(Part.makeCylinder(bolt_r, 12.0 + BEAN_SCREW_PAST, cross + ez * 12.0, ez * -1))
    solid = solid.makeFillet(
        LIP_R, hole_mouth_edges(solid, CABLE_R, ex) + hole_mouth_edges(solid, bolt_r, ez)
    )
    return solid, App.Vector(BEAN_LENGTH / 2.0, 0, zmid), BEAN_SCREW_PAST - zmid


def check_open_holes(solid, style, bolt_r, cross):
    if len(solid.Solids) != 1 or not solid.isValid():
        raise RuntimeError(f"{style} is not one valid solid")
    cable = unit(SOFT[style]["cable"] if style in SOFT else (1, 0, 0))
    rods = (
        (CABLE_R - 0.005, cable),
        (bolt_r - 0.005, App.Vector(0, 0, 1)),
    )
    for radius, axis in rods:
        rod = Part.makeCylinder(radius, 20.0, cross, axis)
        if solid.common(rod).Volume > 1e-4:
            raise RuntimeError(f"{style} hole r={radius} is blocked")


def print_pose(shape, style):
    """Shape as exported to STL. The bean lies on its flat; the rest keep their pose."""
    if style != "bean":
        return shape
    shape = shape.copy()
    shape.rotate(shape.BoundBox.Center, App.Vector(1, 0, 0), 90)
    shape.translate(App.Vector(0, 0, -shape.BoundBox.ZMin))
    return shape


def clean_mesh(shape, name):
    """Finest mesh that passes the topology check (curved lips can self-intersect at some settings)."""
    for linear, angular in ((0.008, 0.12), (0.01, 0.2), (0.015, 0.2), (0.02, 0.25), (0.012, 0.3), (0.005, 0.1)):
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=linear, AngularDeflection=angular)
        try:
            mesh_topology_check(mesh, name)
            return mesh
        except RuntimeError as e:
            error = e
            log("mesh retry", linear, angular, e)
    raise error


def mesh_check(solid, name):
    mesh = clean_mesh(solid, name)
    bb = mesh.BoundBox
    log(name, "mesh", f"{bb.XLength:.2f}x{bb.YLength:.2f}x{bb.ZLength:.2f}", "ymin", round(bb.YMin, 3))
    return mesh


def check_solid(solid, thick, bolt_r, mouth, screw_depth, pinch):
    if len(solid.Solids) != 1:
        raise RuntimeError("not one solid")
    zmid = -thick / 2.0
    if mouth.Length > 1e-6:
        inward_xy = App.Vector(-mouth.x, -mouth.y, 0)
        if inward_xy.Length > 1e-6:
            inward_xy.normalize()
        else:
            inward_xy = App.Vector(-1, 0, 0)
    else:
        inward_xy = App.Vector(-1, 0, 0)
    tests = [
        (App.Vector(0, 0, zmid), False),
        (App.Vector(0, 0, -screw_depth + 0.2), False),
        (App.Vector(0, 0, -thick + 0.35), True),
        (App.Vector(0, 0, -0.35), False),
        (App.Vector(mouth.x, mouth.y, zmid) + inward_xy * (-0.4), False),
    ]
    for p, want in tests:
        got = solid.isInside(p, 1e-5, True)
        if got != want:
            raise RuntimeError(f"inside {p} got {got} want {want} ({pinch})")


BUILDERS = {
    "hex": build_hex,
    "bean": build_bean,
    "heart": build_heart,
    "drop": build_drop,
    "squircle": build_squircle,
}

PLACEMENTS = {
    "hex": ((66, 8, 0), (66, 8, 17)),
    "heart": ((30, 8, 0), (30, 8, 17)),
    "drop": ((82, 8, 0), (82, 8, 17)),
    "squircle": ((98, 8, 0), (98, 8, 17)),
    "bean": ((18, 22, 0), (18, 22, 17)),
}

shapes = {}
try:
    for style, fn in BUILDERS.items():
        for suffix, thick, bolt_r in (("m3", 5.0, 1.45), ("m4", 7.0, 1.9)):
            log("build", style, suffix)
            solid, cable_c, screw_d = fn(thick, bolt_r)
            if style == "bean" or style in SOFT:
                check_open_holes(solid, style, bolt_r, App.Vector(0, 0, -thick / 2.0))
            else:
                check_solid(solid, thick, bolt_r, cable_c, screw_d, style)
            mesh_check(solid, f"{style}-{suffix}")
            shapes[f"{style}-{suffix}"] = solid
except Exception:
    open("/tmp/tier_a_err.txt", "w").write(traceback.format_exc())
    log("BUILD FAILED")
    raise SystemExit(1)

doc = App.openDocument(DOC_PATH)
for label, vol in KEEP.items():
    if vol is None:
        o = doc.getObject(label.replace("-", "_").replace("heart", "HeartShape"))
        if o is None:
            for obj in doc.Objects:
                if obj.Label == label:
                    o = obj
                    break
        if o is None:
            continue
        vol = round(o.Shape.Volume, 3)
        KEEP[label] = vol
    else:
        o = None
        for obj in doc.Objects:
            if obj.Label == label:
                o = obj
                break
        if o is None:
            raise RuntimeError(f"missing {label}")
        if abs(o.Shape.Volume - vol) > 0.05:
            raise RuntimeError(f"drift {label} {o.Shape.Volume} != {vol}")

protected = [o.Name for o in doc.Objects]


def store(feat, shape, origin):
    feat.Placement = App.Placement()
    shp = shape.copy()
    shp.Placement = App.Placement()
    feat.Shape = shp
    feat.Placement = App.Placement(App.Vector(*origin), App.Rotation())


def ensure_feature(internal, label):
    obj = doc.getObject(internal)
    if obj is None:
        obj = doc.addObject("Part::Feature", internal)
        obj.Label = label
    return obj


def ensure_group(internal, label):
    grp = doc.getObject(internal)
    if grp is None:
        grp = doc.addObject("App::DocumentObjectGroup", internal)
        grp.Label = label
    return grp


for style in BUILDERS:
    grp = ensure_group(f"{style.capitalize()}Group", style)
    for suffix in ("m3", "m4"):
        internal = f"{style.capitalize()}Shape_{suffix}"
        label = f"{style}-{suffix}"
        feat = ensure_feature(internal, label)
        origin = PLACEMENTS[style][0 if suffix == "m3" else 1]
        store(feat, shapes[label], origin)
        if feat not in grp.Group:
            grp.addObject(feat)

sheet = doc.getObject("Spreadsheet")
if sheet:
    aliases = {
        "HexFlatToFlat": "12 mm",
        "BeanLength": "14 mm",
        "BeanWidth": "9 mm",
        "DropHeight": "12 mm",
        "DropShoulderRadius": "3 mm",
        "SquircleSize": "12 mm",
        "SquircleTilt": "8 deg",
    }
    row = 20
    for alias, val in aliases.items():
        try:
            sheet.setAlias(f"A{row}", alias)
        except Exception:
            pass
        sheet.set(f"A{row}", val.split()[0])
        sheet.set(f"B{row}", val)
        row += 1

for name in protected:
    obj = doc.getObject(name)
    if obj and not obj.Name.startswith(("Heart", "Hex", "Bean", "Drop", "Squircle")):
        try:
            obj.purgeTouched()
        except Exception:
            pass

for label, vol in KEEP.items():
    if vol is None:
        continue
    o = next((x for x in doc.Objects if x.Label == label), None)
    if o and abs(o.Shape.Volume - vol) > 0.05:
        raise RuntimeError(f"changed legacy {label}")

doc.save()

for style in BUILDERS:
    for suffix in ("m3", "m4"):
        name = f"mon-cheri-{style}-{suffix}.stl"
        feat = doc.getObject(f"{style.capitalize()}Shape_{suffix}")
        mesh = clean_mesh(print_pose(feat.Shape, style), f"{style}-{suffix}")
        mesh.write(f"{REPO}/{name}")
        log("wrote", name)

log("TIER_A_OK")
