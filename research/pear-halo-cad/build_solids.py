"""Solid model of the pendant: stones, Pt950 parts, fit checks and STL, in millimetres.

X to the viewer's right, Y toward the point, Z toward the viewer.  Z = 0 is the
level of the melee girdle centres.  Builds every variant in pendant.json, or
the ones named:

    python build_solids.py
    python build_solids.py 106-29
"""
import json
import math
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import manifold3d as mf
import numpy as np
from scipy.optimize import brentq
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

import gallery_layout as layout

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cad"
BUILD = OUT / "build"
DIAMOND_MG_MM3 = 3.52
PT950RU_MG_MM3 = 20.7

# Round brilliant envelope per unit diameter, matching the JewelCraft asset:
# 57% table, 14.8% crown, 2.7% girdle, 43.1% pavilion.
ROUND = dict(table_r=.285, star_r=.3724, star_z=.1342, table_z=.17477,
             girdle=.027, break_r=.0974, break_z=-.35328, culet_z=-.43082)

# Centre stone facet stations, as ray angles from the culet axis.
STATIONS = (270, 315, 0, 50, 90, 130, 180, 225)
CULET_AT = .37            # culet position along the length, from the round end
STAR = .7255              # star tip height / crown height
BREAK = .35               # depth of the pavilion break / pavilion depth
LOWER = .88               # lower girdle facet depth / break depth

# Halo rail, as multiples of the melee diameter.
DECK = -.10               # rail top under the melee girdles, along the stone axis
RAIL = .50                # rail thickness along the stone axis
RAIL_MIN = .55            # mm: the rail is never thinner than this, however small the melee
DRILL = .25               # through-hole radius
AZURE_PAST = .30          # mm the azure cut runs past the back of the rail
PRONG_ROOT = .35          # prong start below the girdle
PRONG_ABOVE_TABLE = .04   # mm

# Centre seat.  The pear rests on a cone cut by the stone itself into the inner
# edge of the halo rail, below a flat land that runs in under its girdle.
SEAT_DROP = .38           # mm: height of that cone
SEAT_MAX = .105           # x width: the seat reaches at most this far in under the stone
LAND = .15                # mm of metal left under the seat
POINT_RELIEF = .18        # mm radius: the seat is opened up under the keel at the point
SEAT_LAP = .15            # mm the bowed halo ring runs in under the level seat ring, so the two are one piece
SEAT_GAP = .03            # mm: however far the pear is seated back, its girdle stays this far above the land beside it
BOW_STEP = .25            # mm: solids are divided this finely before they are bowed
SEAT_WALL_MIN = .05       # mm: a halo seat comes no closer than this to the outside of the halo's wall

# Gallery.
STRUT_INSET = .02         # the gallery bars meet the halo all but flush with its smooth band
STRUT_DEPTH = .36         # mm, measured across the rail
FOOT_BELOW = .03          # mm: a level foot stands this far behind the deepest point of the bowed band
SLOT_MIN = .35            # smallest open gap allowed between the halo and the flat back
SLANT_MAX = 68            # degrees: a gallery bar leans in no further than this from upright
BAR_APART = .40           # mm: the pair of bars beside the top stone share one foot if theirs would stand closer than this
FORK_CLEAR = .30          # mm: a web fills the fork between that pair up to where they stand this far apart
EDGE = .10                # edge radius on the back frame
EYE_FILLET = .16          # mm radius where a chain eye meets the halo's outer wall
SLIVER = 2e-4             # mm: shorter edges left by the booleans are collapsed
WELD = 1e-4               # mm: vertices closer than this are written as one
WELD_MOST = 4e-4          # mm: the reach is doubled up to this where a finer fold keeps the written surface from closing
WEB_TOLERANCE = .002      # mm the lighter mesh for the web viewer may move from the solid


def unit(vector):
    vector = np.asarray(vector, float)
    return vector / np.linalg.norm(vector)


def rail_thickness(d):
    """Thickness of the halo rail along the stone axis."""
    return max(RAIL * d, RAIL_MIN)


def seat_lip(model):
    """Metal left at the top of the rail between a melee seat and the outer wall, where the stone comes nearest the edge."""
    run = (.5 - ROUND["break_r"]) / (-ROUND["girdle"] / 2 - ROUND["break_z"])   # pavilion radius lost per unit of depth
    lost = (-DECK - ROUND["girdle"] / 2) * run * model["diameter"]
    return lost - model["setting"]["seat_clearance"] + model["setting"]["rim"]


def ring_of(polygon, tolerance=.0015):
    polygon = orient(polygon.simplify(tolerance, preserve_topology=True))
    return np.asarray(polygon.exterior.coords)[:-1]


def section(polygon, tolerance=.0015):
    """Cross-section with holes from a shapely polygon."""
    polygon = orient(polygon.simplify(tolerance, preserve_topology=True))
    rings = [polygon.exterior, *polygon.interiors]
    return mf.CrossSection([np.asarray(r.coords)[:-1].tolist() for r in rings])


def prism(shape, z0, z1):
    if isinstance(shape, Polygon):
        shape = section(shape)
    elif not isinstance(shape, mf.CrossSection):
        shape = mf.CrossSection([np.asarray(shape, float).tolist()])
    return mf.Manifold.extrude(shape, z1 - z0).translate((0, 0, z0))


def loft(*sections):
    """Convex hull through planar rings; exact for convex outlines."""
    points = np.vstack([np.column_stack([np.asarray(ring, float), np.full(len(ring), z)])
                        for ring, z in sections])
    return mf.Manifold.hull_points(points)


def union(shapes):
    shapes = [s for s in shapes if not s.is_empty()]
    return mf.Manifold.batch_boolean(shapes, mf.OpType.Add) if len(shapes) > 1 else shapes[0]


def without_specks(shape, smallest=1e-5):
    """Drop the zero-volume slivers that booleans leave on touching faces."""
    return union([piece for piece in shape.decompose() if piece.volume() > smallest])


def revolve(profile, segments=48):
    return mf.Manifold.revolve(mf.CrossSection([np.asarray(profile, float).tolist()]), segments)


def ellipsoid(center, radii, segments=24):
    return mf.Manifold.sphere(1.0, segments).scale(tuple(radii)).translate(tuple(center))


def chain(shapes):
    """Hull each neighbouring pair and join the links."""
    return union([mf.Manifold.batch_hull([a, b]) for a, b in zip(shapes, shapes[1:])])


def leaning_frame(xy, z, normal, tilt):
    """3 x 4 placement whose Z axis leans outward along a plan normal."""
    n = np.array([normal[0], normal[1], 0.0])
    up = np.array([0.0, 0.0, 1.0])
    axis = math.sin(tilt) * n + math.cos(tilt) * up
    out = math.cos(tilt) * n - math.sin(tilt) * up
    return np.column_stack([out, np.cross(axis, out), axis, [xy[0], xy[1], z]])


def upright_frame(xy, z, normal):
    """3 x 4 placement with X along a plan normal and Z up."""
    return np.column_stack([[normal[0], normal[1], 0], [-normal[1], normal[0], 0], [0, 0, 1],
                            [xy[0], xy[1], z]])


def bend(lv, shape, hang=False):
    """Carry a solid built on a flat halo onto the bowed one.

    Plan positions at the level of the melee girdles stay where the layout put them.  Everything
    above and below stands along the normal of the bowed surface, as the stones do.  With `hang`,
    whatever was built below the foot of the band falls straight from there to the level foot
    instead: a millimetre below the band on the flat is the level foot itself.
    """
    if not lv.bow:
        return shape

    def move(points):
        y, z = points[:, 1], points[:, 2]
        slope = lv.slope(y)
        upright = 1 / np.sqrt(1 + slope**2)
        if hang:
            fallen = np.clip(lv.band_bottom - z, 0, 1)
            z = np.maximum(z, lv.band_bottom)
        height = lv.drop(y) + z * upright
        if hang:
            height = height + fallen * (lv.foot - height)
        return np.column_stack([points[:, 0], y - z * slope * upright, height])
    return shape.refine_to_length(BOW_STEP).warp_batch(move)


def lower(lv, shape):
    """Drop a solid by the bow at each point, without leaning it."""
    if not lv.bow:
        return shape
    return shape.refine_to_length(BOW_STEP).warp_batch(lambda points: points + np.column_stack(
        [np.zeros((len(points), 2)), lv.drop(points[:, 1])]))


def carried(lv, shape, xy):
    """A small solid built on the flat halo, carried rigidly onto the bowed one at a plan point."""
    if not lv.bow:
        return shape
    there = bent_frame(lv, np.column_stack([np.eye(3), [xy[0], xy[1], 0.0]]))
    return shape.translate((-xy[0], -xy[1], 0)).transform(there)


def bent_frame(lv, frame):
    """A placement on the flat halo, carried rigidly onto the bowed one."""
    if not lv.bow:
        return frame
    x, y, z = frame[:, 3]
    slope = lv.slope(y)
    c = 1 / math.sqrt(1 + slope**2)
    s = slope * c
    turn = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    return np.column_stack([turn @ frame[:, :3], [x, y - z * s, lv.drop(y) + z * c]])


# --------------------------------------------------------------------------- levels

def levels(model):
    setting = model["setting"]
    d, width = model["diameter"], model["width"]
    tilt = math.radians(model["tilt_deg"])
    sin_t, cos_t, tan_t = math.sin(tilt), math.cos(tilt), math.tan(tilt)
    centre_rho = model["margin"] + d / 2 * cos_t
    deck_rho, deck_z = centre_rho + DECK * d * sin_t, DECK * d * cos_t
    deck = lambda rho: deck_z - tan_t * (rho - deck_rho)
    thick = rail_thickness(d) / cos_t                 # of the rail, measured upright
    under = lambda rho: deck(rho) - thick
    lip = deck(0)             # the rail runs in flat under the pear's girdle at this level
    melee_top = (ROUND["table_z"] * cos_t + ROUND["table_r"] * sin_t) * d
    bow = model["bow"]
    drop, slope = layout.bow_curve(bow)
    # The pear stands proud of the stones on its flanks, less the share of the bow it is seated back by to meet
    # the stones at its point and base.  Its girdle always stays clear of the land beside it.
    girdle_z = max(melee_top + setting["stone_lift"] - setting["stone_sink"] * bow["depth"],
                   lip + setting["seat_clearance"] + SEAT_GAP)
    crown, pavilion = model["crown"] * width, model["pavilion"] * width
    girdle = model["depth"] - crown - pavilion
    # The outer wall: scalloped down to the foot of the rail, or a scalloped lip over a smooth band.
    rim_rho, band_rho = model["rim_offset"], model["band_offset"]
    lip_drop = setting["lip_depth"] * d / cos_t       # of the lip, measured upright
    wall_top, band_bottom = deck(rim_rho), under(band_rho)
    band_top = deck(band_rho) - lip_drop if lip_drop else wall_top
    # The foot of the band bows with the stones, or a wall under it carries it down to one level.
    assert setting["band_foot"] in ("bowed", "level"), 'band_foot is "bowed" or "level"'
    foot, hang = None, (0.0, 0.0)
    if bow["depth"] and setting["band_foot"] == "level":
        along = np.asarray(model["band"])[:, 1]
        bowed = drop(along) + band_bottom / np.sqrt(1 + slope(along)**2)
        foot = float(bowed.min()) - FOOT_BELOW
        hang = (float(bowed.min()) - foot, float(bowed.max()) - foot)
    # The flat back clears the culet.  Where a gallery gap is asked it also stays that far behind the foot of the
    # band: its level foot, or on a bowed one the foot at the flanks.
    back_top = girdle_z - pavilion - setting["culet_cover"] + setting["back_thickness"]
    if setting["gallery_gap"]:
        back_top = min(back_top, (band_bottom if foot is None else foot) - setting["gallery_gap"] * width)
    back_bottom = back_top - setting["back_thickness"]
    return SimpleNamespace(
        d=d, tilt=tilt, sin_t=sin_t, cos_t=cos_t, centre_rho=centre_rho, deck=deck, under=under, thick=thick,
        lip=lip, melee_top=melee_top, girdle_z=girdle_z, crown=crown, pavilion=pavilion, girdle=girdle,
        table_z=girdle_z + girdle + crown, culet_z=girdle_z - pavilion, rim_rho=rim_rho, band_rho=band_rho,
        lip_drop=lip_drop, wall_top=wall_top, band_top=band_top, band_bottom=band_bottom,
        back_bottom=back_bottom, back_top=back_top,
        collar_bottom=min(under(0) - .03, lip - SEAT_DROP - LAND), foot=foot, hang=hang,
        slot=(band_bottom if foot is None else foot) - back_top,
        open_least=(band_bottom - bow["depth"] if foot is None else foot) - back_top,
        bow=bow["depth"], drop=drop, slope=slope,
        clear=setting["seat_clearance"], low=back_bottom - 2, high=girdle_z + girdle + crown + 2,
        scale=width / 5.23)


# --------------------------------------------------------------------------- stones

def pear_facets(model, bulge):
    """Facet planes of a pear brilliant on the traced girdle, girdle bottom at z = 0.

    Table, crown height, girdle and pavilion depth are the IGI figures.  The
    pavilion has a steeper tier under the girdle and shallower mains to the
    pointed culet; `bulge` is how far the mains would overshoot the girdle.
    """
    length, width, depth = model["length"], model["width"], model["depth"]
    crown, pavilion = model["crown"] * width, model["pavilion"] * width
    girdle = depth - crown - pavilion
    ring = np.asarray(model["pear"])
    outline = Polygon(ring)
    axis = np.array([0.0, CULET_AT * length])

    def station(degrees):
        angle = math.radians(degrees)
        ray = LineString([axis, axis + 30 * np.array([math.cos(angle), math.sin(angle)])])
        point = np.asarray(ray.intersection(outline.exterior).coords[0])
        if degrees in (90, 270):
            return point, np.array([-1.0, 0.0]) if degrees == 90 else np.array([1.0, 0.0])
        along = outline.exterior.project(Point(point))
        before = np.asarray(outline.exterior.interpolate(along - 1e-3).coords[0])
        after = np.asarray(outline.exterior.interpolate(along + 1e-3).coords[0])
        return point, unit(after - before)

    def between(a, b):
        return ((a + (b if b > a else b + 360)) / 2) % 360

    mains = [station(a) for a in STATIONS]
    halves = [station(between(a, b)) for a, b in zip(STATIONS, STATIONS[1:] + STATIONS[:1])]
    table_scale = model["table"] * (width / 2) / station(0)[0][0]
    z_top, z_table, z_break, z_culet = girdle, girdle + crown, -BREAK * pavilion, -pavilion
    inside = np.array([*axis, girdle / 2])
    lift = lambda xy, z: np.array([xy[0], xy[1], z])

    def through(p, q, r):
        normal = unit(np.cross(q - p, r - p))
        if normal @ (inside - p) > 0:
            normal = -normal
        return normal, normal @ p

    def tangent_plane(p, q, tangent):
        return through(p, q, p + lift(tangent, 0))

    def ridge(a, b, z):
        (na, da), (nb, db) = a, b
        xy = np.linalg.solve([na[:2], nb[:2]], [da - na[2] * z, db - nb[2] * z])
        return lift(xy, z)

    culet = lift(axis, z_culet)
    bezels, tiers, lower_mains = [], [], []
    for point, tangent in mains:
        table_corner = lift(axis + table_scale * (point - axis), z_table)
        bezels.append(tangent_plane(table_corner, lift(point, z_top), tangent))
        lower_mains.append(tangent_plane(culet, lift(axis + bulge * (point - axis), 0), tangent))
        knee = lift(axis + bulge * (1 - BREAK) * (point - axis), z_break)
        tiers.append(tangent_plane(lift(point, 0), knee, tangent))
    planes = [(np.array([0, 0, 1.0]), z_table), *bezels, *tiers, *lower_mains]
    for k in range(8):
        n = (k + 1) % 8
        star = ridge(bezels[k], bezels[n], z_top + STAR * crown)
        corner_k = lift(axis + table_scale * (mains[k][0] - axis), z_table)
        corner_n = lift(axis + table_scale * (mains[n][0] - axis), z_table)
        planes.append(through(corner_k, corner_n, star))
        low = ridge(tiers[k], tiers[n], LOWER * z_break)
        half = halves[k][0]
        for m in (k, n):
            planes.append(through(star, lift(mains[m][0], z_top), lift(half, z_top)))
            planes.append(through(low, lift(mains[m][0], 0), lift(half, 0)))
    return SimpleNamespace(outline=outline, planes=planes, table=z_table, culet=z_culet,
                           girdle=girdle, crown=crown, pavilion=pavilion, axis=axis, bulge=bulge)


def pear_solid(facets, grow=0.0):
    outline = facets.outline.buffer(grow, quad_segs=8) if grow else facets.outline
    solid = prism(ring_of(outline, .0008), facets.culet - 1, facets.table + 1)
    for normal, distance in facets.planes:
        solid = solid.trim_by_plane(tuple(-normal), -(distance + grow))
    return solid


def facet_height(facets, side):
    """Height of the crown (side = 1) or pavilion (side = -1) over a plan point."""
    normals = np.array([n for n, _ in facets.planes if side * n[2] > 1e-6])
    offsets = np.array([d for n, d in facets.planes if side * n[2] > 1e-6])

    def height(xy):
        z = (offsets - normals[:, :2] @ np.asarray(xy, float)) / normals[:, 2]
        return z.min() if side > 0 else z.max()
    return height


def carats(shape):
    return shape.volume() * DIAMOND_MG_MM3 / 200


SOLVED = {}


def center_stone(model):
    """Solve the pavilion bulge so the modelled stone weighs its IGI carat weight."""
    if model["stone"] not in SOLVED:
        SOLVED[model["stone"]] = solve_stone(model)
    return SOLVED[model["stone"]]


def solve_stone(model):
    target = float(model["carats"])
    weigh = lambda bulge: carats(pear_solid(pear_facets(model, bulge)))
    bulge = brentq(lambda b: weigh(b) - target, 1.0, 1 / (1 - BREAK) - .02, xtol=1e-5)
    facets = pear_facets(model, bulge)
    half = model["width"] / 2
    info = dict(
        carats_igi=target, carats_modelled=carats(pear_solid(facets)), carats_flat_pavilion=weigh(1.0),
        pavilion_bulge=bulge, girdle_mm=facets.girdle, crown_mm=facets.crown, pavilion_mm=facets.pavilion,
        crown_angle_deg=math.degrees(math.atan2(facets.crown, half * (1 - model["table"]))),
        upper_pavilion_angle_deg=math.degrees(math.atan2(BREAK * facets.pavilion,
                                                         half * (1 - bulge * (1 - BREAK)))),
        lower_pavilion_angle_deg=math.degrees(math.atan2(facets.pavilion, half * bulge)),
        culet_from_base_mm=CULET_AT * model["length"], facets=len(facets.planes) + 1)
    return facets, info


def round_profile(d, grow=0.0):
    r = ROUND
    half = np.array([(0, r["culet_z"]), (r["break_r"], r["break_z"]), (.5, 0), (.5, r["girdle"]),
                     (r["star_r"], r["star_z"]), (r["table_r"], r["table_z"]), (0, r["table_z"])]) * d
    if not grow:
        return half
    grown = Polygon(np.vstack([half, half[-2:0:-1] * [-1, 1]])).buffer(grow, quad_segs=6)
    return np.asarray(orient(grown.intersection(box(0, -9, 9, 9))).exterior.coords)[:-1]


def seat_cutter(model):
    """A melee with its clearance, drill hole and azure, girdle centre at the origin."""
    d = model["diameter"]
    floor = DECK * d - rail_thickness(d)
    azure, drill = model["azure_radius"], DRILL * d
    hole = revolve([(0, floor - AZURE_PAST), (azure, floor - AZURE_PAST), (azure, floor),
                    (drill, floor + azure - drill), (drill, -.2 * d), (0, -.2 * d)])
    return revolve(round_profile(d, model["setting"]["seat_clearance"])) + hole


def prong_solid(model):
    d, radius = model["diameter"], model["prongs"][0]["diameter"] / 2
    top = ROUND["table_z"] * d + PRONG_ABOVE_TABLE
    dome = [(radius * math.cos(a), top - .8 * radius * (1 - math.sin(a)))
            for a in np.linspace(0, math.pi / 2, 7)[:-1]]
    return revolve([(0, -PRONG_ROOT * d), (radius, -PRONG_ROOT * d), *dome, (0, top)], 28)


# --------------------------------------------------------------------------- metal

def largest(shape):
    """The biggest polygon of a shapely result."""
    return max(shape.geoms, key=lambda p: p.area) if hasattr(shape, "geoms") else shape


def seat_opening(model, lv, stone_cut):
    """Plan shape of the hole under the centre stone.

    The seat is a cone SEAT_DROP high, so the hole follows the pavilion where it has sunk that
    far below the land.  Where the pavilion is shallower the hole stops SEAT_MAX inside the
    girdle, and it is opened up under the keel so that nothing bears on the stone's point.
    """
    level = stone_cut.slice(lv.lip - SEAT_DROP).to_polygons()
    follows = max((Polygon(ring) for ring in level), key=lambda p: p.area).buffer(-.01)
    widest = Polygon(model["pear"]).buffer(-SEAT_MAX * model["width"])
    tip = max(widest.exterior.coords, key=lambda p: p[1])
    return largest(unary_union([follows, widest, Point(tip).buffer(POINT_RELIEF, quad_segs=12)]))


def outer_wall(model, lv, top):
    """Everything inside the halo's outer wall, up to `top`.

    The wall is the scalloped outline all the way down, or a scalloped lip of that outline over
    a smooth band that stands inside every dip.
    """
    wall = prism(Polygon(model["rim"]), lv.low + .5, top)
    if not lv.lip_drop:
        return wall
    return prism(Polygon(model["band"]), lv.low + .5, top) + (wall - under_rail(model, lv, lv.thick - lv.lip_drop))


def halo_rail(model, lv, opening):
    """Bevelled ring that carries the melee, and the seat ring under the pear that it joins.

    The ring is built on the flat and then bowed, with the wall of a level foot under its band if
    one is asked.  The seat ring stays level under the pear's girdle and only its foot follows the
    bow, so where the halo drops away at the point and the base it stands above the deck as a low
    wall, hidden under the stone.
    """
    outline = Polygon(model["pear"])
    ring = lambda rho: ring_of(outline.buffer(rho, quad_segs=48))
    far = lv.rim_rho + .8
    top = loft((ring(0), lv.lip), (ring(far), lv.deck(far)), (ring(far), lv.low))
    blank = top ^ outer_wall(model, lv, lv.lip + 1)
    seat_ring = prism(ring(0), lv.low - 1, lv.lip + 1)
    halo = blank - under_rail(model, lv) - prism(ring(-SEAT_LAP), lv.low - 1, lv.lip + 1)
    below_seat = prism(ring(.001), lv.low - 1, lv.collar_bottom)
    collar = (blank ^ seat_ring) - lower(lv, below_seat)
    if lv.foot is not None:
        halo = halo + foot_wall(model, lv)
    return (bend(lv, halo, hang=lv.foot is not None) + collar) - prism(opening, lv.low - 1, lv.lip + 1)


def foot_wall(model, lv):
    """On the flat: the wall that gives the smooth band of a bowed halo a level foot.

    The band's own foot bows with the stones.  This wall hangs from it down to one level, so that
    from the side the halo ends in a straight edge and every gallery bar meets it at one height.
    It stands flush under the band's outer face and is as deep across the rail as the bars are.
    Built a millimetre deep; bend() hangs it to the level.
    """
    band = Polygon(model["band"])
    inside = band.buffer(-(STRUT_INSET + STRUT_DEPTH + .02), quad_segs=48)
    wall = Polygon(band.exterior.coords, [inside.exterior.coords])     # the band's own ring, so the faces are one
    return prism(wall, lv.band_bottom - 1, lv.high) ^ under_rail(model, lv, .06)      # rooted inside the rail


def under_rail(model, lv, lift=0.0):
    """Everything below the back of the halo rail, optionally raised into it.

    The cone starts inside the seat ring so that the ring cuts it on a plain surface.
    """
    outline = Polygon(model["pear"])
    ring = lambda rho: ring_of(outline.buffer(rho, quad_segs=48))
    near, far = -.1, lv.rim_rho + .8
    return loft((ring(near), lv.under(near) + lift), (ring(far), lv.under(far) + lift), (ring(far), lv.low))


def back_frame(model, lv):
    """Pear frame, ribs and outer rail: one flat plate with eased edges."""
    plate = Polygon(model["rear_outline"], model["rear_openings"])
    layers = []
    for angle in np.linspace(0, math.pi / 2, 5):
        inset, step = EDGE * (1 - math.cos(angle)), EDGE * (1 - math.sin(angle))
        shape = plate.buffer(-inset, quad_segs=8) if inset > 1e-9 else plate
        layers.append(prism(shape, lv.back_bottom + step, lv.back_top - step))
    return union(layers)


def struts(model, lv):
    """Bars from the back frame's outer ring up to the foot of the halo's band, each under a junction of two melee.

    The back is smaller than the halo, so they slant in as the ribs of a tapered gallery.  Where the
    back ring is too small to give the pair beside the top stone a foot each, the two rise from one
    foot on the long axis, and a web fills the fork between them up to where they stand clear of
    each other.  Returns the bars and that web.
    """
    thick, width = model["setting"]["back_thickness"], model["setting"]["rib_width"]
    below = Polygon(model["rail_outline"]).difference(Polygon(model["rail_opening"])).buffer(-.004)
    wall = Polygon(model["band"]).buffer(-STRUT_INSET, quad_segs=48)
    above = wall.difference(wall.buffer(-STRUT_DEPTH, quad_segs=48))
    span = prism(box(-40, -40, 40, 40), lv.back_bottom + .55 * thick, lv.high)
    fits = bend(lv, under_rail(model, lv, .06)) ^ span          # rooted inside the plate and inside the rail

    def footing(point, normal, ring):
        strip = LineString([point - normal * 1.6, point + normal * 8]).buffer(width / 2, cap_style="flat")
        return largest(strip.intersection(ring).buffer(-.05).buffer(.05, quad_segs=6))

    ends = [[footing(np.asarray(station["girdle_point"]), np.asarray(station["normal"]), ring) for ring in (below, above)]
            for station in model["struts"]]
    fork = ends[0][0].distance(ends[1][0]) < BAR_APART          # the first two stand beside the top stone
    if fork:
        tip = max(model["pear"], key=lambda point: point[1])
        ends[0][0] = ends[1][0] = footing(np.array([0.0, tip[1]]), np.array([0.0, 1.0]), below)
    feet = [low for low, _ in ends[1:]]
    assert min(a.distance(c) for i, a in enumerate(feet) for c in feet[i + 1:]) >= BAR_APART, "two gallery bars crowd each other"

    posts = []
    for low, high in ends:
        # All of the lean lies in the open gap: the bar leaves the plate at its front face and
        # meets the halo at the foot of the band, where its head is bowed with the halo.
        if lv.foot is None:
            head = carried(lv, prism(high, lv.band_bottom - .01, lv.band_bottom + .25), high.centroid.coords[0])
        else:       # under a level foot the head stands upright, where the bow has carried the foot of the band
            slope = float(lv.slope(high.centroid.y))
            head = prism(high, lv.foot - .01, lv.foot + .25).translate((0, -lv.band_bottom * slope / math.sqrt(1 + slope**2), 0))
        post = union([prism(low, lv.back_bottom + .5 * thick, lv.back_top),
                      mf.Manifold.batch_hull([prism(low, lv.back_top - .01, lv.back_top), head])])
        posts.append(post ^ fits)
    webs = []
    if fork:
        cut = lambda bar, z: largest(unary_union([Polygon(ring) for ring in bar.slice(z).to_polygons()]))
        clear = lambda z: cut(posts[0], z).distance(cut(posts[1], z)) - FORK_CLEAR
        reach = lv.band_bottom + min(lv.drop(high.centroid.y) for _, high in ends[:2]) if lv.foot is None else lv.foot
        top = reach - .2                                         # well below the halo
        level = brentq(clear, lv.back_top + .02, top, xtol=1e-3) if clear(top) > 0 else top
        webs.append(mf.Manifold.batch_hull([prism(ends[0][0], lv.back_top - .01, lv.back_top)]
                                           + [prism(cut(post, level), level - .01, level) for post in posts[:2]]))
    return posts, webs


def claw(model, lv, facets, spec):
    """Talon claw: rooted in the cusp between two melee, up past the girdle and along the crown.

    Its foot stands on the land beside the pear and takes in the junction's inner bead, so the
    claw also does that bead's work on the two halo stones.
    """
    crown = facet_height(facets, 1)
    root, normal = np.asarray(spec["root"]), np.asarray(spec["normal"])
    k, m = lv.scale, lv.d / 1.2
    half = spec["half_width"]
    reach = model["claw_reach"]
    bead = next(p for p in model["prongs"] if p["junction"] == spec["junction"] and p["side"] == "inner")
    bead_at = bent_frame(lv, upright_frame(bead["xy"], bead["z"], bead["outward"]))[:, 3]   # on the bowed halo
    bead_s = (bead_at[:2] - root) @ normal
    bead_r = bead["diameter"] / 2
    land = lv.lip + lv.drop(root[1])          # the deck beside the pear, which the bow lowers
    girdle_top = lv.girdle_z + lv.girdle

    def over(s, thick):
        """Centre height of a link that rests on the crown."""
        return lv.girdle_z + crown(root + s * normal) + thick - lv.clear

    def link(s, z, a, b, c):
        """An ellipsoid s outward of the girdle: half-width a, half-depth b, half-height c."""
        return ellipsoid((s, 0, z), (b, a, c))

    back = link(bead_s, bead_at[2] + .02, bead_r, bead_r, .20 * m)
    foot = link(.05, land - .02, .85 * half, .13, .16)
    waist = link(.17, lv.girdle_z + lv.girdle / 2, half, .16, lv.girdle / 2 + .08)
    talon = [waist,
             link(.07, girdle_top + .19 * k, .97 * half, .20 * k, .17 * k),
             link(-.28 * k, over(-.28 * k, .13 * k), half, .20 * k, .13 * k),
             link(-.50 * k, over(-.50 * k, .10 * k), .80 * half, .16 * k, .10 * k),
             link(-reach + .07 * k, over(-reach + .07 * k, .045 * k), .28 * half, .07 * k, .045 * k)]
    shape = union([mf.Manifold.batch_hull([back, waist]), mf.Manifold.batch_hull([foot, waist]), chain(talon)])
    return shape.transform(upright_frame(root, 0, normal))


def eye_thickness(model, lv):
    """A chain eye is as deep as asked, but no deeper than the halo's outer wall."""
    return min(model["setting"]["eye_thickness"], lv.wall_top - lv.band_bottom - .02)


def eye(model, lv, spec):
    """Chain loop of eased wire, low on the outer wall and filleted into it on both sides."""
    turns = 72
    thick = eye_thickness(model, lv)
    inner, outer = spec["inner"] / math.cos(math.pi / turns), spec["outer"]   # flats of the bore on the clear size
    ease = min(.18, thick / 2 - .02, (outer - inner) / 2 - .02)
    profile = box(inner, -thick / 2, outer, thick / 2).buffer(-ease).buffer(ease, quad_segs=6)
    middle = lv.band_bottom + .02 + thick / 2
    ring = revolve(ring_of(profile, .001), turns).translate((*spec["xy"], middle))
    # Fillets fill the notches between the ring and the wall, and any slit where the ring passes
    # close to the next scallop.  Nothing else stands outside the halo's outline.
    disc = Point(spec["xy"]).buffer(outer - .02, quad_segs=48)
    joined = unary_union([Polygon(model["band"]), disc])
    notches = joined.buffer(EYE_FILLET, quad_segs=12).buffer(-EYE_FILLET, quad_segs=12).difference(joined)
    notches = notches.intersection(Point(spec["xy"]).buffer(outer + 2 * EYE_FILLET))
    fillets = [prism(piece.buffer(.01), middle - thick / 2 + ease / 2, middle + thick / 2 - ease / 2)
               for piece in getattr(notches, "geoms", [notches]) if piece.area > 2e-4]
    assert len(fillets) >= 2, "a chain eye does not meet the halo on both sides"
    if lv.lip_drop:
        # Under a scalloped lip the ring is carried up into it, so no slit is left between the two.
        under_lip = largest(disc.intersection(Polygon(model["rim"])))
        fillets.append(prism(under_lip, middle, lv.lip + 1) ^ under_rail(model, lv, lv.thick - lv.lip_drop + .05))
    return bend(lv, union([ring, *fillets]))


def build(variant):
    model = layout.design(variant)
    lv = levels(model)
    assert lv.open_least >= SLOT_MIN, f"only {lv.open_least:.2f} mm between the halo and the back"
    facets, stone_info = center_stone(model)
    lift = (0, 0, lv.girdle_z)
    stone = pear_solid(facets).translate(lift)
    stone_cut = pear_solid(facets, lv.clear).translate(lift)

    melee_frames = [bent_frame(lv, leaning_frame(xy, 0, normal, lv.tilt))
                    for xy, normal in zip(model["melee"], model["melee_normals"])]
    melee = [revolve(round_profile(lv.d)).transform(frame) for frame in melee_frames]
    seat_cuts = [seat_cutter(model).transform(frame) for frame in melee_frames]
    seats = union(seat_cuts)

    rail = halo_rail(model, lv, seat_opening(model, lv, stone_cut))
    prong = prong_solid(model)
    prongs = [prong.transform(bent_frame(lv, leaning_frame(p["xy"], p["z"], p["outward"], lv.tilt)))
              for p in model["prongs"]]
    if lv.lip_drop:
        # A bead's root stops with the lip: nothing runs down the outside of the smooth band.
        walled = bend(lv, outer_wall(model, lv, lv.high))
        prongs = [bead ^ walled for bead in prongs]
    claws = [claw(model, lv, facets, spec) for spec in model["claws"]]
    frame = back_frame(model, lv)
    posts, roots = struts(model, lv)
    eyes = [eye(model, lv, spec) for spec in model["eyes"]]

    cutters = union([stone_cut, seats])
    raw = dict(rail=rail, prongs=union(prongs), claws=union(claws),
               gallery=union([frame, *posts, *roots]), eyes=union(eyes))
    parts = {name: without_specks(shape - cutters) for name, shape in raw.items()}
    metal = without_specks((union(list(raw.values())) - cutters).simplify(SLIVER))
    return SimpleNamespace(key=model["key"], model=model, lv=lv, facets=facets, stone_info=stone_info, stone=stone,
                           stone_cut=stone_cut, melee=melee, melee_frames=melee_frames, seats=seats,
                           seat_cuts=seat_cuts,
                           raw=raw, raw_prongs=prongs, raw_claws=claws, raw_posts=posts, raw_roots=roots, frame=frame,
                           parts=parts, metal=metal)


# --------------------------------------------------------------------------- checks and output

def mesh_arrays(shape):
    """Vertices and triangles as they are written out, in single precision.

    Booleans leave vertices that all but share a position, with sliver triangles
    between them.  Vertices within WELD are joined and the slivers dropped, so
    that a program which welds an STL on import still finds a closed surface.
    Where a fold a little wider than WELD still pinches the surface, the reach
    is doubled until it closes, up to WELD_MOST.
    """
    mesh = shape.to_mesh()
    vertices = np.asarray(mesh.vert_properties, np.float32)[:, :3]
    corners = np.asarray(mesh.tri_verts, np.int64)
    tree = cKDTree(vertices)
    reach = WELD
    while True:
        pairs = tree.query_pairs(reach, output_type="ndarray")
        links = coo_matrix((np.ones(len(pairs), bool), (pairs[:, 0], pairs[:, 1])), shape=(len(vertices),) * 2)
        group = connected_components(links, directed=False)[1]
        first = np.unique(group, return_index=True)[1]
        triangles = group[corners]
        a, b, c = triangles.T
        triangles = triangles[(a != b) & (b != c) & (a != c)]
        # Two triangles on the same three vertices have closed onto each other.
        _, same, uses = np.unique(np.sort(triangles, axis=1), axis=0, return_inverse=True, return_counts=True)
        triangles = triangles[uses[same.ravel()] == 1].astype(np.int32)
        if reach >= WELD_MOST or not len(triangles) or is_closed(triangles):
            return vertices[first].copy(), triangles
        reach *= 2


def is_closed(triangles):
    """Every edge is used once in each direction: a watertight, consistently wound surface."""
    edges = np.vstack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]).astype(np.int64)
    span = edges.max() + 1
    there, back = edges[:, 0] * span + edges[:, 1], edges[:, 1] * span + edges[:, 0]
    return len(np.unique(there)) == len(there) and np.array_equal(np.sort(there), np.sort(back))


def write_stl(shape, path):
    vertices, triangles = mesh_arrays(shape)
    corners = vertices[triangles]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, lengths, out=np.zeros_like(normals), where=lengths > 0)
    records = np.zeros(len(triangles), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    records["n"], records["v"] = normals, corners
    with path.open("wb") as file:
        file.write(b"Pink pear halo pendant, Pt950 casting body, millimetres".ljust(80))
        file.write(struct.pack("<I", len(triangles)))
        file.write(records.tobytes())


def seat_wall(b):
    """Least metal between a melee seat, with its drill hole and azure, and the outside of the halo's wall."""
    model, lv = b.model, b.lv
    outline = Polygon(model["pear"])
    ring = lambda rho: ring_of(outline.buffer(rho, quad_segs=48))
    x0, y0, x1, y1 = Polygon(model["rim"]).bounds
    around = prism(box(x0 - 2, y0 - 2, x1 + 2, y1 + 2), lv.low + .6, lv.high - .1)
    outside = bend(lv, around - outer_wall(model, lv, lv.high))
    far = lv.rim_rho + .8
    under_deck = bend(lv, loft((ring(-.1), lv.deck(-.1)), (ring(far), lv.deck(far)), (ring(far), lv.low)))
    half = len(b.seat_cuts) // 2 + 1                   # the halo is symmetric
    return min((cut ^ under_deck).min_gap(outside, 1.0) for cut in b.seat_cuts[:half])


def bar_slants(b):
    """How far each gallery bar leans in from upright, in degrees, measured on the bar where it crosses the open gap."""
    lv = b.lv
    angles = []
    for post, station in zip(b.raw_posts, b.model["struts"]):
        head = np.asarray(station["girdle_point"]) + np.asarray(station["normal"]) * (
            b.model["band_offset"] - STRUT_INSET - STRUT_DEPTH / 2)
        foot = lv.band_bottom + lv.drop(head[1]) if lv.foot is None else lv.foot
        top = foot - .06                                  # just below the foot of the band, wherever the bow puts it
        low, high = lv.back_top + .03, max(top, lv.back_top + .1)
        ends = [np.asarray(post.slice(z).bounds()) for z in (low, high)]
        (x0, y0), (x1, y1) = [(e[:2] + e[2:]) / 2 for e in ends]
        outward = (np.array([x0 - x1, y0 - y1]) @ np.asarray(station["normal"]))
        angles.append(-math.degrees(math.atan2(outward, high - low)))
    return angles


def front_margins(b):
    """Gap between the pear's girdle and each halo stone as it shows from the front."""
    pear = Polygon(b.model["pear"])
    half = len(b.melee) // 2 + 1                       # the halo is symmetric
    shadows = [unary_union([Polygon(ring) for ring in stone.project().to_polygons()]) for stone in b.melee[:half]]
    return [shadow.distance(pear) for shadow in shadows]


def measure(b):
    model, lv, metal, setting = b.model, b.lv, b.metal, b.model["setting"]
    assert metal.status() == mf.Error.NoError
    bodies = metal.decompose()
    assert len(bodies) == 1, f"metal is in {len(bodies)} pieces"
    triangles = mesh_arrays(metal)[1]
    assert is_closed(triangles), "the written mesh is not watertight"
    stones = [b.stone, *b.melee]
    metal_gaps = [metal.min_gap(s, .2) for s in stones]
    assert min(metal_gaps) > lv.clear / 2, min(metal_gaps)
    assert all((metal ^ s).volume() < 1e-9 for s in stones)
    centre_gaps = [b.stone.min_gap(s, 1.0) for s in b.melee]
    pair_gaps = [a.min_gap(c, 1.0) for a, c in zip(b.melee, b.melee[1:] + b.melee[:1])]

    grown = [revolve(round_profile(lv.d, lv.clear)).transform(f) for f in b.melee_frames]
    held = [0] * len(b.melee)
    for prong, spec in zip(b.raw_prongs, model["prongs"]):
        for i in spec["pair"]:
            held[i] += (prong ^ grown[i]).volume() > 1e-6
    assert held == [4] * len(b.melee), held
    claw_grip = [(c ^ b.stone_cut ^ prism(model["pear"], lv.girdle_z + lv.girdle, lv.high)).volume()
                 for c in b.raw_claws]
    assert min(claw_grip) > 1e-4, claw_grip
    seat = (b.raw["rail"] ^ b.stone_cut).volume()
    assert seat > 1e-3
    for spec in model["eyes"]:
        # The opening follows the loop, which leans with a bowed halo.
        bore = prism(Point(spec["xy"]).buffer(spec["inner"] - 1e-3, quad_segs=24), lv.band_bottom - .5, lv.wall_top + .5)
        assert (metal ^ bend(lv, bore)).volume() < 1e-9, "a chain eye is not clear"

    # The back.  Its rear face is one flat plane behind the culet, and nothing reaches past it.
    plate = b.frame.bounding_box()
    assert abs(plate[2] - lv.back_bottom) < 1e-6 and abs(plate[5] - lv.back_top) < 1e-6
    assert abs(metal.bounding_box()[2] - lv.back_bottom) < 1e-6, "something stands behind the flat back"
    culet_cover = lv.culet_z - lv.back_bottom
    assert culet_cover >= setting["culet_cover"] - 1e-9, f"the culet is {culet_cover:.2f} mm inside the back"
    # The gallery.  The halo stays clear of the back all the way round, least where a bowed halo
    # tucks back at the point and the base, and only the bars cross that gap: one piece each.
    front = union([b.parts[k] for k in ("rail", "prongs", "claws", "eyes")])
    gap = front.bounding_box()[2] - lv.back_top
    assert gap >= SLOT_MIN, f"the halo comes within {gap:.2f} mm of the back"
    slab = prism(box(-40, -40, 40, 40), lv.back_top + gap - .10, lv.back_top + gap - .03)
    crossing = (metal ^ slab).decompose()
    assert len(crossing) == len(b.raw_posts), f"{len(crossing)} pieces reach the halo across the gap"
    # No slit is left between two bars: on the back ring they stand well apart, or rise from one foot.
    low = prism(box(-40, -40, 40, 40), lv.back_top + .02, lv.back_top + .04)
    feet = (b.parts["gallery"] ^ low).decompose()
    assert len(feet) == len(b.raw_posts) - len(b.raw_roots), f"the bars stand on {len(feet)} feet"
    apart = min((p.min_gap(q, 1.0) for i, p in enumerate(feet) for q in feet[i + 1:]), default=1.0)
    assert apart >= BAR_APART - .05, f"two gallery bars stand {apart:.2f} mm apart on the back ring"
    # Every bar runs from the back ring to the halo.  None leans outward or lies too flat to cast.
    slants = bar_slants(b)
    assert all(-1 < a <= SLANT_MAX for a in slants), [round(a, 1) for a in slants]
    # None of it shows from the front: in plan the gallery stays inside the halo's own outline.
    shadow = Polygon(max(b.parts["rail"].project().to_polygons(), key=lambda ring: Polygon(ring).area))
    gallery = unary_union([Polygon(ring) for ring in b.parts["gallery"].project().to_polygons()])
    assert gallery.difference(shadow.buffer(1e-3)).area < 1e-6, "the gallery shows from the front"
    wall = seat_wall(b)
    assert wall >= SEAT_WALL_MIN, f"only {wall:.2f} mm of metal is left outside a halo seat"
    margins = front_margins(b)
    # Where the pear's girdle sits against the tops of the halo stones.  A bowed halo stands highest
    # on the flanks and drops away from the stone at the point and at the two stones beside the heel.
    tops = [stone.bounding_box()[5] for stone in b.melee]
    assert min(margins) >= model["margin"] - 3e-3, f"a halo stone shows {min(margins):.3f} mm from the pear"

    box_ = metal.bounding_box()
    body = union([b.parts[k] for k in ("rail", "prongs", "claws", "gallery")]).bounding_box()
    eyes = b.parts["eyes"].bounding_box()
    volume = metal.volume()
    d = lv.d
    upper = math.radians(b.stone_info["upper_pavilion_angle_deg"])
    return dict(
        key=b.key, stone=model["stone"], units="mm",
        body_height=body[4] - body[1], body_width=body[3] - body[0], width_with_eyes=box_[3] - box_[0],
        eye_span=eyes[3] - eyes[0],
        overall_depth=max(box_[5], lv.table_z) - box_[2], metal_depth=box_[5] - box_[2],
        table_to_back=lv.table_z - box_[2], claws_above_table=box_[5] - lv.table_z,
        stone_above_halo=lv.girdle_z - max(tops), crown_above_halo=lv.table_z - max(tops),
        stone_above_point=lv.girdle_z - tops[0], stone_above_base=lv.girdle_z - tops[len(tops) // 2],
        girdle_above_land=lv.girdle_z - lv.lip,
        halo_tilt_deg=model["tilt_deg"], halo_outer_wall=lv.wall_top - lv.band_bottom,
        halo_bow=lv.bow, halo_width=lv.rim_rho, halo_lip=setting["lip_depth"] * d,
        halo_band=lv.band_top - lv.band_bottom + lv.hang[0] if lv.lip_drop else 0.0,
        halo_band_max=lv.band_top - lv.band_bottom + lv.hang[1] if lv.lip_drop else 0.0,
        band_foot=setting["band_foot"] if lv.bow else "level",
        band_inset=model["measures"]["band_inset"], seat_wall=wall,
        halo_rim=setting["rim"], halo_edge=setting["rim_style"], seat_lip=seat_lip(model),
        halo_metal_mm2=model["measures"]["halo_metal_mm2"], halo_stone_share=model["measures"]["halo_stone_share"],
        rail_thickness=rail_thickness(d), culet_cover=culet_cover,
        melee_culet_cover=rail_thickness(d) + (ROUND["culet_z"] - DECK) * d,
        back_thickness=setting["back_thickness"], back_flat=True, back_gap=gap, side_window=lv.slot,
        back_inset=model["measures"]["back_inset"], back_inset_ends=model["measures"]["back_inset_ends"],
        struts=len(b.raw_posts), shared_roots=len(b.raw_roots),
        bars_apart=apart,
        gallery_slant_deg=[min(slants), max(slants)], gallery_hidden=True,
        center_margin=model["measures"]["center_clearance_min"], front_margin=[min(margins), max(margins)],
        center_clearance_min=min(centre_gaps),
        melee_clearance=min(pair_gaps), melee_spacing=model["spacing"], melee_pitch=model["measures"]["pitch"],
        seat_clearance=min(metal_gaps), prongs=len(b.raw_prongs), prong_diameter=model["prongs"][0]["diameter"],
        prongs_per_melee=min(held), claws=len(b.raw_claws), claw_width=2 * model["claws"][0]["half_width"],
        claw_reach=model["claw_reach"], claw_grip_mm3=min(claw_grip),
        bearing_width=SEAT_DROP / math.tan(upper), seat_height=SEAT_DROP,
        eye_bore=model["eyes"][0]["inner"] * 2, eye_wall=setting["eye_wall"],
        eye_thickness=eye_thickness(model, lv),
        rear_windows=model["measures"]["rear_window_count"], rear_ribs=model["measures"]["rear_rib_count"],
        metal_volume_mm3=volume, metal_mass_g=volume * PT950RU_MG_MM3 / 1000,
        metal_triangles=len(triangles), metal_genus=metal.genus(),
        melee_count=len(b.melee), melee_diameter=d, melee_envelope_carats=carats(b.melee[0]),
        melee_total_carats=carats(b.melee[0]) * len(b.melee),
        center=b.stone_info | dict(length=model["length"], width=model["width"], depth=model["depth"],
                                   table_pct=100 * model["table"], crown_pct=100 * model["crown"],
                                   pavilion_pct=100 * model["pavilion"], total_depth_pct=100 * model["total_depth"],
                                   report=model["report"], girdle_z=lv.girdle_z, table_z=lv.table_z,
                                   culet_z=lv.culet_z),
    )


def save(b, measures):
    OUT.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    stem = f"pear-{b.key}"
    write_stl(b.metal, OUT / f"{stem}-metal-mm.stl")
    (OUT / f"{stem}-measurements.json").write_text(json.dumps(measures, indent=2))
    web = without_specks(b.metal.simplify(WEB_TOLERANCE))
    assert len(web.decompose()) == 1 and abs(web.volume() - b.metal.volume()) < .01
    arrays = dict(melee_frames=np.asarray(b.melee_frames), melee_diameter=b.lv.d)
    for name, shape in dict(metal=b.metal, web=web, stone=b.stone, seats=b.seats, **b.parts).items():
        arrays[name + "_v"], arrays[name + "_f"] = mesh_arrays(shape)
    np.savez_compressed(BUILD / f"{stem}-parts.npz", **arrays)


def main(only=()):
    for variant in layout.variants(only):
        b = build(variant)
        measures = measure(b)
        save(b, measures)
        flat = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in measures.items() if k != "center"}
        print(b.key, json.dumps(flat), flush=True)
        print(b.key, "center", json.dumps({k: (round(v, 4) if isinstance(v, float) else v)
                                           for k, v in measures["center"].items()}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
