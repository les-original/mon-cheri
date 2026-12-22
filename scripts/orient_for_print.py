#!/usr/bin/env python3
"""Turn the exported STLs into their print orientation.

    python3 scripts/orient_for_print.py            # every shape listed below
    python3 scripts/orient_for_print.py heart hex  # only these shapes
    python3 scripts/orient_for_print.py --check    # change nothing, fail if one is not oriented

Run it after exporting STLs from FreeCAD or scripts/build_tier_a.py. It only
rotates and moves the meshes, and it is safe to run twice: the screw and cable
holes are located in each mesh, so an oriented file is recognised and kept.

Why this orientation: the screw threads push outwards while the cable pushes on
the floor of the hole, so the crimp is pulled apart along the screw axis. With
the screw vertical, all of that force has to cross from layer to layer, where a
print is weakest. With the screw horizontal the layers carry it along their
length. Standing the cable hole upright as well makes every layer a closed ring
around the clamp, and prints the narrow cable hole round.

Needs numpy.
"""
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
SCREW_R = {"m3": 1.45, "m4": 1.9}
CABLE_R = 1.0
MIN_WALL = 10.0  # mm2 of hole wall needed to accept a hole (real ones have 20 or more)

# Shape: (screw direction, cable direction, side on the bed), directions pointing
# out of the hole in the frame the FreeCAD file exports. Sides:
#   "back"  the side opposite the cable hole, so the cable hole opens upwards
#   "mouth" the side with the cable hole, where that is the only flat side
#   "flat"  the large flat face; the screw is already parallel to it
# bean is left out on purpose: it is exported in its print orientation.
SHAPES = {
    "tri": ((-0.79687, -0.60414, 0), (-1, 0, 0), "flat"),
    "ball": ((0, 0, -1), (1, 0, 0), "mouth"),
    "barrel": ((0, 0, 1), (1, 0, 0), "back"),
    "square": ((0, 0, 1), (1, 0, 0), "back"),
    "heart": ((0, 0, 1), (0.80902, -0.58779, 0), "mouth"),
    "hex": ((0, 0, 1), (1, 0, 0), "back"),
    "drop": ((0, 0, 1), (-0.79836, -0.60218, 0), "mouth"),
    "squircle": ((0, 0, 1), (1, 0, 0), "back"),
}

STL = np.dtype([("normal", "<f4", 3), ("tri", "<f4", (3, 3)), ("attr", "<u2")])


def read_stl(path):
    data = path.read_bytes()
    count = int.from_bytes(data[80:84], "little")
    if len(data) != 84 + 50 * count:
        raise ValueError(f"{path.name} is not a binary STL")
    return data[:80], np.frombuffer(data, STL, count, 84).copy()


def facet_geometry(tri):
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    double_area = np.linalg.norm(cross, axis=1)
    return cross / np.maximum(double_area, 1e-12)[:, None], double_area / 2


def hole_wall(tri, axis, radius):
    """Area of the largest cylindrical hole wall with this axis and radius."""
    normal, area = facet_geometry(tri)
    side = np.abs(normal @ axis) < 0.02
    # On a hole wall, one radius along the outward normal lands on the hole axis.
    p = tri[side].mean(axis=1) + radius * normal[side]
    u = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
    u /= np.linalg.norm(u)
    cell = np.floor(np.stack([p @ u, p @ np.cross(axis, u)], axis=1) / 0.1).astype(int)
    if not len(cell):
        return 0.0
    cell -= cell.min(axis=0)
    # Per cell: wall area, and the sum of its normals. Around a hole the normals
    # cancel out; on a flat face, which can also fill one cell, they add up.
    hist = np.zeros((*(cell.max(axis=0) + 2), 4))
    weights = np.column_stack([np.ones(len(p)), normal[side]]) * area[side, None]
    np.add.at(hist, (cell[:, 0], cell[:, 1]), weights)
    # Sum 2 x 2 cells so that an axis on a cell border is not split.
    hist = hist[:-1, :-1] + hist[1:, :-1] + hist[:-1, 1:] + hist[1:, 1:]
    wall = hist[..., 0]
    wall[np.linalg.norm(hist[..., 1:], axis=-1) > 0.5 * wall] = 0
    return wall.max()


def has_holes(tri, screw, cable, screw_r):
    return (
        hole_wall(tri, screw, screw_r) > MIN_WALL
        and hole_wall(tri, cable, CABLE_R) > MIN_WALL
    )


def print_rotation(screw, cable, bed):
    """Rotation that puts the chosen side on the bed and the screw to the front (-Y)."""
    if bed == "flat":
        return np.eye(3)
    up = cable - (cable @ screw) * screw
    up *= (1 if bed == "back" else -1) / np.linalg.norm(up)
    return np.array([np.cross(-screw, up), -screw, up])


def orient(path, shape, size, check):
    screw, cable = (np.array(v, float) / np.linalg.norm(v) for v in SHAPES[shape][:2])
    rot = print_rotation(screw, cable, SHAPES[shape][2])
    header, facets = read_stl(path)
    tri = facets["tri"].astype(float)

    if has_holes(tri, rot @ screw, rot @ cable, SCREW_R[size]):
        rot = np.eye(3)
        turned = False
    elif has_holes(tri, screw, cable, SCREW_R[size]):
        turned = True
    else:
        raise ValueError(f"{path.name}: screw and cable holes are not where SHAPES says")

    # Move each distinct vertex once, so facets that share a vertex still do.
    verts, index = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    verts = verts @ rot.T
    low, high = verts.min(axis=0), verts.max(axis=0)
    shift = np.array([(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]])
    on_bed = np.abs(shift).max() < 1e-4
    if not turned and on_bed:
        print(f"{path.name}: already oriented")
        return True
    if check:
        print(f"{path.name}: NOT in print orientation")
        return False
    facets["tri"] = (verts - shift).astype("<f4")[index.reshape(-1)].reshape(-1, 3, 3)
    facets["normal"] = facet_geometry(facets["tri"].astype(float))[0]
    path.write_bytes(header + len(facets).to_bytes(4, "little") + facets.tobytes())
    print(f"{path.name}: {'turned' if turned else 'moved'} onto the bed")
    return True


def main(args):
    check = "--check" in args
    names = [a for a in args if a != "--check"] or list(SHAPES)
    unknown = [n for n in names if n not in SHAPES]
    if unknown:
        raise SystemExit(f"unknown shape: {', '.join(unknown)}")
    results = [
        orient(REPO / f"mon-cheri-{name}-{size}.stl", name, size, check)
        for name in names
        for size in SCREW_R
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
