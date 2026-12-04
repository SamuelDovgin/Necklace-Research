"""Build both orthographic front-view scenes with JewelCraft in Blender 4.5."""
import bisect
import importlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector, geometry

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "files"
MODELS = json.loads((OUT / "front-geometry.json").read_text())


def mesh_object(name, vertices, faces, collection, material, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    collection.objects.link(ob)
    if material:
        ob.data.materials.append(material)
    if smooth:
        for face in mesh.polygons:
            face.use_smooth = True
    return ob


def move(ob, collection):
    for old in list(ob.users_collection):
        old.objects.unlink(ob)
    collection.objects.link(ob)


def group(name):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


def pbr(name, color, metal, roughness):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1)
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = roughness
    return mat


def gem_material(name, color, body, weight):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    glass = nodes.new("ShaderNodeBsdfGlass")
    glass.inputs["Color"].default_value = (*color, 1)
    glass.inputs["IOR"].default_value = 2.417
    glass.inputs["Roughness"].default_value = .023
    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (*body, 1)
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = weight
    link = mat.node_tree.links.new
    link(glass.outputs[0], mix.inputs[1])
    link(diffuse.outputs[0], mix.inputs[2])
    link(mix.outputs[0], output.inputs["Surface"])
    return mat


def radial_lookup(points, origin):
    polar = sorted(
        (math.atan2(y-origin[1], x-origin[0]), x-origin[0], y-origin[1])
        for x, y in points
    )
    keys = [p[0] for p in polar]

    def radius(angle):
        angle = (angle + math.pi) % math.tau - math.pi
        index = bisect.bisect_right(keys, angle)
        _, ax, ay = polar[index - 1]
        _, bx, by = polar[index % len(keys)]
        ux, uy = math.cos(angle), math.sin(angle)
        cross = ux * (by - ay) - uy * (bx - ax)
        if abs(cross) < 1e-8:
            return math.hypot(ax, ay)
        return (ax * by - ay * bx) / cross

    return radius


def jewelcraft_gem(cut):
    bpy.ops.object.jewelcraft_gem_add(cut=cut, stone="DIAMOND", size=1.0)
    return bpy.context.view_layer.objects.active


def make_pear(model, coll):
    gem = jewelcraft_gem("PEAR")
    move(gem, coll)
    gem.name = "IGI envelope • Pink pear"
    gem.scale = (1, 1, 1)
    gem.data = gem.data.copy()
    vertices = gem.data.vertices
    source_outline = [v.co.xy for v in vertices]
    hull = [source_outline[i] for i in geometry.convex_hull_2d(source_outline)]
    source_radius = radial_lookup(hull, (0, 0))
    y0 = .40 * model["length"]
    target_radius = radial_lookup(model["pear"], (0, y0))
    depth = max(v.co.z for v in vertices) - min(v.co.z for v in vertices)
    for vertex in vertices:
        x, y, z = vertex.co
        angle = math.atan2(y, x)
        factor = target_radius(angle) / source_radius(angle)
        vertex.co = (x * factor, y0 + y * factor, z * model["depth"] / depth)
    # Preserve the exact IGI extents after mapping the finite asset vertices.
    x_max = max(abs(v.co.x) for v in vertices)
    y_min = min(v.co.y for v in vertices)
    y_span = max(v.co.y for v in vertices) - y_min
    for vertex in vertices:
        vertex.co.x *= model["width"] / (2 * x_max)
        vertex.co.y = (vertex.co.y - y_min) * model["length"] / y_span
    gem.location.z = .28
    gem["IGI_length_mm"] = model["length"]
    gem["IGI_width_mm"] = model["width"]
    gem["IGI_depth_mm"] = model["depth"]
    gem["Outline"] = "Face-up envelope fitted to inspiration and IGI extents"
    gem.data.materials.clear()
    for name, tone, body, weight in [
        ("Blush", (1.0, .78, .85), (.83, .27, .43), .12),
        ("Rose", (1.0, .67, .78), (.74, .20, .36), .14),
        ("Pale", (1.0, .87, .92), (.96, .44, .58), .10),
    ]:
        gem.data.materials.append(gem_material("Pink diamond • " + name, tone, body, weight))
    for face in gem.data.polygons:
        face.use_smooth = False
        center = face.center
        face.material_index = (0, 1, 0, 2, 0)[int(abs(center.x * 19 + center.y * 8)) % 5]
    return gem


def make_melee(model, coll, material):
    base = jewelcraft_gem("ROUND")
    base.data.materials.clear()
    base.data.materials.append(material)
    for face in base.data.polygons:
        face.use_smooth = False
    result = []
    for i, (x, y) in enumerate(model["melee"], 1):
        ob = base if i == 1 else base.copy()
        if i == 1:
            move(ob, coll)
        else:
            coll.objects.link(ob)
        ob.name = f"M{i:02} • White round"
        ob.location = (x, y, -.030)
        ob.scale = (model["diameter"],) * 3
        ob.rotation_euler.z = ((i * 7) % 18) * math.tau / (18 * 8)
        result.append(ob)
    return result


def make_halo_beads(model, gems, asset, addon, coll, material):
    # Run JewelCraft Auto Prongs against the actual stone lineup. Its native
    # curvature adjustment is evaluated before setting exact projected contact.
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in gems:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = gems[0]
    before = set(bpy.data.objects)
    status = bpy.ops.object.jewelcraft_prongs_auto_add(
        size_ratio=.30, height_ratio=.18, gap=.62, max_gap=.20,
        merge_distance=0.0, uniformity=0.0, size_step=.001,
        collection_name="JewelCraft • Auto Prongs trial", detalization=24,
    )
    trial = sorted(set(bpy.data.objects) - before, key=lambda ob: ob.name)
    assert "FINISHED" in status and len(trial) == 42, (status, len(trial))
    prongs_mesh = importlib.import_module(f"{addon}.operators.add_prongs.prongs_mesh")
    for index, bead in enumerate(model["beads"], 1):
        xy = Vector((*bead["xy"], 0))
        native = min(trial, key=lambda ob: (ob.location.xy - xy.xy).length)
        trial.remove(native)
        correction = (native.location.xy - xy.xy).length
        assert correction < .45
        bpy.data.objects.remove(native, do_unlink=True)
        bm = prongs_mesh.create_prong(bead["diameter"], .126, .20, .56, .0, 32)
        try:
            ob = asset.bm_to_scene(bm, coll, name=f"P{index:02} • {bead['side'].title()}", color=(.8, .8, .8, 1))
        finally:
            bm.free()
        ob.location = xy
        ob.data.materials.clear()
        ob.data.materials.append(material)
        for face in ob.data.polygons:
            face.use_smooth = True
        ob["Adjacent melee"] = " / ".join(f"M{i+1:02}" for i in bead["pair"])
        ob["JewelCraft auto-placement XY adjustment mm"] = float(correction)
        ob["Projected overlap mm"] = model["measures"]["bead_overlap"]
    bpy.data.collections.remove(bpy.data.collections["JewelCraft • Auto Prongs trial"])


def platinum_face(model, coll, material):
    origin = (0, .40 * model["length"])
    inner_radius = radial_lookup(model["pear"], origin)
    outer_radius = radial_lookup(model["rim"], origin)
    rays = 480
    verts = []
    for end, inset, z in [
        ("outer", -.12, -.54), ("outer", -.015, -.42), ("outer", 0, -.26),
        ("outer", -.07, -.17), ("inner", -.13, -.11), ("inner", -.20, -.19),
        ("inner", -.20, -.47), ("inner", -.12, -.54),
    ]:
        for i in range(rays):
            angle = i * math.tau / rays
            boundary = outer_radius(angle) if end == "outer" else inner_radius(angle)
            r = boundary + inset
            verts.append((origin[0] + r * math.cos(angle), origin[1] + r * math.sin(angle), z))
    faces = []
    for level in range(8):
        a, b = rays * level, rays * ((level + 1) % 8)
        for i in range(rays):
            j = (i + 1) % rays
            faces.append((a + i, a + j, b + j, b + i))
    mesh_object("Pt950 • Visible rim and halo face", verts, faces, coll, material, smooth=True)


def make_claws(model, coll, material):
    for index, outline in enumerate(model["claws"], 1):
        center = sum((Vector(point) for point in outline), Vector((0, 0))) / len(outline)
        vertices = []
        for scale, z in [(.82, -.27), (1, .30), (.96, .62), (.75, .80), (.32, .93)]:
            for point in outline:
                xy = center + (Vector(point) - center) * scale
                vertices.append((*xy, z))
        n = len(outline)
        faces = [tuple(reversed(range(n)))]
        for row in range(4):
            for i in range(n):
                j = (i + 1) % n
                faces.append((row*n+i, row*n+j, (row+1)*n+j, (row+1)*n+i))
        faces.append(tuple(range(4*n, 5*n)))
        mesh_object(f"C{index:02} • Center claw", vertices, faces, coll, material, smooth=True)


def make_rings(model, coll, material):
    for i, ring in enumerate(model["rings"]):
        bpy.ops.mesh.primitive_torus_add(
            location=(*ring["xy"], -.18), major_segments=80, minor_segments=24,
            major_radius=(ring["outer"] + ring["inner"]) / 2,
            minor_radius=(ring["outer"] - ring["inner"]) / 2,
        )
        ob = bpy.context.object
        ob.name = ("Left" if i == 0 else "Right") + " • Chain attachment"
        move(ob, coll)
        ob.data.materials.append(material)
        for face in ob.data.polygons:
            face.use_smooth = True


def aim(ob, at):
    ob.rotation_euler = (Vector(at) - ob.location).to_track_quat("-Z", "Y").to_euler()


def studio(scene, coll, middle):
    scene.world = bpy.data.worlds.new("Studio • White")
    scene.world.use_nodes = True
    world_nodes = scene.world.node_tree.nodes
    world_nodes.get("Background").inputs["Color"].default_value = (.83, .88, .98, 1)
    world_nodes.get("Background").inputs["Strength"].default_value = .51
    background = pbr("Ivory studio", (.89, .91, .92), 0, .72)
    ground_shader = background.node_tree.nodes.get("Principled BSDF")
    ground_shader.inputs["Emission Color"].default_value = (.85, .87, .90, 1)
    ground_shader.inputs["Emission Strength"].default_value = .34
    mesh_object("Ground", [(-150, -150, -3.65), (150, -150, -3.65),
                          (150, 150, -3.65), (-150, 150, -3.65)],
                [(0, 1, 2, 3)], coll, background)
    for name, pos, energy, size, shape in [
        ("Large softbox", (-6.5, 9, 14), 1430, 11.0, "DISK"),
        ("Bright strip", (7, 1, 10), 1220, 7.0, "RECTANGLE"),
        ("Fill panel", (0, -5, 8), 620, 6.0, "DISK"),
    ]:
        light = bpy.data.lights.new(name, "AREA")
        light.energy = energy
        light.shape = shape
        light.size = size
        if shape == "RECTANGLE":
            light.size_y = size * .38
        ob = bpy.data.objects.new(name, light)
        coll.objects.link(ob)
        ob.location = (pos[0], middle + pos[1], pos[2])
        aim(ob, (0, middle, 0))
    # Off-camera black and white cards put crisp light-dark breaks into the
    # platinum and stone reflections.
    for x, y, z, w, h, val in [
        (-6, -.5, 8, 3.2, 13, .015), (4.7, 4.2, 9, 1.8, 8, .035),
        (-2.8, 6, 8, 5.0, 2.7, .94), (5, -4.2, 7.5, 3.2, 5.4, .97),
    ]:
        card = mesh_object("Reflection card",
                           [(-w/2, -h/2, 0), (w/2, -h/2, 0), (w/2, h/2, 0), (-w/2, h/2, 0)],
                           [(0, 1, 2, 3)], coll, pbr("Card", (val,)*3, 0, .4))
        card.location = (x, middle+y, z)
        aim(card, (0, middle, 0))
        card.visible_camera = False
        card.visible_shadow = False
        card.visible_diffuse = False


def build(model, addon, preview):
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in list(bpy.data.collections):
        if coll != bpy.context.collection:
            bpy.data.collections.remove(coll)
    bpy.context.collection.name = "Work"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = .001
    scene.unit_settings.length_unit = "MILLIMETERS"
    scene["Scope"] = "Orthographic face-up concept. Seats and gallery remain for bench CAD."
    scene["Measurements mm"] = json.dumps(model["measures"])
    metal = pbr("Pt950 • Polished platinum", (.77, .79, .81), 1, .145)
    white = gem_material("White round brilliant", (.98, .99, 1), (.83, .91, .98), .13)
    center = group("01 • Pink pear")
    halo = group("02 • White halo diamonds")
    shared = group("03 • Shared halo prongs")
    claws = group("04 • Center claws")
    face = group("05 • Platinum face and side attachments")
    stage = group("Studio • Render only")
    make_pear(model, center)
    melee = make_melee(model, halo, white)
    bpy.context.view_layer.update()
    asset = importlib.import_module(f"{addon}.lib.asset")
    make_halo_beads(model, melee, asset, addon, shared, metal)
    platinum_face(model, face, metal)
    make_claws(model, claws, metal)
    make_rings(model, face, metal)
    middle = model["length"] / 2
    studio(scene, stage, middle)
    camera = bpy.data.cameras.new("Face-up • Orthographic")
    camera.type = "ORTHO"
    camera.ortho_scale = 16.3
    ob = bpy.data.objects.new(camera.name, camera)
    stage.objects.link(ob)
    ob.location = (0, middle, 36)
    ob.rotation_euler = (0, 0, 0)
    scene.camera = ob
    for item in stage.objects:
        item.hide_set(True)
    ob.hide_set(False)
    for item in bpy.context.selected_objects:
        item.select_set(False)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                region = area.spaces.active.region_3d
                region.view_location = (0, middle, 0)
                region.view_distance = 20
                region.view_rotation = Euler((0, 0, 0)).to_quaternion()
                region.view_perspective = "ORTHO"
                area.spaces.active.overlay.show_floor = False
                area.spaces.active.overlay.show_axis_x = False
                area.spaces.active.overlay.show_axis_y = False
                area.spaces.active.shading.color_type = "MATERIAL"
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16 if preview else 96
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 12
    scene.cycles.transmission_bounces = 9
    scene.cycles.glossy_bounces = 6
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 1140
    scene.render.resolution_percentage = 53 if preview else 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    stem = OUT / f"pear-{model['key']}"
    if preview:
        scene.render.filepath = str(stem) + "-preview.png"
    else:
        scene.render.filepath = f"//{stem.name}-front.png"
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(stem.with_suffix(".blend")))
    bpy.ops.render.render(write_still=True)
    print(f"VERIFIED BUILD {model['carats']} ct: {len(halo.objects)} melee, {len(shared.objects)} prongs, "
          f"{len(claws.objects)} center claws, {len(face.objects) - 1} attachment loops", flush=True)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    addon = next(module for module in bpy.context.preferences.addons.keys() if module.endswith(".jewelcraft"))
    for model in MODELS:
        if not (set(argv) & {"104", "151"}) or model["key"] in argv:
            build(model, addon, "--preview" in argv)
