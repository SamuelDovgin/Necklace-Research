"""Plan layout of the pink pear halo pendant, in millimetres.

Origin at the rounded base of the centre stone, +Y toward the point, +X to the
viewer's right when the pendant is seen from the front.

pendant.json holds the stones, the setting rules and the list of variants.  A
variant is one stone with one halo; the number of melee, their size and every
other rule can be set for it there.  This script lays each variant out in plan:

    python gallery_layout.py            every variant
    python gallery_layout.py 104-29     the named ones

The girdle outlines are traced from the supplier's face-up tweezer photographs
of the two actual stones and scaled to the IGI length and width.  Each is a
polar cubic spline about a point on the long axis; see README for the method.

Every melee may lean outward about its own tangent, so plan positions here are
girdle centres and plan footprints are ellipses.  The halo may also bow front
to back along the long axis; the plan is the halo before it is bowed, and
build_solids.py carries the solids onto the bow.  The halo's outer edge is
either scalloped, following each stone and dipping to the bead between each
pair, or one smooth curve.  With a lip, the scallops are only the top of the
outer wall, over one smooth band.  build_solids.py turns this layout into solids.
"""
import csv
import json
import math
import sys
from pathlib import Path

import ezdxf
import numpy as np
import shapely
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cad"
SETTINGS = ROOT / "pendant.json"

OUTLINE_KNOTS = (-90, -55, -20, 10, 35, 55, 70, 81, 90)  # degrees about the axis point

# Rules that follow from the settings rather than being set there.
PRONG_OVERLAP = .042      # bead cover on each neighbouring girdle / melee diameter
CLAW_PITCH = .22          # a claw's half-width at the girdle is at most this share of the halo pitch
CLAW_MIN = .23            # ... and at least this, in mm
WINDOW_FILLET = .12
EYE_STANDOFF = .05        # bore of a chain loop to the outer wall
BEAD_SEAT = .04           # metal around the foot of an outer bead on a scalloped edge
BACK_HIDDEN = .05         # the back frame stays at least this far inside every scallop
WINDOW_MIN = .50          # a window between the back's two rings is kept only where it is this wide
BOW_PITCH = 8.0           # degrees: a bow that follows the pear tips its stones no further than this along the long axis
AZURE_RATIO = .36         # azure radius at the back of the rail / melee diameter


def load(path=SETTINGS):
    return json.loads(Path(path).read_text())


def variants(only=(), data=None):
    """The pendants listed in the settings file, each with its stone and its full set of rules."""
    data = data or load()
    found = []
    for entry in data["variants"]:
        setting = data["setting"] | {k: v for k, v in entry.items() if k not in ("id", "stone")}
        unknown = set(setting) - set(data["setting"])
        assert not unknown, f"pendant.json has no setting called {sorted(unknown)}"
        name = entry.get("id") or f"{entry['stone']}-{setting['halo_count']}"
        found.append(dict(id=name, stone=entry["stone"], spec=data["stones"][entry["stone"]], setting=setting))
    names = [v["id"] for v in found]
    assert len(set(names)) == len(names), 'two variants share a name; give one of them an "id"'
    missing = set(only) - set(names)
    assert not missing, f"pendant.json has no variant called {sorted(missing)}"
    return [v for v in found if not only or v["id"] in only]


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


def bow_of(setting, center, length, diameter, margin):
    """The bow: how far behind its flanks the halo sits at each height along the long axis.

    An "arc" is a parabola, level in the middle of the halo and deepest at its two ends.  A
    "contour" follows the pear itself: the halo is furthest forward where the stone is widest and
    falls back as the stone narrows, gently up the taper to the point and in a shorter roll round
    the base.  Either way `bow` is the deepest it goes, as a share of the halo's height.
    """
    tilt = math.radians(setting["lean_deg"])
    reach = margin + (diameter + setting["rim"]) * math.cos(tilt)           # girdle to the halo's outer edge
    low, high = -reach, length + reach
    depth = setting["bow"] * (high - low)
    assert setting["bow_shape"] in ("arc", "contour"), 'bow_shape is "arc" or "contour"'
    if setting["bow_shape"] == "arc" or not depth:
        return dict(shape="arc", depth=depth, middle=length / 2, half=(high - low) / 2)

    # The pear's half-width at each height, with its base and its point stretched out to the
    # centres of the two end stones.  Beyond them the bow carries on at the slope it arrives with.
    outline = np.asarray(center.exterior.coords)
    right = outline[outline[:, 0] >= 0]
    right = right[np.argsort(right[:, 1])]
    belly = right[np.argmax(right[:, 0]), 1]
    centres = margin + diameter / 2 * math.cos(tilt)
    y = np.arange(low - 3, high + 3, .02)
    on_pear = np.where(y < belly, belly * (y + centres) / (belly + centres),
                       belly + (length - belly) * (y - belly) / (length + centres - belly))
    narrower = 1 - np.interp(on_pear, right[:, 1], right[:, 0]) / right[:, 0].max()
    rate = np.gradient(narrower, y)
    inside = np.flatnonzero((on_pear > 0) & (on_pear < length))
    rate[:inside[1]], rate[inside[-2] + 1:] = rate[inside[1]], rate[inside[-2]]
    steepest = math.tan(math.radians(BOW_PITCH))

    def profile(scale):
        slope = -np.clip(scale * rate, -steepest, steepest)
        fall = np.concatenate([[0], np.cumsum((slope[1:] + slope[:-1]) / 2 * np.diff(y))])
        return fall - np.interp(belly, y, fall)

    halo = (y >= low) & (y <= high)
    deepest = lambda scale: -profile(scale)[halo].min()
    assert deepest(50 * depth) > depth, "the bow is too deep to follow the pear at this pitch"
    drop = profile(brentq(lambda scale: deepest(scale) - depth, 0, 50 * depth, xtol=1e-9))
    return dict(shape="contour", depth=depth, belly=float(belly), y=np.round(y, 4).tolist(), drop=np.round(drop, 6).tolist())


def bow_curve(bow):
    """The bow as two functions of the height along the long axis: how far back the halo sits there, and the slope of that."""
    if bow["shape"] == "arc":
        depth, middle, half = bow["depth"], bow["middle"], bow["half"]
        return (lambda y: -depth * ((y - middle) / half)**2), (lambda y: -2 * depth * (y - middle) / half**2)
    curve = CubicSpline(bow["y"], bow["drop"])
    return curve, curve.derivative()


def stone_axes(bow, tilt, points, normals):
    """Unit axes of halo stones at plan points: leaning outward by the tilt, then carried onto the bowed halo."""
    points, normals = np.atleast_2d(points), np.atleast_2d(normals)
    slope = bow_curve(bow)[1](points[:, 1])
    upright = 1 / np.sqrt(1 + slope**2)
    turned = slope * upright
    out, up = math.sin(tilt) * normals, math.cos(tilt)
    return np.column_stack([out[:, 0], upright * out[:, 1] - turned * up, turned * out[:, 1] + upright * up])


def halo_path(center, length, setting, diameter, margin, beyond=0.0):
    """Right half of the curve of melee centres, from the top of the point to the base.

    Seen from the front, every stone keeps the margin from the girdle.  On a bowed halo the stones
    toward the point and the base lean further over, so their centres sit that much closer in.
    `beyond` gives the curve that far outside the centres instead.
    """
    tilt = math.radians(setting["lean_deg"])
    radius = diameter / 2
    if not setting["bow"]:
        return offset_path(center, margin + radius * math.cos(tilt) + beyond)
    path = offset_path(center, margin + radius * math.cos(tilt))
    bow = bow_of(setting, center, length, diameter, margin)
    along = shapely.line_locate_point(center.exterior, shapely.points(path))
    feet = shapely.get_coordinates(shapely.line_interpolate_point(center.exterior, along))
    normals = path - feet
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    for _ in range(3):
        lean = np.einsum("ij,ij->i", stone_axes(bow, tilt, path, normals)[:, :2], normals)
        reach = margin + radius * np.sqrt(1 - lean**2)
        path = feet + normals * reach[:, None]
    path = feet + normals * (reach + beyond)[:, None]
    path[[0, -1], 0] = 0
    return path


def equal_pitch(path, count):
    """`count` centres on a half curve with equal chords and one at the top, and that chord."""
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]

    def sample(s):
        return np.array([np.interp(s, arc, axis) for axis in path.T])

    def follow(pitch):
        end = 0.0
        locations = [path[0]]
        for _ in range(count // 2):
            origin = locations[-1]
            steps = np.linspace(end, min(end + 2.5 * pitch, arc[-1]), 160)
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

    even = arc[-1] / (count / 2)
    pitch = brentq(close_gap, .7 * even, 1.15 * even, xtol=1e-11)
    half = follow(pitch)
    return np.concatenate([half, half[:0:-1] * [-1, 1]]), pitch


def halo_size(center, length, setting):
    """Melee diameter and the margin it takes: by default the largest stock size that closes the halo."""
    count, margin, tight = setting["halo_count"], setting["margin"], setting["min_spacing"]

    def spacing(diameter, gap):
        return equal_pitch(halo_path(center, length, setting, diameter, gap), count)[1] - diameter

    diameter = setting["melee_diameter"]
    if diameter == "stock":
        step = setting["melee_step"]
        widest = margin + setting["margin_tolerance"]
        largest = brentq(lambda d: spacing(d, widest) - tight, .3, 4.0, xtol=1e-6)
        diameter = round(math.floor(largest / step + 1e-6) * step, 6)
    if spacing(diameter, margin) < tight:
        margin = brentq(lambda gap: spacing(diameter, gap) - tight, margin, margin + 3, xtol=1e-9)
    return diameter, margin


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


def design(variant):
    spec, setting = variant["spec"], variant["setting"]
    count = setting["halo_count"]
    assert count % 2 == 1 and count >= 11, "the halo count must be odd and at least 11"
    half_count = count // 2
    length, width = spec["length"], spec["width"]
    tilt = math.radians(setting["lean_deg"])
    cos_t, sin_t = math.cos(tilt), math.sin(tilt)
    right = stone_outline(spec)
    ring = mirror(right)
    center = orient(Polygon(ring))

    diameter, margin = halo_size(center, length, setting)
    radius = diameter / 2
    rim_offset = margin + (diameter + setting["rim"]) * cos_t
    bow = bow_of(setting, center, length, diameter, margin)
    melee, pitch = equal_pitch(halo_path(center, length, setting, diameter, margin), count)
    assert np.allclose(melee[1:half_count + 1], melee[:half_count:-1] * [-1, 1], atol=1e-8)

    def mirrored(index, value):
        """Force exact left-right symmetry on vectors found numerically."""
        return np.asarray(value) * ([-1, 1] if index > half_count else [1, 1])

    feet, normals = [], []
    for i in range(count):
        source = melee[i] if i <= half_count else melee[count - i]
        foot, normal = outline_frame(center, source)
        feet.append(mirrored(i, foot))
        normals.append(mirrored(i, normal))
    normals[0], feet[0] = np.array([0.0, 1.0]), np.array([0.0, length])

    def footprint(xy, normal, size):
        """Plan view of a disc leaning outward about its tangent, as the halo is drawn before it is bowed."""
        disc = affinity.scale(Point(0, 0).buffer(size, quad_segs=64), cos_t, 1, origin=(0, 0))
        disc = affinity.rotate(disc, math.degrees(math.atan2(normal[1], normal[0])), origin=(0, 0))
        return affinity.translate(disc, *xy)

    def seen(xy, normal, size):
        """The same disc as it shows from the front once the halo is bowed."""
        axis = stone_axes(bow, tilt, xy, normal)[0]
        disc = affinity.scale(Point(0, 0).buffer(size, quad_segs=64), axis[2], 1, origin=(0, 0))
        disc = affinity.rotate(disc, math.degrees(math.atan2(axis[1], axis[0])), origin=(0, 0))
        return affinity.translate(disc, *xy)

    prong_radius = setting["bead_ratio"] * diameter / 2
    prong_overlap = PRONG_OVERLAP * diameter
    reach = radius + prong_radius - prong_overlap
    junctions, prongs = [], []
    for j in range(count):
        k = (j + 1) % count
        twin = count - 1 - j              # the junction mirrored across the long axis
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

    # Envelope of the halo: the offset of the girdle outline below the shoulders,
    # and the tangent hull of the three top stones above them, joined on the
    # second stones' own footprints so the outline stays tangent-continuous.
    body = center.buffer(rim_offset, quad_segs=96)
    if setting["bow"]:
        outside = halo_path(center, length, setting, diameter, margin, beyond=(radius + setting["rim"]) * cos_t)
        body = orient(Polygon(mirror(outside[::-1])))
    lobes = [footprint(xy, n, radius + setting["rim"]) for xy, n in zip(melee, normals)]
    crown = unary_union([lobes[i] for i in (count - 1, 0, 1)]).convex_hull
    far = 40
    below = Polygon([melee[1] + normals[1] * far, melee[1], melee[-1],
                     melee[-1] + normals[-1] * far, (-far, -far), (far, -far)])
    envelope = orient(unary_union([body.intersection(below), crown]).buffer(0))
    assert envelope.geom_type == "Polygon" and not envelope.interiors
    assert envelope.convex_hull.area - envelope.area < 5e-3, envelope.convex_hull.area - envelope.area

    # Outer wall.  A smooth edge is that envelope.  A scalloped edge keeps the
    # rim width around every stone and dips between each pair to the foot of
    # their outer bead, so no bare triangle of metal is left between stones.
    assert setting["rim_style"] in ("scalloped", "smooth"), 'rim_style is "scalloped" or "smooth"'
    if setting["rim_style"] == "scalloped":
        fillet = setting["scallop_fillet"]
        grains = [Point(p["xy"]).buffer(prong_radius + BEAD_SEAT, quad_segs=32)
                  for p in prongs if p["side"] == "outer"]
        rim = unary_union([center.buffer(margin + radius * cos_t, quad_segs=96), *lobes, *grains])
        rim = orient(rim.buffer(fillet, quad_segs=24).buffer(-fillet, quad_segs=24))
        assert rim.geom_type == "Polygon" and not rim.interiors
    else:
        rim = envelope
    scallop = max(Point(p).distance(rim.exterior) for p in envelope.exterior.coords)

    # With a lip, the scallops are only the top of the outer wall.  Below them
    # the wall is one smooth band that follows the girdle, inside the deepest
    # dip so that it never shows from the front.
    shallowest = min(Point(p).distance(center) for p in rim.exterior.coords)
    band, band_offset = rim, rim_offset
    if setting["lip_depth"]:
        # The band keeps one distance from the curve of stone centres, which a bow draws in at the two ends.
        centres = Polygon(mirror(halo_path(center, length, setting, diameter, margin)[::-1]))
        dip = min(Point(p).distance(centres) for p in rim.exterior.coords)
        band = orient(centres.buffer(dip - setting["band_inset"], quad_segs=96))
        band_offset = max(Point(p).distance(center) for p in band.exterior.coords)
    assert rim.buffer(1e-6).contains(band)

    # Claws stand in the junction nearest each asked height, with one at the heel.
    at_height = lambda j: junctions[j]["girdle_point"][1] / length
    flank = [min(range(half_count), key=lambda j: abs(at_height(j) - share))
             for share in sorted(setting["claw_positions"], reverse=True)]
    assert len(set(flank)) == len(flank), "two claws fall in the same junction"
    claw_junctions = flank + [half_count] + [count - 1 - j for j in reversed(flank)]
    claw_half = min(max(CLAW_PITCH * pitch, CLAW_MIN), setting["claw_width"] * width / 2)
    claws = []
    for j in claw_junctions:
        junction = junctions[j]
        claws.append(dict(junction=j, root=junction["girdle_point"], normal=junction["normal"],
                          inward=(-np.asarray(junction["normal"])).tolist(), half_width=claw_half))

    # Ribs of the back frame: one behind every claw, one behind the top stone
    # and one in the junction nearest the middle of each flank.
    ribs = [("melee", 0)]
    for upper, lower in zip(flank, flank[1:]):
        ribs += [("junction", upper), ("junction", (upper + 1 + lower) // 2)]
    ribs += [("junction", flank[-1]), ("junction", half_count)]
    ribs += [(kind, count - 1 - i) for kind, i in ribs[1:-1]]
    # Struts carry the back from the solid metal between two halo stones, so
    # the rib behind the top stone gets one in the junction on each side of it.
    posts = [0, count - 1] + [i for kind, i in ribs if kind == "junction"]

    # Flat open back: a pear frame around the pavilion, a rail inside the
    # halo's outline and ribs between them, all in one plane.
    opening_inset = setting["frame_opening"] * width
    frame_width, rail_width, rib_width = setting["frame_width"], setting["back_rail"], setting["rib_width"]
    frame_opening = center.buffer(-opening_inset)
    frame_outline = center.buffer(-(opening_inset - frame_width))
    frame_middle = center.buffer(-(opening_inset - frame_width / 2)).exterior
    # Its outline is a plain offset of the girdle, inside the halo's edge by a share of the halo's
    # width and inside every scallop.
    back_offset = min(rim_offset * (1 - setting["back_inset"]), shallowest - BACK_HIDDEN)
    rail_outline = center.buffer(back_offset, quad_segs=96)
    back_ends = setting["back_ends"] * (length + 2 * rim_offset)
    if back_ends:
        # Drawn in further at the point and the base: what is left of the outline when it is slid that far up and down.
        for slide in (back_ends, -back_ends):
            rail_outline = rail_outline.intersection(affinity.translate(center.buffer(back_offset, quad_segs=96), 0, slide))
        rail_outline = orient(rail_outline.buffer(-.1, quad_segs=24).buffer(.1, quad_segs=24))
    assert rim.buffer(-BACK_HIDDEN + .01).contains(rail_outline), "the halo is too narrow to hide this back"
    rail_opening = rail_outline.buffer(-rail_width, quad_segs=96)
    rail_middle = rail_outline.buffer(-rail_width / 2, quad_segs=96).exterior
    stations = []
    for kind, index in ribs:
        if kind == "melee":
            foot, normal = feet[index], normals[index]
        else:
            foot, normal = (np.asarray(junctions[index][k]) for k in ("girdle_point", "normal"))
        start = crossing(frame_middle, foot, foot - normal * 6)
        end = crossing(rail_middle, start, foot + normal * 6)
        stations.append(dict(kind=kind, index=index, girdle_point=foot.tolist(), normal=normal.tolist(),
                             start=start.tolist(), end=end.tolist()))
    struts = [dict(junction=j, girdle_point=junctions[j]["girdle_point"], normal=junctions[j]["normal"])
              for j in posts]
    back = unary_union([frame_outline.difference(frame_opening), rail_outline.difference(rail_opening)]
                       + [LineString([s["start"], s["end"]]).buffer(rib_width / 2, cap_style="flat")
                          for s in stations])
    back = orient(back.buffer(WINDOW_FILLET, quad_segs=24).buffer(-WINDOW_FILLET, quad_segs=24))
    assert back.geom_type == "Polygon" and 1 < len(back.interiors) <= len(stations) + 1, len(back.interiors)
    # Where the back ring is drawn in onto the pear ring the windows between them narrow, and a
    # window that is nowhere wide enough to cast clean is closed up.
    holes = sorted((Polygon(r) for r in back.interiors), key=lambda p: -p.area)
    windows = [hole for hole in holes[1:] if not hole.buffer(-WINDOW_MIN / 2).is_empty]
    if len(windows) < 4:
        windows = []          # a stray pair is closed too: on a narrow halo the two rings become one
    back = orient(Polygon(back.exterior, [hole.exterior for hole in [holes[0], *windows]]))
    assert len(windows) % 2 == 0, len(windows)

    # A chain loop sits at each shoulder, in a gap between two halo stones and
    # as far in as its bore allows.  Of those gaps it takes the one nearest the
    # asked place, which is given in the pendant's own proportions.  The gap
    # beside the top stone is never used.
    bore = setting["eye_bore"]
    eye_outer = bore / 2 + setting["eye_wall"]
    clear = bore / 2 + EYE_STANDOFF
    bounds = rim.bounds
    body_width, body_height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    drop, spread = setting["eye_place"]

    def loop_in(j):
        between, outward = (np.asarray(junctions[j][k]) for k in ("middle", "outward"))
        out = brentq(lambda t: Point(between + outward * t).distance(rim) - clear, 0, diameter + 2 * clear + 1, xtol=1e-9)
        return between + outward * out

    def misplaced(j):
        x, y = loop_in(j)
        return math.hypot((bounds[3] - y) / body_height / drop - 1, 2 * x / body_width / spread - 1)

    shoulder = min(range(1, half_count), key=misplaced)
    eye_center, normal = loop_in(shoulder), np.asarray(junctions[shoulder]["outward"])
    on_wall = np.asarray(nearest_points(rim.exterior, Point(eye_center))[0].coords[0])
    eyes = [dict(xy=(eye_center * [side, 1]).tolist(), outer=eye_outer, inner=bore / 2,
                 junction=shoulder if side == 1 else count - 1 - shoulder,
                 normal=(normal * [side, 1]).tolist(), wall=(on_wall * [side, 1]).tolist())
            for side in (1, -1)]
    beyond = Point(eye_center).distance(envelope.exterior) * (-1 if envelope.contains(Point(eye_center)) else 1)

    stone_gaps = [seen(xy, n, radius).distance(center) for xy, n in zip(melee, normals)]
    wall = min(rim.exterior.distance(footprint(xy, n, radius)) for xy, n in zip(melee, normals))
    assert len(prongs) == 2 * count
    assert min(stone_gaps) >= margin - 2e-3, min(stone_gaps)
    assert pitch - diameter >= setting["min_spacing"] - 1e-6
    assert wall > setting["rim"] * cos_t - 3e-3, wall

    measures = dict(
        center_clearance_min=min(stone_gaps), center_clearance_max=max(stone_gaps),
        melee_clearance=pitch - diameter, pitch=pitch,
        prong_diameter=2 * prong_radius, prong_overlap=prong_overlap,
        rim_allowance=setting["rim"], wall_at_melee=wall, rim_style=setting["rim_style"], scallop_depth=scallop,
        back_inset=rim_offset - back_offset, back_inset_ends=rim_offset - back_offset + back_ends,
        band_inset=rim_offset - band_offset,
        halo_metal_mm2=rim.area - center.area - count * math.pi * radius**2 * cos_t,
        halo_stone_share=count * math.pi * radius**2 * cos_t / (rim.area - center.area),
        body_width=body_width, body_height=body_height,
        width_with_eyes=2 * (eyes[0]["xy"][0] + eye_outer),
        eye_bore=bore, eye_wall=setting["eye_wall"], eye_outside=2 * eye_outer, eye_projection=beyond + eye_outer,
        eye_gap=shoulder, eye_below_top=bounds[3] - eyes[0]["xy"][1], eye_spacing=2 * eyes[0]["xy"][0],
        rear_window_count=len(windows), rear_window_area_mm2=sorted(w.area for w in windows),
        rear_rib_count=len(stations), rear_rib_width=rib_width, strut_count=len(struts),
        frame_opening_inset=opening_inset, frame_width=frame_width,
        outline_fill=center.area / (length * width), girdle_perimeter=center.length,
        claw_heights=[junctions[j]["girdle_point"][1] / length for j in claw_junctions],
    )
    coords = lambda polygon: [list(p) for p in polygon.exterior.coords[:-1]]
    return dict(
        key=variant["id"], stone=variant["stone"], **{k: v for k, v in spec.items() if k != "outline"},
        setting=setting, count=count, diameter=diameter, margin=margin, spacing=pitch - diameter,
        tilt_deg=setting["lean_deg"], measures=measures,
        claw_reach=setting["claw_reach"] * width, azure_radius=AZURE_RATIO * diameter, rim_offset=rim_offset,
        band_offset=band_offset, back_offset=back_offset, band=coords(band),
        bow=bow,
        pear=ring.tolist(), widest_y=float(right[np.argmax(right[:, 0]), 1]),
        rim=coords(rim), melee=melee.tolist(), melee_normals=[n.tolist() for n in normals],
        junctions=junctions, prongs=prongs, claws=claws, eyes=eyes, stations=stations, struts=struts,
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
    assert len(check.modelspace().query("ELLIPSE")) == model["count"]
    assert len(check.modelspace().query("CIRCLE")) == model["count"] * 2 + 4


def export_back(model, path):
    doc = ezdxf.new("R2013")
    doc.units = ezdxf.units.MM
    for name, color in [("REAR_PERIMETER", 7), ("REAR_OPENINGS", 4), ("HALO_PERIMETER", 8), ("AZURES", 5),
                        ("CHAIN_EYES", 6)]:
        doc.layers.new(name, dxfattribs={"color": color})
    space = doc.modelspace()
    flip = lambda points: [(-x, y) for x, y in points]  # seen from behind, point up
    space.add_lwpolyline(flip(model["rear_outline"]), close=True, dxfattribs={"layer": "REAR_PERIMETER"})
    for window in model["rear_openings"]:
        space.add_lwpolyline(flip(window), close=True, dxfattribs={"layer": "REAR_OPENINGS"})
    space.add_lwpolyline(flip(model["rim"]), close=True, dxfattribs={"layer": "HALO_PERIMETER"})
    melee_ellipses(space, model, model["azure_radius"], "AZURES", flip=-1)
    for eye in model["eyes"]:
        for radius in (eye["outer"], eye["inner"]):
            space.add_circle((-eye["xy"][0], eye["xy"][1]), radius, dxfattribs={"layer": "CHAIN_EYES"})
    doc.set_modelspace_vport(18, center=(0, model["length"] / 2))
    doc.saveas(path)
    assert not ezdxf.readfile(path).audit().errors


def export_csv(model, path):
    """Melee and shared beads where the bowed halo puts them, with how each leans, and the claw roots.

    A stone or bead leans by lean_deg from the viewing axis, toward the plan direction (lean_x, lean_y).
    """
    bow, tilt = model["bow"], math.radians(model["tilt_deg"])
    drop, slope = bow_curve(bow)

    def placed(xy, z, outward):
        """A point built at height z over a plan point of the level halo, as the bow carries it, and its lean."""
        fall = float(slope(xy[1]))
        upright = 1 / math.sqrt(1 + fall**2)
        axis = stone_axes(bow, tilt, xy, outward)[0]
        flat = math.hypot(axis[0], axis[1])
        heading = (axis[:2] / flat).tolist() if flat > 1e-9 else list(outward)
        at = (xy[0], xy[1] - z * fall * upright, float(drop(xy[1])) + z * upright)
        return [*(round(v, 4) for v in at)], round(math.degrees(math.atan2(flat, axis[2])), 2), [round(v, 4) for v in heading]

    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "type", "x_mm", "y_mm", "z_mm", "diameter_mm", "lean_deg",
                         "lean_x", "lean_y", "adjacent_melee"])
        for i, (xy, normal) in enumerate(zip(model["melee"], model["melee_normals"]), 1):
            at, lean, heading = placed(xy, 0, normal)
            writer.writerow([f"M{i:02}", "melee", *at, model["diameter"], lean, *heading, ""])
        for i, prong in enumerate(model["prongs"], 1):
            neighbors = " / ".join(f"M{k + 1:02}" for k in prong["pair"])
            at, lean, heading = placed(prong["xy"], prong["z"], prong["outward"])
            writer.writerow([f"P{i:02}", prong["side"] + " shared prong", *at, round(prong["diameter"], 3), lean,
                             *heading, neighbors])
        for i, claw in enumerate(model["claws"], 1):
            pair = model["junctions"][claw["junction"]]["pair"]
            writer.writerow([f"C{i:02}", "center claw root", *(round(v, 4) for v in claw["root"]), "", "", 0,
                             *(round(v, 4) for v in claw["normal"]),
                             " / ".join(f"M{k + 1:02}" for k in pair)])


OUTLINES = ("pear", "rim", "band", "frame_opening", "frame_outline", "rail_outline", "rail_opening", "rear_outline")


def compact(model, tolerance=.0005, places=4):
    """The layout as it is written out: outlines thinned to half a micron, numbers to 0.1 micron.

    The line of the bow keeps the precision it was solved to, because its slope is taken from it.
    """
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
    return dict(tidy(model), bow=model["bow"])


def main(only=()):
    OUT.mkdir(exist_ok=True)
    listed = [v["id"] for v in variants()]
    store = OUT / "layout.json"
    models = {m["key"]: m for m in json.loads(store.read_text())} if store.exists() else {}
    for variant in variants(only):
        model = compact(design(variant))
        key = model["key"]
        models[key] = model
        export_front(model, OUT / f"pear-{key}-front.dxf")
        export_back(model, OUT / f"pear-{key}-rear.dxf")
        export_csv(model, OUT / f"pear-{key}-melee.csv")
        print(key, f"{model['count']} x {model['diameter']:.2f} mm, margin {model['margin']:.3f}, "
                   f"spacing {model['spacing']:.3f}", json.dumps(
                       {k: (round(v, 4) if isinstance(v, float) else v) for k, v in model["measures"].items()
                        if not isinstance(v, list)}), flush=True)
    store.write_text(json.dumps([models[key] for key in listed if key in models], separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1:])
