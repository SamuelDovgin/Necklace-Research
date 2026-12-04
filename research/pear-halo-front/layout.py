"""Solve and export a symmetric face-up pear halo, in millimeters."""
import csv
import json
import math
from itertools import combinations, pairwise
from pathlib import Path

import ezdxf
import numpy as np
from scipy.optimize import brentq
from shapely.affinity import translate
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "files"
STONES = (
    ("104", "1.04", 8.75, 5.23, 3.33, 1.20, 0.35),
    ("151", "1.51", 10.19, 5.81, 3.61, 1.40, 0.40),
)
PEAR = (
    [(0, 0), (.62, 0), (1, .123), (1, .34)],
    [(1, .34), (1, .557), (.67, .708), (.43, .80)],
    [(.43, .80), (.25, .869), (.12, .95), (0, 1)],
)
OVERLAP = 0.05
OUTER = 0.18
MIN_MELEE_GAP = 0.10
HALO_COUNT = 21


def bezier(controls, count):
    t = np.linspace(0, 1, count)[:, None]
    a, b, c, d = np.asarray(controls)
    return (1-t)**3*a + 3*t*(1-t)**2*b + 3*t*t*(1-t)*c + t**3*d


def inside_point(fraction, right):
    for segment in PEAR:
        if segment[0][1] <= fraction <= segment[-1][1]:
            curve = bezier(segment, 1001)
            return np.interp(fraction, curve[:, 1], curve[:, 0]) * right


def offset_path(center, offset):
    ring = list(center.buffer(offset, quad_segs=48).exterior.coords)[:-1]
    top = max(range(len(ring)), key=lambda i: ring[i][1])
    if ring[(top + 1) % len(ring)][0] < ring[(top - 1) % len(ring)][0]:
        ring.reverse()
        top = len(ring) - 1 - top
    right = [(0, center.bounds[3] + offset)]
    for point in ring[top:] + ring[:top]:
        if point[0] < 0 and len(right) > 1:
            right.append((0, min(y for _, y in ring)))
            break
        if point[0] > 0:
            right.append(point)
    return np.asarray(right)


def equal_pitch(center, offset, diameter):
    path = offset_path(center, offset)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]

    def sample(s):
        return np.array([np.interp(s, arc, axis) for axis in path.T])

    def follow(pitch):
        end = 0.0
        locations = [path[0]]
        for _ in range(HALO_COUNT // 2):
            origin = locations[-1]
            # Select the first chord intersection in the forward direction.
            steps = np.linspace(end, min(end + 2 * pitch, arc[-1]), 64)
            distances = np.linalg.norm(np.column_stack([
                np.interp(steps, arc, axis) for axis in path.T
            ]) - origin, axis=1)
            crossings = np.flatnonzero(distances >= pitch)
            if not len(crossings):
                return None
            index = crossings[0]
            end = brentq(lambda s: np.linalg.norm(sample(s) - origin) - pitch,
                         steps[index - 1], steps[index], xtol=1e-11)
            locations.append(sample(end))
        return np.asarray(locations)

    def close_gap(pitch):
        locations = follow(pitch)
        return -pitch if locations is None else 2 * locations[-1, 0] - pitch

    pitch = brentq(close_gap, 0.65 * diameter, arc[-1] / 9, xtol=1e-10)
    half = follow(pitch)
    return np.concatenate([half, half[:0:-1] * [-1, 1]]), pitch


def claw_footprint(boundary, anchor, length, width):
    normal = np.asarray(anchor)
    tangent = np.array([-normal[1], normal[0]])
    # A polished pointed claw, with the narrow end directed onto the center.
    segments = [
        [(-.49, 0), (-.24, -.28), (.05, -.56), (.35, -.47)],
        [(.35, -.47), (.65, -.39), (.65, .39), (.35, .47)],
        [(.35, .47), (.05, .56), (-.24, .28), (-.49, 0)],
    ]
    outline = np.concatenate([bezier(segment, 24)[:-1] for segment in segments])
    return boundary + outline[:, :1] * length * normal + outline[:, 1:] * width * tangent


def solve(spec):
    key, carats, length, width, depth, diameter, nominal_gap = spec
    radius = diameter / 2
    right = np.concatenate([bezier(segment, 401)[:-1] for segment in PEAR] + [np.array([[0, 1]])])
    profile = np.vstack([right, right[-2:0:-1] * [-1, 1]]) * [width / 2, length]
    center = Polygon(profile)
    melee, pitch = equal_pitch(center, radius + nominal_gap, diameter)
    gap = nominal_gap
    if pitch - diameter < MIN_MELEE_GAP + 0.0001:
        def target(clearance):
            return equal_pitch(center, radius + clearance, diameter)[1] - diameter - MIN_MELEE_GAP - .0001
        gap = brentq(target, nominal_gap, nominal_gap + 0.7)
        melee, pitch = equal_pitch(center, radius + gap, diameter)

    outer = center.buffer(gap + diameter + OUTER, quad_segs=48)
    openings = np.array([nearest_points(center.exterior, Point(xy))[0].coords[0] for xy in melee])
    beads = []
    bead_radius = .15 * diameter
    for i, (a, b) in enumerate(pairwise(np.vstack([melee, melee[0]]))):
        chord = b - a
        inward = np.array([chord[1], -chord[0]]) / np.linalg.norm(chord)
        mid = (a + b) / 2
        height = math.sqrt((radius + bead_radius - OVERLAP)**2 - (np.linalg.norm(chord) / 2)**2)
        for name, location in (("inner", mid + inward * height), ("outer", mid - inward * height)):
            beads.append(dict(xy=location.tolist(), pair=[i, (i + 1) % HALO_COUNT],
                              side=name, diameter=2 * bead_radius))

    profiles = [Polygon(claw_footprint(
        np.array([inside_point(fraction, side) * width/2, fraction * length]), normal, size, breadth
    )) for fraction, side, normal, size, breadth in [
        (.786, 1, (.864, .504), .69, .43), (.786, -1, (-.864, .504), .69, .43),
        (.162, 1, (.81, -.586), .75, .46), (.162, -1, (-.81, -.586), .75, .46),
        (0, 0, (0, -1), .81, .49),
    ]]
    claws = []
    for profile_claw in profiles:
        # Leave a little room from the center setting to the bead heads. Retreat
        # toward the pink stone if the photographed position crowds the halo.
        centroid = np.array(profile_claw.centroid.coords[0])
        normal = centroid - [0, .35 * length]
        normal /= np.linalg.norm(normal)
        for retreat in np.arange(0, .251, .005):
            adjusted = translate(profile_claw, *(-retreat * normal))
            stone_clearance = min(adjusted.distance(Point(xy)) - radius for xy in melee)
            bead_clearance = min(adjusted.distance(Point(b["xy"])) - bead_radius for b in beads)
            if min(stone_clearance, bead_clearance) >= .025:
                claws.append(np.asarray(adjusted.exterior.coords)[:-1].tolist())
                break
        else:
            raise ValueError("The center claw crowds the halo")

    side_point = np.asarray(nearest_points(outer.exterior, Point(width, .94 * length))[0].coords[0])
    outward = np.array([.79, .613])
    ring_center = side_point + outward * .46
    rings = [
        dict(xy=[s * ring_center[0], ring_center[1]], outer=.64, inner=.39)
        for s in (-1, 1)
    ]

    stone_edge_gap = [Point(xy).distance(center) - radius for xy in melee]
    bead_center = min(Point(b["xy"]).distance(center) - bead_radius for b in beads)
    bead_bead = min(math.dist(a["xy"], b["xy"]) - 2 * bead_radius for a, b in combinations(beads, 2))
    bead_other = min(math.dist(b["xy"], xy) - bead_radius - radius
                     for b in beads for i, xy in enumerate(melee) if i not in b["pair"])
    overlaps = [radius + bead_radius - math.dist(b["xy"], melee[i]) for b in beads for i in b["pair"]]
    contacts = [0] * HALO_COUNT
    for b in beads:
        for i in b["pair"]:
            contacts[i] += 1
    assert len(beads) == 42 and contacts == [4] * HALO_COUNT
    assert min(stone_edge_gap) >= nominal_gap - 1e-5
    assert abs(max(overlaps) - OVERLAP) < 1e-9 and abs(min(overlaps) - OVERLAP) < 1e-9
    assert min(bead_center, bead_bead, bead_other) > 0
    assert min(math.dist(a, b) for a, b in combinations(melee, 2)) - diameter >= MIN_MELEE_GAP
    assert np.allclose(melee[1:11], melee[:10:-1] * [-1, 1], atol=1e-8)
    assert all(center.intersects(Polygon(claw)) for claw in claws)
    assert all(outer.distance(Point(ring["xy"])) < ring["outer"] for ring in rings)

    measures = dict(
        center_clearance_min=min(stone_edge_gap), center_clearance_max=max(stone_edge_gap),
        melee_clearance=pitch-diameter, pitch=pitch, bead_diameter=2*bead_radius,
        bead_overlap=OVERLAP, bead_to_center=bead_center, bead_to_bead=bead_bead,
        bead_to_unrelated_melee=bead_other, rim_allowance=OUTER,
        body_width=outer.bounds[2]-outer.bounds[0], body_height=outer.bounds[3]-outer.bounds[1],
        width_with_rings=2 * max(outer.bounds[2], ring_center[0] + rings[0]["outer"]),
    )
    return dict(
        key=key, carats=carats, length=length, width=width, depth=depth,
        diameter=diameter, nominal_gap=nominal_gap, solved_gap=gap, measures=measures,
        pear=center.exterior.coords[:-1], rim=outer.exterior.coords[:-1],
        melee=melee.tolist(), openings=openings.tolist(), beads=beads, claws=claws, rings=rings,
    )


def export_dxf(model, path):
    doc = ezdxf.new("R2013")
    doc.units = ezdxf.units.MM
    for name, color in [
        ("CENTER_PEAR", 6), ("WHITE_MELEE", 7), ("INNER_SHARED_PRONGS", 4),
        ("OUTER_SHARED_PRONGS", 5), ("CENTER_CLAWS", 2), ("PT950_FACE_BOUNDARY", 8),
        ("CHAIN_ATTACHMENTS", 9),
    ]:
        doc.layers.new(name, dxfattribs={"color": color})
    ms = doc.modelspace()
    key = lambda layer: {"layer": layer}
    ms.add_lwpolyline(model["pear"], close=True, dxfattribs=key("CENTER_PEAR"))
    ms.add_lwpolyline(model["rim"], close=True, dxfattribs=key("PT950_FACE_BOUNDARY"))
    for xy in model["melee"]:
        ms.add_circle(xy, model["diameter"] / 2, dxfattribs=key("WHITE_MELEE"))
    for b in model["beads"]:
        ms.add_circle(b["xy"], b["diameter"]/2, dxfattribs=key(b["side"].upper() + "_SHARED_PRONGS"))
    for outline in model["claws"]:
        ms.add_lwpolyline(outline, close=True, dxfattribs=key("CENTER_CLAWS"))
    for ring in model["rings"]:
        for radius in (ring["outer"], ring["inner"]):
            ms.add_circle(ring["xy"], radius, dxfattribs=key("CHAIN_ATTACHMENTS"))
    doc.set_modelspace_vport(16, center=(0, model["length"]/2))
    doc.saveas(path)
    verified = ezdxf.readfile(path)
    assert verified.units == ezdxf.units.MM and not verified.audit().errors
    assert len(verified.modelspace().query("CIRCLE")) == 67


def export_csv(model, path):
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "type", "x_mm", "y_mm", "diameter_mm", "adjacent_melee"])
        for i, xy in enumerate(model["melee"], 1):
            writer.writerow([f"M{i:02}", "melee", *xy, model["diameter"], ""])
        for i, bead in enumerate(model["beads"], 1):
            neighbors = " / ".join(f"M{k+1:02}" for k in bead["pair"])
            writer.writerow([f"P{i:02}", bead["side"], *bead["xy"], bead["diameter"], neighbors])


def main():
    OUT.mkdir(exist_ok=True)
    models = [solve(spec) for spec in STONES]
    for model in models:
        stem = OUT / f"pear-{model['key']}"
        export_dxf(model, stem.with_suffix(".dxf"))
        export_csv(model, stem.with_suffix(".csv"))
        print(model["carats"], model["measures"])
    (OUT / "front-geometry.json").write_text(json.dumps(models, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
