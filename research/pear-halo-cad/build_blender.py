"""Build the full pendant, orthographic renders, GLB and metal-only STL."""
import importlib
import json
import math
import os
from pathlib import Path
import struct
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, geometry

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cad"
ART = ROOT / "assets"
if os.environ.get("PEAR_CAD_PYTHON_PACKAGES"):
    sys.path.append(os.environ["PEAR_CAD_PYTHON_PACKAGES"])
import manifold3d as solid

sys.path.insert(0, str(ROOT.parent/"pear-halo-front"))
from blender_front import (
    aim, gem_material, group, jewelcraft_gem, make_claws, make_halo_beads,
    make_melee, make_rings, mesh_object, pbr, radial_lookup,
)

VIEWS = {
    "front": (0, 0, 1),
    "angle": (.59, .10, .81),
    "side": (1, 0, 0),
    "rear": (0, 0, -1),
}
MODELS = json.loads((OUT/"layout.json").read_text())


def recalc(ob):
    bm = bmesh.new()
    try:
        bm.from_mesh(ob.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(ob.data)
    finally:
        bm.free()
    ob.data.update()


def as_solid(ob):
    mesh = ob.data
    mesh.calc_loop_triangles()
    coords = np.asarray([tuple(ob.matrix_world @ v.co) for v in mesh.vertices], dtype=np.float32)
    tris = np.asarray([tuple(t.vertices) for t in mesh.loop_triangles], dtype=np.uint32)
    result = solid.Manifold(solid.Mesh(coords, tris))
    assert result.status() == solid.Error.NoError, (ob.name, result.status())
    assert result.volume() > 0, (ob.name, result.volume())
    return result


def mesh_from_solid(name, shape, coll, metal, smooth=True):
    mesh = shape.to_mesh()
    return mesh_object(name, mesh.vert_properties[:, :3].tolist(),
                       mesh.tri_verts.tolist(), coll, metal, smooth=smooth)


def measure_gem(model, coll):
    from blender_front import make_pear
    gem = make_pear(model, coll)
    # Reset the earlier generic profile to the girdle, crown and pavilion
    # proportions on the supplied IGI report while keeping the mapped XY.
    native_depth = .382621109
    original_girdle_top = .023
    original_table_z = .110969022
    width = model["width"]
    depth = model["depth"]
    crown = model["crown"] * width
    pavilion = model["pavilion"] * width
    girdle = depth - crown - pavilion
    vertices = gem.data.vertices
    coords = np.asarray([list(v.co) for v in vertices])
    old_z = coords[:,2]*native_depth/depth
    z_min = min(old_z)
    new_z = np.interp(old_z, [z_min,0,original_girdle_top,original_table_z],
                     [-pavilion,0,girdle,girdle+crown])
    # Widen or narrow the table to its report proportion in the same convention
    # as the report drawing, retaining the girdle envelope and pavilion.
    mask = old_z > .105
    table_span = np.ptp(coords[mask, 0])
    factor = width * model["table"] / table_span
    for i, v in enumerate(vertices):
        blend = min(1, max(0, (old_z[i]-original_girdle_top)/(original_table_z-original_girdle_top)))
        v.co.x = max(-width/2, min(width/2, v.co.x*(1+(factor-1)*blend)))
        v.co.z = new_z[i]
    gem.location.z = .105
    gem["IGI report"] = model["report"]
    gem["Color grade"] = model["color"]
    gem["Clarity grade"] = model["clarity"]
    gem["IGI proportions, table/crown/pavilion"] = [model["table"], model["crown"], model["pavilion"]]
    gem["Surface"] = "Fitted outline and illustrative facets. Supply actual stone scan for tooling."
    gem.data.update()
    bpy.context.view_layer.update()
    assert all(abs(d-v) < .001 for d,v in zip(gem.dimensions, [width,model["length"],depth])), (
        tuple(gem.dimensions), (width, model["length"], depth), table_span, factor,
    )
    return gem, .105+girdle+crown


def section_radius(gem, z, origin):
    points = []
    for edge in gem.data.edges:
        a, b = [gem.data.vertices[i].co + gem.location for i in edge.vertices]
        if (a.z < z < b.z) or (b.z < z < a.z):
            points.append(a.xy.lerp(b.xy, (z-a.z)/(b.z-a.z)))
    hull = [points[i] for i in geometry.convex_hull_2d(points)]
    assert len(hull) > 3
    return radial_lookup(hull, origin)


def ring_loft(name, spec, coll, material, n=384):
    vertices = []
    for z, radius, origin in spec:
        for i in range(n):
            a = i*math.tau/n
            r = radius(a)
            vertices.append((origin[0]+r*math.cos(a), origin[1]+r*math.sin(a), z))
    faces = []
    for row in range(len(spec)):
        a, b = row*n, ((row+1)%len(spec))*n
        for i in range(n):
            j=(i+1)%n
            faces.append((a+i,a+j,b+j,b+i))
    ob = mesh_object(name, vertices, faces, coll, material)
    recalc(ob)
    return ob


def build_face(model, gem, coll, material):
    origin = (0, .40*model["length"])
    base_radius = radial_lookup(model["rim"], origin)
    def move_radius(delta):
        return lambda a: base_radius(a)+delta

    profiles = [(-.69,move_radius(-.09)),(-.51,move_radius(0)),(-.16,move_radius(0)),
                (-.056,move_radius(-.075))]
    for z, margin in [(-.024,.015),(-.075,-.012),(-.30,.035),(-.60,.055),(-.69,.059)]:
        section = section_radius(gem,z,origin)
        profiles.append((z,lambda angle, section=section, margin=margin: section(angle)+margin))
    blank = ring_loft("Face blank", [(z, f, origin) for z,f in profiles], coll, material)
    body = as_solid(blank)
    bpy.data.objects.remove(blank, do_unlink=True)
    r = model["diameter"]/2
    cutters = []
    for xy in model["melee"]:
        cone = solid.Manifold.cylinder(.73, r*.74,r*.997, circular_segments=56)
        cutters.append(cone.translate((*xy,-.73)))
    result = solid.Manifold.batch_boolean([body,*cutters],solid.OpType.Subtract)
    assert result.status() == solid.Error.NoError and len(result.decompose()) == 1
    return mesh_from_solid("Halo face • 21 tapered pavé seats and pear bearing", result, coll, material)


def extrude_rear(model, z, coll, material):
    data = model["rear_plate"]
    n = len(data["vertices"])
    vertices = [(x,y,level) for level in (z,z+.46) for x,y in data["vertices"]]
    faces = [tuple(reversed(triangle)) for triangle in data["triangles"]]
    faces.extend(tuple(n+i for i in triangle) for triangle in data["triangles"])
    for ring in data["rings"]:
        for a,b in zip(ring,ring[1:]+ring[:1]):
            faces.append((a,b,b+n,a+n))
    ob = mesh_object("Rear gallery • inner rail, outer rail and eight windows", vertices, faces, coll, material)
    recalc(ob)
    return ob


def rounded_bar(name, a, b, width, thickness, coll, metal, bevel=.07):
    direction = Vector(b)-Vector(a)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(Vector(a)+Vector(b))*.5)
    ob = bpy.context.object
    ob.name = name
    for old in list(ob.users_collection):
        old.objects.unlink(ob)
    coll.objects.link(ob)
    ob.rotation_euler = direction.to_track_quat("Z","Y").to_euler()
    ob.dimensions = (width, thickness, direction.length)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mod = ob.modifiers.new("Rounded bar corners","BEVEL")
    mod.width = bevel
    mod.segments = 3
    bpy.ops.object.modifier_apply(modifier=mod.name)
    ob.data.materials.append(metal)
    for face in ob.data.polygons:
        face.use_smooth = len(face.vertices) <= 4
    return ob


def gallery(model, rear_z, coll, metal, gem):
    extrude_rear(model,rear_z,coll,metal)
    for i, upright in enumerate(model["uprights"],1):
        rounded_bar(f"G{i:02} • Perimeter gallery upright",
                    (*upright["rear"],rear_z+.14),(*upright["front"],-.30),
                    .56,.63,coll,metal)
    # Four inner stays lie behind the visible shoulder claws. A fifth follows the heel.
    origin = (0,model["length"]*.40)
    upper_section = section_radius(gem,-.68,origin)
    # The central opening is the largest rear hole.
    def area(ring):
        return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1])))
    lower_section = radial_lookup(max(model["rear_openings"],key=area),origin)
    for i, angle in enumerate([42,138,213,270,327],1):
        angle = math.radians(angle)
        dx,dy = math.cos(angle),math.sin(angle)
        r_top = upper_section(angle)+.23
        r_bottom = lower_section(angle)+.19
        rounded_bar(f"S{i:02} • Center basket stay",
                    (origin[0]+r_bottom*dx,origin[1]+r_bottom*dy,rear_z+.19),
                    (origin[0]+r_top*dx,origin[1]+r_top*dy,-.46),.42,.48,coll,metal,.065)


def chain_eyes(model, coll, metal):
    make_rings(model,coll,metal)
    for ob in coll.objects:
        ob.location.z = -.57
    for i, ring in enumerate(model["rings"],1):
        rounded_bar(f"E{i:02} • Eye lug",
                    (*ring["lug_start"],-.44),(*ring["lug_end"],-.57),
                    .54,.58,coll,metal,.075)


def welded_metal(manifold):
    mesh = manifold.to_mesh()
    coords, mapping = np.unique(np.round(mesh.vert_properties[:, :3].astype(float), 7),
                                axis=0, return_inverse=True)
    faces = mapping[mesh.tri_verts]
    # Collapse subnanometer boolean slivers before an unindexed STL round trip.
    distinct = np.all(np.diff(np.sort(faces, axis=1), axis=1) > 0, axis=1)
    faces = faces[distinct]
    edges = np.vstack((faces[:,[0,1]], faces[:,[1,2]], faces[:,[2,0]]))
    _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    assert np.all(counts == 2)
    return coords, faces


def export_stl(path, coords, faces):
    triangles = coords[faces]
    with path.open("wb") as stream:
        stream.write(b"Pt950 pendant metal - millimeters - review model".ljust(80,b" "))
        stream.write(struct.pack("<I",len(triangles)))
        for triangle in triangles:
            points = [Vector(v) for v in triangle]
            normal = (points[1]-points[0]).cross(points[2]-points[0]).normalized()
            stream.write(struct.pack("<12fH",*normal,*triangle.reshape(-1),0))


def merge_setting(parts, model, metal, preview):
    bpy.context.view_layer.update()
    # Join overlapping parts exactly. Keep the editable components in the scene.
    shapes = [as_solid(ob) for coll in parts for ob in coll.objects]
    joined = solid.Manifold.batch_boolean(shapes,solid.OpType.Add)
    pieces = joined.decompose()
    print("UNION",model["key"],len(shapes),len(pieces),[round(g.volume(),4) for g in pieces],flush=True)
    assert joined.status() == solid.Error.NoError and len(pieces) == 1, "Metal must form one connected casting envelope"
    if not preview:
        coords, faces = welded_metal(joined)
        export_stl(OUT/f"pear-{model['key']}-metal-mm.stl",coords,faces)
        collection = group("06 • Unified metal review mesh")
        mesh_object("Single connected metal envelope • mm", coords.tolist(), faces.tolist(), collection, metal)
        collection.hide_render = True
        collection.hide_viewport = True
    return joined.volume()


def setup_stage():
    scene = bpy.context.scene
    stage = group("Studio • Render only")
    scene.world = bpy.data.worlds.new("Soft neutral studio")
    scene.world.use_nodes = True
    world = scene.world.node_tree.nodes.get("Background")
    world.inputs["Color"].default_value = (.93,.90,.94,1)
    world.inputs["Strength"].default_value = .62
    background = pbr("Backdrop",(.79,.75,.76),0,.78)
    shader = background.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Emission Color"].default_value = (.72,.66,.69,1)
    shader.inputs["Emission Strength"].default_value = .36
    ground = mesh_object("Studio backdrop",[(-80,-80,0),(80,-80,0),(80,80,0),(-80,80,0)],
                         [(0,1,2,3)],stage,background)
    camera = bpy.data.cameras.new("Orthographic")
    camera.type = "ORTHO"
    camera.ortho_scale = 16.8
    cam = bpy.data.objects.new("CAD viewing camera",camera)
    stage.objects.link(cam)
    scene.camera = cam
    lights = []
    for name,pos,energy,size,shape in [
        ("Key softbox",(-6,7,11),1850,9,"DISK"),
        ("Strip softbox",(7,4,6),1040,7,"RECTANGLE"),
        ("Bottom fill",(1,-7,9),740,7,"DISK"),
        ("Edge light",(-6,0,-6),800,5,"RECTANGLE"),
    ]:
        light=bpy.data.lights.new(name,"AREA")
        light.energy=energy
        light.shape=shape
        light.size=size
        if shape=="RECTANGLE":
            light.size_y=size*.38
        ob=bpy.data.objects.new(name,light)
        stage.objects.link(ob)
        lights.append((ob,pos))
    return stage,cam,ground,lights


def orient_stage(stage, view, center):
    coll,cam,ground,lights=stage
    front=Vector(VIEWS[view]).normalized()
    side=Vector((0,1,0)).cross(front).normalized()
    up=front.cross(side)
    cam.location=center+front*36
    orientation = Matrix((side,up,front)).transposed().to_euler()
    cam.rotation_euler = orientation
    ground.location=center-front*8.0
    ground.rotation_euler=orientation
    for ob,(x,y,z) in lights:
        ob.location=center+side*x+up*y+front*z
        aim(ob,center)
    for ob in coll.objects:
        ob.hide_set(ob.type!="CAMERA")


def export_glb(model, parts, pear, melee):
    # Keep +Y toward the tip and +Z facing the viewer. The root scales mm to m.
    scene = bpy.context.scene
    coll = bpy.data.collections.new("Temporary GLB export")
    scene.collection.children.link(coll)
    root = bpy.data.objects.new(f"Pink pear halo {model['carats']} ct",None)
    coll.objects.link(root)
    root.scale = (.001,)*3
    root["Dimensions"] = model["measures"]
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    root.select_set(True)
    pink = [
        pbr("Pink diamond • rose",(.85,.21,.36),.45,.15),
        pbr("Pink diamond • blush",(.94,.33,.50),.39,.13),
        pbr("Pink diamond • pale",(.97,.49,.64),.32,.12),
    ]
    white = pbr("White diamond",(.82,.88,.95),.49,.115)
    for ob in [pear,*melee,*(item for coll in parts for item in coll.objects)]:
        copy=ob.copy()
        coll.objects.link(copy)
        copy.parent=root
        copy.select_set(True)
        if ob == pear or ob in melee:
            copy.data=copy.data.copy()
            copy.data.materials.clear()
            for mat in pink if ob==pear else [white]:
                copy.data.materials.append(mat)
            for face in copy.data.polygons:
                face.material_index=ob.data.polygons[face.index].material_index
    bpy.ops.export_scene.gltf(
        filepath=str(ART/f"pear-{model['key']}.glb"),export_format="GLB",
        use_selection=True, export_yup=False, export_extras=True,
        export_animations=False,export_texcoords=False,export_apply=True)
    for ob in list(coll.objects):
        bpy.data.objects.remove(ob,do_unlink=True)
    bpy.data.collections.remove(coll)


def build(model, preview, view_list):
    scene=bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob,do_unlink=True)
    for coll in list(bpy.data.collections):
        if coll!=bpy.context.collection:
            bpy.data.collections.remove(coll)
    bpy.context.collection.name="Work"
    scene.unit_settings.system="METRIC"
    scene.unit_settings.scale_length=.001
    scene.unit_settings.length_unit="MILLIMETERS"
    addon=next(name for name in bpy.context.preferences.addons.keys() if name.endswith(".jewelcraft"))
    asset=importlib.import_module(f"{addon}.lib.asset")
    metal=pbr("Pt950 • Polished platinum",(.77,.79,.81),1,.176)
    white=gem_material("White round brilliant",(.98,.99,1),(.83,.91,.98),.11)
    stones=group("01 • Center and white melee")
    face=group("02 • Halo face and setting")
    gallery_coll=group("03 • Open rear and gallery")
    eyes=group("04 • Integrated chain eyes")
    shared=group("05 • Shared pavé prongs")
    pear,gem_top=measure_gem(model,stones)
    melee=make_melee(model,stones,white)
    bpy.context.view_layer.update()
    make_halo_beads(model,melee,asset,addon,shared,metal)
    build_face(model,pear,face,metal)
    make_claws(model,face,metal)
    rear_z=gem_top-model["thickness"]
    gallery(model,rear_z,gallery_coll,metal,pear)
    chain_eyes(model,eyes,metal)
    parts = [face,gallery_coll,eyes,shared]
    volume=merge_setting(parts,model,metal,preview)
    model["measures"].update(metal_volume_mm3=volume,pt950ru_scenario_g=volume*.0207,
                             rear_to_culet_mm=.105-model["pavilion"]*model["width"]-rear_z)
    scene["Project"]="Pointed pink pear halo with eight-window open gallery"
    scene["Measurements mm"]=json.dumps(model["measures"])
    scene["Stone and setting"]="IGI envelopes and modeled seat geometry for bench CAD review"
    stage=setup_stage()
    center=Vector((0,(model["length"]+.36)/2,(rear_z+gem_top)/2))
    orient_stage(stage,"front",center)
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                region=area.spaces.active.region_3d
                region.view_location=center
                region.view_distance=21
                region.view_rotation=(1,0,0,0)
                region.view_perspective="ORTHO"
                area.spaces.active.overlay.show_floor=False
                area.spaces.active.overlay.show_axis_x=False
                area.spaces.active.overlay.show_axis_y=False
                area.spaces.active.shading.color_type="MATERIAL"
    scene.render.engine="CYCLES"
    scene.cycles.samples=17 if preview else 56
    scene.cycles.use_denoising=True
    scene.cycles.max_bounces=12
    scene.cycles.transmission_bounces=9
    scene.view_settings.view_transform="AgX"
    scene.view_settings.look="AgX - Medium High Contrast"
    scene.render.resolution_x=980
    scene.render.resolution_y=1050
    scene.render.resolution_percentage=48 if preview else 100
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    name=f"pear-{model['key']}"
    if not preview:
        export_glb(model,parts,pear,melee)
        scene.render.filepath=f"//../assets/{name}-front.png"
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/f"{name}-full.blend"))
        (OUT/f"{name}-measurements.json").write_text(json.dumps(model["measures"],indent=2)+"\n")
    for v in view_list:
        orient_stage(stage,v,center)
        dest=Path(os.environ.get("PEAR_CAD_PREVIEW_DIR","/tmp")) if preview else ART
        scene.render.filepath=str(dest/f"{name}-{v}.png")
        bpy.ops.render.render(write_still=True)


if __name__=="__main__":
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    chosen=[] if "--geometry-only" in args else [v for v in VIEWS if v in args] or list(VIEWS)
    for model in MODELS:
        if model["key"] in args or not ({"104","151"} & set(args)):
            build(model,"--preview" in args,chosen)
