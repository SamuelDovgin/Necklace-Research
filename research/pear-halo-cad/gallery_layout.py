"""Plan layout of the pink pear halo pendant, in millimetres.

Origin at the rounded base of the centre stone, +Y toward the point, +X to the
viewer's right when the pendant is seen from the front.

The girdle outlines are traced from the supplier's face-up tweezer photographs
of the two actual stones and scaled to the IGI length and width.  Each is a
polar cubic spline about a point on the long axis; see README for the method.

The halo is a bevelled ring: every melee leans outward by TILT about its own
tangent, so plan positions here are girdle centres and plan footprints are
ellipses.  build_solids.py turns this layout into solids.
"""
import csv
import json
import math
from pathlib import Path

import ezdxf
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cad"

HALO_COUNT = 21
OUTLINE_KNOTS = (-90, -55, -20, 10, 35, 55, 70, 81, 90)  # degrees about the axis point

STONES = {
    "104": dict(
        carats="1.04", report="LG846655887", report_date="2026-10-24",
        length=8.75, width=5.23, depth=3.33,
        table=.60, crown=.13, pavilion=.46, total_depth=.637,
        girdle="Medium to slightly thick, faceted", culet="Pointed",
        color="Fancy Vivid Pink", clarity="VS1", fluorescence="Strong",
        melee_diameter=1.20, gap=.35,
        outline=dict(axis=.34776, radii=(.34764, .3437, .31415, .29468, .33044,
                                         .41074, .50048, .5835, .6521)),
    ),
    "151": dict(
        carats="1.51", report="LG825670063", report_date="2026-08-26",
        length=10.19, width=5.81, depth=3.61,
        table=.65, crown=.12, pavilion=.46, total_depth=.621,
        girdle="Medium to thick, faceted", culet="Pointed",
        color="Fancy Vivid Pink", clarity="VVS2", fluorescence="Slight",
        melee_diameter=1.40, gap=.40,
        outline=dict(axis=.33166, radii=(.33168, .32085, .2876, .28938, .33509,
                                         .41656, .5071, .59267, .66835)),
    ),
}

# Setting rules shared by both sizes.
TILT = math.radians(20)   # the halo falls away from the centre stone at this angle
RIM = .18                 # metal outside the melee girdles
BORDER_MARGIN = .05       # flat bright border stops this far short of the melee
PRONG_RATIO = .30         # shared prong diameter / melee diameter
PRONG_OVERLAP = .05       # prong cover on each neighbouring girdle
MIN_MELEE_GAP = .10
CLAW_JUNCTIONS = (2, 7, 10, 13, 18)   # between melee j and j+1, counted clockwise from the top
CLAW_REACH = .153         # claw length over the crown / stone width
# Back frame: one rib behind every claw, one behind the top stone and one
# behind the middle stone of each flank.
RIB_STATIONS = (("melee", 0), ("junction", 2), ("melee", 5), ("junction", 7), ("junction", 10),
                ("junction", 13), ("melee", 16), ("junction", 18))
RIB_WIDTH = .45
FRAME_OPENING = .135      # inner frame opening, inset from the girdle / stone width
FRAME_WIDTH = .45
BACK_RAIL = .40           # width of the outer back rail in plan
BACK_RAIL_INSET = .08     # draft of the cage wall
WINDOW_FILLET = .12
EYE_MELEE = 2             # the eyes stand on the normal through this stone and its mirror
EYE_BORE = 1.25
EYE_WALL = .42
EYE_STANDOFF = .10        # bore edge to the outer wall
AZURE_RATIO = .36         # azure radius at the back of the rail / melee diameter


def stone_outline(spec, samples=1441):
    """Right half of the girdle outline, from the base (0, 0) to the point (0, L)."""
    shape = spec["outline"]
    spline = CubicSpline(np.radians(OUTLINE_KNOTS), shape["radii"],
                         bc_type=((1, 0.0), (2, 0.0)))
    theta = np.linspace(-math.pi/2, math.pi/2, samples)
    radius = spline(theta)
    x = radius * np.cos(theta)
    y = shape["axis"] + radius * np.sin(theta)
    y = (y - y[0]) / (y[-1] - y[0]) * spec["length"]
    x = x / x.max() * spec["width"] / 2
    x[0] = x[-1] = 0.0
    return np.column_stack([x, y])


def mirror(right):
    """Closed counter-clockwise ring from a right half that runs base to point."""
    return np.vstack([right, right[-2:0:-1] * [-1, 1]])


def offset_path(center, offset):
    """Right half of the offset curve, from the top of the point to the base."""
    ring = list(center.buffer(offset, quad_segs=96).exterior.coords)[:-1]
    top = max(range(len(ring)), key=lambda i: ring[i][1])
    if ring[(top + 1) % len(ring)][0] < ring[(top - 1) % len(ring)][0]:
        ring.reverse()
        top = len(ring) - 1 - top
    right = [(0, center.bounds[3] + offset)]
    for point in ring[top:] + ring[:top]:
        if point[0] < 0 and len(right) > 1:
            right.append((0, center.bounds[1] - offset))
            break
        if point[0] > 0:
            right.append(point)
    return np.asarray(right)


def equal_pitch(center, offset, diameter):
    """21 centres on the offset curve with equal chords and one at the top."""
    path = offset_path(center, offset)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]

    def sample(s):
        return np.array([np.interp(s, arc, axis) for axis in path.T])

    def follow(pitch):
        end = 0.0
        locations = [path[0]]
        for _ in range(HALO_COUNT // 2):
            origin = locations[-1]
            steps = np.linspace(end, min(end + 2 * pitch, arc[-1]), 96)
            distances = np.linalg.norm(np.column_stack(
                [np.interp(steps, arc, axis) for axis in path.T]) - origin, axis=1)
            crossings = np.flatnonzero(distances >= pitch)
            if not len(crossings):
                return None
            index = crossings[0]
            end = brentq(lambda s: np.linalg.norm(sample(s) - origin) - pitch,
                         steps[index - 1], steps[index], xtol=1e-12)
            locations.append(sample(end))
        return np.asarray(locations)

    def close_gap(pitch):
        locations = follow(pitch)
        return -pitch if locations is None else 2 * locations[-1, 0] - pitch

    pitch = brentq(close_gap, .65 * diameter, arc[-1] / 9, xtol=1e-11)
    half = follow(pitch)
    return np.concatenate([half, half[:0:-1] * [-1, 1]]), pitch


def unit(vector):
    vector = np.asarray(vector, float)
    return vector / np.linalg.norm(vector)


def outline_frame(center, point):
    """Nearest girdle point and the outward unit normal toward a point in the halo."""
    foot = np.asarray(nearest_points(center.exterior, Point(point))[0].coords[0])
    return foot, unit(np.asarray(point) - foot)


def crossing(curve, start, end):
    """Where the segment from start to end first meets a curve."""
    found = LineString([start, end]).intersection(curve)
    points = [found] if found.geom_type == "Point" else [g for g in found.geoms if g.geom_type == "Point"]
    return np.asarray(min(points, key=lambda p: p.distance(Point(start))).coords[0])


def design(key):
    spec = STONES[key]
    length, width, diameter = spec["length"], spec["width"], spec["melee_diameter"]
    radius = diameter / 2
    cos_t, sin_t = math.cos(TILT), math.sin(TILT)
    right = stone_outline(spec)
    ring = mirror(right)
    center = orient(Polygon(ring))

    def place(gap):
        return equal_pitch(center, gap + radius * cos_t, diameter)

    gap = spec["gap"]
    melee, pitch = place(gap)
    if pitch - diameter < MIN_MELEE_GAP:
        gap = brentq(lambda g: place(g)[1] - diameter - MIN_MELEE_GAP, gap, gap + .7)
        melee, pitch = place(gap)
    assert np.allclose(melee[1:11], melee[:10:-1] * [-1, 1], atol=1e-8)

    def mirrored(index, value):
        """Force exact left-right symmetry on vectors found numerically."""
        return np.asarray(value) * ([-1, 1] if index > HALO_COUNT // 2 else [1, 1])

    feet, normals = [], []
    for i in range(HALO_COUNT):
        source = melee[i] if i <= HALO_COUNT // 2 else melee[HALO_COUNT - i]
        foot, normal = outline_frame(center, source)
        feet.append(mirrored(i, foot))
        normals.append(mirrored(i, normal))
    normals[0], feet[0] = np.array([0.0, 1.0]), np.array([0.0, length])

    def footprint(xy, normal, size):
        """Plan view of a disc leaning outward about its tangent."""
        disc = affinity.scale(Point(0, 0).buffer(size, quad_segs=64), cos_t, 1, origin=(0, 0))
        disc = affinity.rotate(disc, math.degrees(math.atan2(normal[1], normal[0])), origin=(0, 0))
        return affinity.translate(disc, *xy)

    prong_radius = PRONG_RATIO * diameter / 2
    reach = radius + prong_radius - PRONG_OVERLAP
    junctions, prongs = [], []
    for j in range(HALO_COUNT):
        k = (j + 1) % HALO_COUNT
        twin = HALO_COUNT - 1 - j           # the junction mirrored across the long axis
        a, b = (melee[j], melee[k]) if j <= twin else (melee[twin + 1], melee[twin])
        chord = b - a
        middle = (a + b) / 2
        foot, normal = outline_frame(center, middle)
        outward = unit([-chord[1], chord[0]])
        if outward @ normal < 0:
            outward = -outward
        if j > twin:
            middle, foot, normal, outward = (v * [-1, 1] for v in (middle, foot, normal, outward))
        if j == twin:
            middle, foot = middle * [0, 1], foot * [0, 1]
            normal, outward = np.array([0.0, -1.0]), np.array([0.0, -1.0])
        height = math.sqrt(reach**2 - (np.linalg.norm(chord) / 2)**2)
        junctions.append(dict(index=j, pair=[j, k], middle=middle.tolist(), outward=outward.tolist(),
                              girdle_point=foot.tolist(), normal=normal.tolist()))
        for side, sign in (("inner", -1), ("outer", 1)):
            xy = middle + sign * height * cos_t * outward
            prongs.append(dict(xy=xy.tolist(), z=-sign * height * sin_t, pair=[j, k], side=side,
                               junction=j, diameter=2 * prong_radius, outward=outward.tolist()))

    # Outer wall: the offset of the girdle outline below the shoulders, and the
    # tangent hull of the three top stones above them, joined on the second
    # stones' own footprints so the outline stays tangent-continuous.
    rim_offset = gap + (diameter + RIM) * cos_t
    body = center.buffer(rim_offset, quad_segs=96)
    crown = unary_union([footprint(melee[i], normals[i], radius + RIM)
                         for i in (HALO_COUNT - 1, 0, 1)]).convex_hull
    far = 40
    below = Polygon([melee[1] + normals[1] * far, melee[1], melee[-1],
                     melee[-1] + normals[-1] * far, (-far, -far), (far, -far)])
    rim = orient(unary_union([body.intersection(below), crown]).buffer(0))
    assert rim.geom_type == "Polygon" and not rim.interiors
    assert rim.convex_hull.area - rim.area < 2e-3, rim.convex_hull.area - rim.area

    claws = []
    for j in CLAW_JUNCTIONS:
        junction = junctions[j]
        claws.append(dict(junction=j, root=junction["girdle_point"], normal=junction["normal"],
                          inward=(-np.asarray(junction["normal"])).tolist()))

    # Open back: a pear frame around the pavilion, a rail under the outer wall
    # and ribs between them.
    opening_inset = FRAME_OPENING * width
    frame_opening = center.buffer(-opening_inset)
    frame_outline = center.buffer(-(opening_inset - FRAME_WIDTH))
    frame_middle = center.buffer(-(opening_inset - FRAME_WIDTH / 2)).exterior
    rail_outline = rim.buffer(-BACK_RAIL_INSET, quad_segs=96)
    rail_opening = rail_outline.buffer(-BACK_RAIL, quad_segs=96)
    rail_middle = rail_outline.buffer(-BACK_RAIL / 2, quad_segs=96).exterior
    stations = []
    for kind, index in RIB_STATIONS:
        if kind == "melee":
            foot, normal = feet[index], normals[index]
        else:
            foot, normal = (np.asarray(junctions[index][k]) for k in ("girdle_point", "normal"))
        start = crossing(frame_middle, foot, foot - normal * 6)
        end = crossing(rail_middle, foot, foot + normal * 6)
        stations.append(dict(kind=kind, index=index, girdle_point=foot.tolist(), normal=normal.tolist(),
                             start=start.tolist(), end=end.tolist()))
    back = unary_union([frame_outline.difference(frame_opening), rail_outline.difference(rail_opening)]
                       + [LineString([s["start"], s["end"]]).buffer(RIB_WIDTH / 2, cap_style="flat")
                          for s in stations])
    back = orient(back.buffer(WINDOW_FILLET, quad_segs=24).buffer(-WINDOW_FILLET, quad_segs=24))
    assert back.geom_type == "Polygon" and len(back.interiors) == len(stations) + 1, len(back.interiors)
    holes = sorted((Polygon(r) for r in back.interiors), key=lambda p: -p.area)
    windows = holes[1:]

    # Shoulder eyes stand off the outer wall, below the top of the pendant.
    normal = normals[EYE_MELEE]
    on_wall = crossing(rim.exterior, melee[EYE_MELEE], melee[EYE_MELEE] + normal * 6)
    eye_outer = EYE_BORE / 2 + EYE_WALL
    eye_center = on_wall + normal * (EYE_BORE / 2 + EYE_STANDOFF)
    eyes = [dict(xy=(eye_center * [side, 1]).tolist(), outer=eye_outer, inner=EYE_BORE / 2,
                 normal=(normal * [side, 1]).tolist(), wall=(on_wall * [side, 1]).tolist())
            for side in (1, -1)]

    stone_gaps = [footprint(xy, n, radius).distance(center) for xy, n in zip(melee, normals)]
    wall = min(rim.exterior.distance(footprint(xy, n, radius)) for xy, n in zip(melee, normals))
    assert len(prongs) == 2 * HALO_COUNT
    assert min(stone_gaps) >= spec["gap"] - 2e-3, min(stone_gaps)
    assert pitch - diameter >= MIN_MELEE_GAP - 1e-6
    assert wall > RIM * cos_t - 3e-3, wall

    bounds = rim.bounds
    measures = dict(
        center_clearance_min=min(stone_gaps), center_clearance_max=max(stone_gaps),
        melee_clearance=pitch - diameter, pitch=pitch,
        prong_diameter=2 * prong_radius, prong_overlap=PRONG_OVERLAP,
        rim_allowance=RIM, wall_at_melee=wall,
        body_width=bounds[2] - bounds[0], body_height=bounds[3] - bounds[1],
        width_with_eyes=2 * (eyes[0]["xy"][0] + eye_outer),
        eye_bore=EYE_BORE, eye_wall=EYE_WALL, eye_height=eyes[0]["xy"][1],
        rear_window_count=len(windows), rear_window_area_mm2=sorted(w.area for w in windows),
        rear_rib_count=len(stations), rear_rib_width=RIB_WIDTH,
        frame_opening_inset=opening_inset, frame_width=FRAME_WIDTH,
        outline_fill=center.area / (length * width), girdle_perimeter=center.length,
        claw_heights=[junctions[j]["girdle_point"][1] / length for j in CLAW_JUNCTIONS],
    )
    coords = lambda polygon: [list(p) for p in polygon.exterior.coords[:-1]]
    return dict(
        key=key, **{k: v for k, v in spec.items() if k != "outline"},
        diameter=diameter, nominal_gap=spec["gap"], solved_gap=gap, tilt_deg=math.degrees(TILT),
        measures=measures, claw_reach=CLAW_REACH * width, azure_radius=AZURE_RATIO * diameter,
        border_edge=gap - BORDER_MARGIN, rim_offset=rim_offset,
        pear=ring.tolist(), widest_y=float(right[np.argmax(right[:, 0]), 1]),
        rim=coords(rim), melee=melee.tolist(), melee_normals=[n.tolist() for n in normals],
        junctions=junctions, prongs=prongs, claws=claws, eyes=eyes, stations=stations,
        frame_opening=coords(frame_opening), frame_outline=coords(frame_outline),
        rail_outline=coords(rail_outline), rail_opening=coords(rail_opening),
        rear_outline=coords(back), rear_openings=[[list(p) for p in r.coords[:-1]] for r in back.interiors],
    )


def melee_ellipses(space, model, size, layer, flip=1):
    cos_t = math.cos(math.radians(model["tilt_deg"]))
    for (x, y), (nx, ny) in zip(model["melee"], model["melee_normals"]):
        space.add_ellipse((flip * x, y), major_axis=(-ny * size * flip, nx * size), ratio=cos_t,
                          dxfattribs={"layer": layer})


def export_front(model, path):
    doc = ezdxf.new("R2013")
    doc.units = ezdxf.units.MM
    for name, color in [("CENTER_PEAR", 6), ("WHITE_MELEE", 7), ("INNER_SHARED_PRONGS", 4),
                        ("OUTER_SHARED_PRONGS", 5), ("CENTER_CLAW_AXES", 2),
                        ("PT950_FACE_BOUNDARY", 8), ("CHAIN_EYES", 9)]:
        doc.layers.new(name, dxfattribs={"color": color})
    space = doc.modelspace()
    layer = lambda name: {"layer": name}
    space.add_lwpolyline(model["pear"], close=True, dxfattribs=layer("CENTER_PEAR"))
    space.add_lwpolyline(model["rim"], close=True, dxfattribs=layer("PT950_FACE_BOUNDARY"))
    melee_ellipses(space, model, model["diameter"] / 2, "WHITE_MELEE")
    for prong in model["prongs"]:
        space.add_circle(prong["xy"], prong["diameter"] / 2,
                         dxfattribs=layer(prong["side"].upper() + "_SHARED_PRONGS"))
    for claw in model["claws"]:
        root, inward = np.asarray(claw["root"]), np.asarray(claw["inward"])
        space.add_line(root - inward * .45, root + inward * model["claw_reach"],
                       dxfattribs=layer("CENTER_CLAW_AXES"))
    for eye in model["eyes"]:
        for radius in (eye["outer"], eye["inner"]):
            space.add_circle(eye["xy"], radius, dxfattribs=layer("CHAIN_EYES"))
    doc.set_modelspace_vport(18, center=(0, model["length"] / 2))
    doc.saveas(path)
    check = ezdxf.readfile(path)
    assert check.units == ezdxf.units.MM and not check.audit().errors
    assert len(check.modelspace().query("ELLIPSE")) == HALO_COUNT
    assert len(check.modelspace().query("CIRCLE")) == HALO_COUNT * 2 + 4


def export_back(model, path):
    doc = ezdxf.new("R2013")
    doc.units = ezdxf.units.MM
    for name, color in [("REAR_PERIMETER", 7), ("REAR_OPENINGS", 4), ("AZURES", 5), ("CHAIN_EYES", 6)]:
        doc.layers.new(name, dxfattribs={"color": color})
    space = doc.modelspace()
    flip = lambda points: [(-x, y) for x, y in points]  # seen from behind, point up
    space.add_lwpolyline(flip(model["rear_outline"]), close=True, dxfattribs={"layer": "REAR_PERIMETER"})
    for window in model["rear_openings"]:
        space.add_lwpolyline(flip(window), close=True, dxfattribs={"layer": "REAR_OPENINGS"})
    melee_ellipses(space, model, model["azure_radius"], "AZURES", flip=-1)
    for eye in model["eyes"]:
        for radius in (eye["outer"], eye["inner"]):
            space.add_circle((-eye["xy"][0], eye["xy"][1]), radius, dxfattribs={"layer": "CHAIN_EYES"})
    doc.set_modelspace_vport(18, center=(0, model["length"] / 2))
    doc.saveas(path)
    assert not ezdxf.readfile(path).audit().errors


def export_csv(model, path):
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "type", "x_mm", "y_mm", "z_mm", "diameter_mm", "lean_deg",
                         "lean_x", "lean_y", "adjacent_melee"])
        tilt = round(model["tilt_deg"], 2)
        for i, (xy, normal) in enumerate(zip(model["melee"], model["melee_normals"]), 1):
            writer.writerow([f"M{i:02}", "melee", *(round(v, 4) for v in xy), 0, model["diameter"], tilt,
                             *(round(v, 4) for v in normal), ""])
        for i, prong in enumerate(model["prongs"], 1):
            neighbors = " / ".join(f"M{k + 1:02}" for k in prong["pair"])
            writer.writerow([f"P{i:02}", prong["side"] + " shared prong", *(round(v, 4) for v in prong["xy"]),
                             round(prong["z"], 4), round(prong["diameter"], 3), tilt,
                             *(round(v, 4) for v in prong["outward"]), neighbors])
        for i, claw in enumerate(model["claws"], 1):
            pair = model["junctions"][claw["junction"]]["pair"]
            writer.writerow([f"C{i:02}", "center claw root", *(round(v, 4) for v in claw["root"]), "", "", 0,
                             *(round(v, 4) for v in claw["normal"]),
                             " / ".join(f"M{k + 1:02}" for k in pair)])


OUTLINES = ("pear", "rim", "frame_opening", "frame_outline", "rail_outline", "rail_opening", "rear_outline")


def compact(model, tolerance=.0005, places=4):
    """The layout as it is written out: outlines thinned to half a micron, numbers to 0.1 micron."""
    thin = lambda ring: list(Polygon(ring).simplify(tolerance).exterior.coords[:-1])
    model = dict(model, **{name: thin(model[name]) for name in OUTLINES},
                 rear_openings=[thin(ring) for ring in model["rear_openings"]])

    def tidy(value):
        if isinstance(value, float):
            return round(value, places)
        if isinstance(value, dict):
            return {k: tidy(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [tidy(v) for v in value]
        return value
    return tidy(model)


def main():
    OUT.mkdir(exist_ok=True)
    models = []
    for key in STONES:
        model = compact(design(key))
        models.append(model)
        export_front(model, OUT / f"pear-{key}-front.dxf")
        export_back(model, OUT / f"pear-{key}-rear.dxf")
        export_csv(model, OUT / f"pear-{key}-melee.csv")
        print(key, json.dumps({k: (round(v, 4) if isinstance(v, float) else v)
                               for k, v in model["measures"].items()
                               if not isinstance(v, list)}), flush=True)
    (OUT / "layout.json").write_text(json.dumps(models, separators=(",", ":")))


if __name__ == "__main__":
    main()
