"""Lay out the pointed front, rear openings and gallery supports in millimeters."""
import json
import math
import sys
from pathlib import Path

import ezdxf
import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.affinity import scale
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cad"
sys.path.insert(0, str(ROOT.parent / "pear-halo-front"))
from layout import STONES, export_csv, export_dxf, solve

SPEC = {
    "104": dict(report="LG846655887", color="Fancy Vivid Pink", clarity="VS1",
                table=.60, crown=.13, pavilion=.46, thickness=4.80, point_rise=.36),
    "151": dict(report="LG825670063", color="Fancy Vivid Pink", clarity="VVS2",
                table=.65, crown=.12, pavilion=.46, thickness=5.20, point_rise=.36),
}
RIB_ANGLES = [0, 44, 90, 136, 180, 225, 270, 315]
RIB_WIDTH = .51
REAR_OUTER_RAIL = .50
REAR_INNER_RAIL = .44
EYE_BORE = 1.25
EYE_WALL = .28


def with_point(rim, model):
    """Blend a softened apex into the metal rim while retaining its shoulders."""
    point_rise = model["point_rise"]
    top = model["length"] + model["solved_gap"] + model["diameter"] + model["measures"]["rim_allowance"]
    span = 1.14 if model["key"] == "104" else 1.26
    tip_round = .044

    def lift(x, y):
        if y < top-.88 or abs(x) >= span:
            return x, y
        normalized = (math.hypot(x, tip_round)-tip_round) / (math.hypot(span, tip_round)-tip_round)
        return x, y + point_rise * (1-normalized)**2

    raw = list(rim.exterior.coords)[:-1]
    apex_edge = next((i for i, (a, b) in enumerate(zip(raw, raw[1:] + raw[:1]))
                      if a[0]*b[0] < 0 and min(a[1], b[1]) > top-.15), None)
    if apex_edge is not None:
        raw.insert(apex_edge+1, (0, top))
    return orient(Polygon([lift(x, y) for x, y in raw]).simplify(.002, preserve_topology=True))


def point_on_ray(polygon, origin, angle, inward):
    direction = np.array([math.cos(angle), math.sin(angle)])
    line = LineString([origin, origin + 30*direction])
    intersection = polygon.exterior.intersection(line)
    assert intersection.geom_type == "Point"
    return np.asarray(intersection.coords[0]) - inward * direction


def profile_mesh(region):
    """Triangulate planar caps and keep the matching rings for wall faces."""
    vertices = []
    lookup = {}

    def index(pair):
        coord = tuple(round(v, 8) for v in pair)
        if coord not in lookup:
            lookup[coord] = len(vertices)
            vertices.append(coord)
        return lookup[coord]

    region = orient(region)
    rings = [[index(p) for p in boundary.coords[:-1]]
             for boundary in [region.exterior, *region.interiors]]
    triangles = [[index(p) for p in orient(triangle).exterior.coords[:-1]]
                 for triangle in constrained_delaunay_triangles(region).geoms]
    return dict(vertices=vertices, rings=rings, triangles=triangles)


def finalize(spec):
    model = solve(spec)
    model.update(SPEC[model["key"]])
    center = Polygon(model["pear"])
    rim = with_point(Polygon(model["rim"]), model)
    origin = np.array([0, model["length"]*.40])
    rear_outer = orient(scale(rim, xfact=.927, yfact=.929, origin=tuple(origin)))
    rear_hole = orient(scale(center, xfact=.753, yfact=.781, origin=tuple(origin))
                       .simplify(.003, preserve_topology=True))
    outer_rail = rear_outer.difference(rear_outer.buffer(-REAR_OUTER_RAIL))
    inner_rail = rear_hole.buffer(REAR_INNER_RAIL, quad_segs=24).difference(rear_hole)
    ribs = []
    uprights = []
    for degrees in RIB_ANGLES:
        angle = math.radians(degrees)
        end = origin + 14 * np.array([math.cos(angle), math.sin(angle)])
        ribs.append(LineString([origin, end]).buffer(RIB_WIDTH/2, cap_style="flat"))
        uprights.append(dict(
            front=point_on_ray(rim, origin, angle, .39).tolist(),
            rear=point_on_ray(rear_outer, origin, angle, .36).tolist(),
        ))
    plate = orient(unary_union([outer_rail, inner_rail, *ribs]).intersection(rear_outer)
                   .difference(rear_hole).simplify(.002, preserve_topology=True))
    assert plate.is_valid and plate.geom_type == "Polygon"
    assert len(plate.interiors) == 9
    model["rear_plate"] = profile_mesh(plate)
    model["uprights"] = uprights
    model["rim"] = rim.exterior.coords[:-1]
    model["rear_outline"] = plate.exterior.coords[:-1]
    model["rear_openings"] = [ring.coords[:-1] for ring in plate.interiors]
    front_outer_ring_radius = EYE_BORE/2 + EYE_WALL
    eye_data = []
    for ring in model["rings"]:
        side = 1 if ring["xy"][0] > 0 else -1
        ring_xy = np.asarray(ring["xy"]) + [side*.26, .20]
        nearest = np.asarray(rim.exterior.interpolate(rim.exterior.project(Point(ring_xy))).coords[0])
        outward = ring_xy - nearest
        outward /= np.linalg.norm(outward)
        eye_data.append(dict(
            xy=ring_xy.tolist(), outer=front_outer_ring_radius, inner=EYE_BORE/2,
            lug_start=(nearest - outward*.32).tolist(),
            lug_end=(ring_xy - outward*(EYE_BORE/2 + EYE_WALL*.43)).tolist(),
        ))
    model["rings"] = eye_data
    m = model["measures"]
    m["body_height"] = rim.bounds[3]-rim.bounds[1]
    m["body_width"] = rim.bounds[2]-rim.bounds[0]
    m["width_with_rings"] = 2 * max(rim.bounds[2], *(r["xy"][0]+r["outer"] for r in eye_data))
    m["point_rise"] = model["point_rise"]
    m["overall_depth"] = model["thickness"]
    m["eye_bore"] = EYE_BORE
    m["rear_inner_rail_width"] = REAR_INNER_RAIL
    m["rear_outer_rail_width"] = REAR_OUTER_RAIL
    m["rear_window_count"] = len(plate.interiors)-1
    m["rear_window_open_area_mm2"] = sum(Polygon(ring).area for ring in plate.interiors)-rear_hole.area
    return model


def export_back(model, path):
    doc = ezdxf.new("R2013")
    doc.units = ezdxf.units.MM
    for layer, color in [("REAR_PERIMETER", 7), ("REAR_OPENINGS", 4), ("CHAIN_EYES", 6)]:
        doc.layers.new(layer, dxfattribs={"color": color})
    space = doc.modelspace()
    # Flip X so the projection is seen from the back, with the point up.
    space.add_lwpolyline([(-x,y) for x,y in model["rear_outline"]], close=True,
                         dxfattribs={"layer":"REAR_PERIMETER"})
    for window in model["rear_openings"]:
        space.add_lwpolyline([(-x,y) for x,y in window], close=True, dxfattribs={"layer":"REAR_OPENINGS"})
    for ring in model["rings"]:
        for radius in [ring["outer"], ring["inner"]]:
            space.add_circle((-ring["xy"][0],ring["xy"][1]), radius, dxfattribs={"layer":"CHAIN_EYES"})
    doc.set_modelspace_vport(17, center=(0, model["length"]/2))
    doc.saveas(path)
    assert not ezdxf.readfile(path).audit().errors


def main():
    OUT.mkdir(exist_ok=True)
    models = [finalize(spec) for spec in STONES]
    for model in models:
        stem = OUT/f"pear-{model['key']}"
        export_dxf(model, stem.with_name(stem.name+"-front.dxf"))
        export_back(model, stem.with_name(stem.name+"-rear.dxf"))
        export_csv(model, stem.with_name(stem.name+"-melee.csv"))
        print(model["key"], model["measures"], flush=True)
    (OUT/"layout.json").write_text(json.dumps(models, separators=(",", ":"))+"\n")


if __name__ == "__main__":
    main()
