"""Assemble each pendant in Blender from the solids, render four views and export GLB.

Run after build_solids.py:

    blender --background --python-exit-code 2 --python build_blender.py

Options after "--": variant names such as 106-29, any of front angle side rear gallery, --preview, --fine.
--preview renders quickly into cad/build/previews and writes no .blend or GLB; with --fine as well,
at full quality.  gallery is a fifth view, from behind and to one side, rendered only when named.
"""
import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cad"
ART = ROOT / "assets"
RENDERS = OUT / "build" / "renders"       # full renders; make_plates.py turns them into the page's images
PREVIEWS = OUT / "build" / "previews"
VIEWS = {
    "front": (0, 0, 1),
    "angle": (.70, .10, .70),
    "side": (1, 0, 0),
    "rear": (0, 0, -1),
    "gallery": (.74, -.20, -.64),
}
EXTRA_VIEWS = ("gallery",)   # rendered only when named
PARTS = [  # name in the solids bundle, object name
    ("rail", "Halo rail and centre seat"),
    ("prongs", "{prongs} shared beads"),
    ("claws", "{claws} centre claws"),
    ("gallery", "Gallery: back frame and {struts} bars"),
    ("eyes", "2 chain eyes"),
]
SHARP = math.radians(38)
WORLD = .38               # strength of the even studio light
LENS_CARD = 20            # mm: a dark card around the lens, for the views that face the stones
CARD_VIEWS = ("front", "angle")
# The first facet a ray meets inside a centre stone gets a random strength (see center_material),
# so how much light a stone gives back depends on its cut.  Set on each stone's front render with
# 21 halo stones so that both come out the same pink.  A stone not listed gets 1.
INNER_LIGHT = {"LG843602894": 1.4}


def group(name, parent=None):
    coll = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(coll)
    return coll


def hide(coll):
    """Out of renders, and switched off with the eye in the outliner."""
    coll.hide_render = True

    def find(layer):
        if layer.collection == coll:
            return layer
        return next((hit for hit in map(find, layer.children) if hit), None)
    find(bpy.context.view_layer.layer_collection).hide_viewport = True


def mesh_object(name, vertices, faces, coll, material, smooth=True):
    faces = np.asarray(faces, np.int32)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set("co", np.asarray(vertices, np.float32).ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3, dtype=np.int32))
    mesh.polygons.foreach_set("loop_total", np.full(len(faces), 3, np.int32))
    mesh.update(calc_edges=True)
    assert not mesh.validate(), name
    if smooth:
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=SHARP)
    else:
        mesh.shade_flat()
    ob = bpy.data.objects.new(name, mesh)
    coll.objects.link(ob)
    if smooth:
        # The booleans leave hairline triangles.  Shading normals weighted by face area keep one
        # of them from tilting the light on a smooth surface.
        weighted = ob.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
        weighted.mode = "FACE_AREA"
        weighted.keep_sharp = True
    if material:
        mesh.materials.append(material)
    return ob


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
    mat.diffuse_color = (*body, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    glass = nodes.new("ShaderNodeBsdfGlass")
    glass.inputs["Color"].default_value = (*color, 1)
    glass.inputs["IOR"].default_value = 2.417
    glass.inputs["Roughness"].default_value = .02
    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (*body, 1)
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = weight
    link = mat.node_tree.links.new
    link(glass.outputs[0], mix.inputs[1])
    link(diffuse.outputs[0], mix.inputs[2])
    link(mix.outputs[0], output.inputs["Surface"])
    return mat


def center_material(name, depth, light=1):
    """The centre stones' fancy vivid pink, the same for both.

    Glass that holds a pink absorption and is lit from inside.  Every facet a ray meets from
    within the stone gives off a little pink light, and the first such facet gives off more, at a
    strength of its own, so the pavilion reads as a mosaic of dark and bright facets the way a cut
    stone does.  An even glow over the whole stone matched the color too, but lifted the dark
    facets with the rest and left the stone milky and flat.

    Matched on the front render halfway between two photographs the user supplied, IGI
    LG843602894 held in tweezers and a 1.39 ct fancy vivid pink on grey: in color, and in how far
    the stone runs from dark facets to bright ones.  The absorption is set for a stone 3.61 mm
    deep and scales with its depth, so a smaller stone comes out the same color.  `light` scales
    the light inside, for a stone whose cut gives back less (INNER_LIGHT).
    """
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (.80, .42, .44, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    link = mat.node_tree.links.new

    def node(kind, **inputs):
        made = nodes.new(kind)
        for key, value in inputs.items():
            made.inputs[key].default_value = value
        return made

    def added(first, second):
        both = node("ShaderNodeAddShader")
        link(first.outputs[0], both.inputs[0])
        link(second.outputs[0], both.inputs[1])
        return both

    def math(operation, first, second):
        made = node("ShaderNodeMath")
        made.operation = operation
        for socket, value in zip(made.inputs, (first, second)):
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                link(value, socket)
        return made.outputs[0]

    output = node("ShaderNodeOutputMaterial")
    glass = node("ShaderNodeBsdfGlass", Color=(1, .91, .93, 1), IOR=2.417, Roughness=.02)
    geometry = node("ShaderNodeNewGeometry")
    inside = geometry.outputs["Backfacing"]
    # One random number per facet, from its normal snapped to a grid so the whole facet agrees.
    # The offset keeps the normals off the grid lines.
    shift = node("ShaderNodeVectorMath")
    shift.operation = "ADD"
    shift.inputs[1].default_value = (.017, .019, .023)
    snap = node("ShaderNodeVectorMath")
    snap.operation = "SNAP"
    snap.inputs[1].default_value = (.04, .04, .04)
    noise = node("ShaderNodeTexWhiteNoise")
    noise.noise_dimensions = "3D"
    link(geometry.outputs["True Normal"], shift.inputs[0])
    link(shift.outputs[0], snap.inputs[0])
    link(snap.outputs[0], noise.inputs["Vector"])
    each = math("MULTIPLY", math("POWER", noise.outputs["Value"], 1.4), 1.72 * light)   # most facets low
    first = math("LESS_THAN", node("ShaderNodeLightPath").outputs["Ray Depth"], 1.5)
    mosaic = node("ShaderNodeEmission", Color=(1, .31, .37, 1))
    link(math("MULTIPLY", math("MULTIPLY", each, first), inside), mosaic.inputs["Strength"])
    fill = node("ShaderNodeEmission", Color=(1, .28, .33, 1))
    link(math("MULTIPLY", inside, .09 * light), fill.inputs["Strength"])
    scale = 3.61 / depth
    absorb = node("ShaderNodeVolumeAbsorption", Color=(.97, .44, .47, 1), Density=.13 * scale)
    link(added(added(glass, mosaic), fill).outputs[0], output.inputs["Surface"])
    link(absorb.outputs[0], output.inputs["Volume"])
    return mat


def jewelcraft_gem(cut, coll):
    bpy.ops.object.jewelcraft_gem_add(cut=cut, stone="DIAMOND", size=1.0)
    gem = bpy.context.view_layer.objects.active
    for old in list(gem.users_collection):
        old.objects.unlink(gem)
    coll.objects.link(gem)
    gem.select_set(False)
    return gem


def center_gem(model, measures, bundle, coll, material):
    """The plane-cut pear from the solids, registered with JewelCraft as a pear diamond."""
    gem = jewelcraft_gem("PEAR", coll)
    stock = gem.data
    centre = measures["center"]
    # The object origin sits at the base of the girdle, like JewelCraft's own gems.
    origin = Vector((0, 0, centre["girdle_z"]))
    vertices = bundle["stone_v"] - np.asarray(origin, np.float32)
    temp = mesh_object("temp", vertices, bundle["stone_f"], coll, material, smooth=False)
    gem.data = temp.data
    bpy.data.objects.remove(temp)
    bpy.data.meshes.remove(stock)
    gem.data.name = gem.name = f"Pink pear {model['carats']} ct • IGI {model['report']}"
    gem.location = origin
    for label, value in [("IGI report", model["report"]), ("Report date", model["report_date"]),
                         ("Carat weight", float(model["carats"])), ("Length mm", model["length"]),
                         ("Width mm", model["width"]), ("Depth mm", model["depth"]),
                         ("Table %", centre["table_pct"]), ("Crown height %", centre["crown_pct"]),
                         ("Pavilion depth %", centre["pavilion_pct"]),
                         ("Total depth %", centre["total_depth_pct"]),
                         ("Girdle", model["girdle"]), ("Culet", model["culet"]),
                         ("Colour", model["color"]), ("Clarity", model["clarity"]),
                         ("Fluorescence", model["fluorescence"]),
                         ("Modelled carat weight", round(centre["carats_modelled"], 4)),
                         ("Outline", "Traced from the supplier's face-up photograph")]:
        gem[label] = value
    return gem


def melee_gems(model, bundle, coll, material):
    base = jewelcraft_gem("ROUND", coll)
    base.data.materials.clear()
    base.data.materials.append(material)
    base.data.shade_flat()
    diameter = float(bundle["melee_diameter"])
    gems = []
    for i, frame in enumerate(bundle["melee_frames"], 1):
        gem = base if i == 1 else base.copy()
        if i > 1:
            coll.objects.link(gem)
        gem.name = f"M{i:02} • White round {diameter:.2f} mm"
        matrix = Matrix.Identity(4)
        for row in range(3):
            matrix[row][:3] = [float(v) * diameter for v in frame[row][:3]]
            matrix[row][3] = float(frame[row][3])
        # Turn each stone about its own axis so the facets do not line up.
        gem.matrix_world = matrix @ Matrix.Rotation(((i * 7) % 18) * math.tau / 144, 4, "Z")
        gem["Diameter mm"] = diameter
        gem["Quality"] = "D-E-F, VS-VVS, lab-grown round brilliant"
        gems.append(gem)
    return gems


def setup_stage():
    scene = bpy.context.scene
    stage = group("Studio • Render only")
    scene.world = bpy.data.worlds.new("Soft neutral studio")
    scene.world.use_nodes = True
    world = scene.world.node_tree.nodes.get("Background")
    world.inputs["Color"].default_value = (.93, .90, .94, 1)
    world.inputs["Strength"].default_value = WORLD
    background = pbr("Backdrop", (.79, .75, .76), 0, .78)
    shader = background.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Emission Color"].default_value = (.72, .66, .69, 1)
    shader.inputs["Emission Strength"].default_value = .36
    corners = np.array([(-80, -80, 0), (80, -80, 0), (80, 80, 0), (-80, 80, 0)], np.float32)
    ground = mesh_object("Studio backdrop", corners, [(0, 1, 2), (0, 2, 3)], stage, background, smooth=False)
    ground.hide_viewport = True   # renders, but stays out of the way when orbiting to the back
    camera = bpy.data.cameras.new("Orthographic")
    camera.type = "ORTHO"
    camera.ortho_scale = 16.8
    cam = bpy.data.objects.new("CAD viewing camera", camera)
    stage.objects.link(cam)
    scene.camera = cam
    # A diamond seen face-up mirrors whatever is behind the viewer.  Without something dark
    # there the halo stones come out as pale as the metal around them.
    card = pbr("Lens card", (.012, .012, .014), 0, 1)
    half = LENS_CARD / 2
    corners = np.array([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)], np.float32)
    lens = mesh_object("Lens card", corners, [(0, 1, 2), (0, 2, 3)], stage, card, smooth=False)
    lens.visible_camera = lens.visible_shadow = False
    lens.hide_viewport = True
    lights = []
    for name, pos, energy, size, shape in [
        ("Key softbox", (-6, 7, 11), 1850, 9, "DISK"),
        ("Strip softbox", (7, 4, 6), 1040, 7, "RECTANGLE"),
        ("Bottom fill", (1, -7, 9), 740, 7, "DISK"),
        ("Edge light", (-6, 0, -6), 800, 5, "RECTANGLE"),
    ]:
        light = bpy.data.lights.new(name, "AREA")
        light.energy = energy
        light.shape = shape
        light.size = size
        if shape == "RECTANGLE":
            light.size_y = size * .38
        ob = bpy.data.objects.new(name, light)
        stage.objects.link(ob)
        lights.append((ob, pos))
    return stage, cam, ground, lens, lights


def orient_stage(stage, view, center):
    coll, cam, ground, lens, lights = stage
    front = Vector(VIEWS[view]).normalized()
    side = Vector((0, 1, 0)).cross(front).normalized()
    up = front.cross(side)
    cam.location = center + front * 36
    orientation = Matrix((side, up, front)).transposed().to_euler()
    cam.rotation_euler = orientation
    ground.location = center - front * 8.0
    ground.rotation_euler = orientation
    lens.location = center + front * 44
    lens.rotation_euler = orientation
    lens.hide_render = view not in CARD_VIEWS   # a flat back facing the lens would mirror the card
    for ob, (x, y, z) in lights:
        ob.location = center + side * x + up * y + front * z
        ob.rotation_euler = (center - ob.location).to_track_quat("-Z", "Y").to_euler()


def export_glb(model, measures, metal, pear, melee):
    """Keep +Y toward the point and +Z toward the viewer.  The root scales mm to m.

    `metal` is the lighter mesh of the casting body, made only for this export.
    """
    scene = bpy.context.scene
    coll = bpy.data.collections.new("Temporary GLB export")
    scene.collection.children.link(coll)
    root = bpy.data.objects.new(f"Pink pear halo {model['carats']} ct", None)
    coll.objects.link(root)
    root.scale = (.001,) * 3
    root["Dimensions"] = json.dumps({k: v for k, v in measures.items() if k != "center"})
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    root.select_set(True)
    # Tuned in the page's viewer so the front view comes out the same color as the renders.
    pink = [pbr("Pink diamond • rose", (.93, .459, .485), .45, .15),
            pbr("Pink diamond • blush", (1.0, .589, .606), .39, .13),
            pbr("Pink diamond • pale", (1.0, .730, .739), .32, .12)]
    for mat in pink:   # base color cannot pass full red: a little light of its own makes up the rest
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Emission Color"].default_value = (1, 0, 0, 1)
        shader.inputs["Emission Strength"].default_value = .031
    white = pbr("White diamond", (.82, .88, .95), .49, .115)
    for ob in [metal, pear, *melee]:
        copy = ob.copy()
        coll.objects.link(copy)
        copy.parent = root
        copy.select_set(True)
        if ob is metal:
            continue
        copy.data = copy.data.copy()
        copy.data.materials.clear()
        for mat in pink if ob is pear else [white]:
            copy.data.materials.append(mat)
        if ob is pear:
            # Three flat tones over the facets stand in for refraction in the web viewer.
            for face in copy.data.polygons:
                normal = face.normal
                face.material_index = int(abs(normal.x * 7 + normal.y * 5 + normal.z * 3) * 4) % 3
    bpy.ops.export_scene.gltf(
        filepath=str(ART / f"pear-{model['key']}.glb"), export_format="GLB",
        use_selection=True, export_yup=False, export_extras=True,
        export_animations=False, export_texcoords=False, export_apply=True)
    for ob in list(coll.objects):
        data = ob.data if ob.type == "MESH" and ob.data.users == 1 else None
        bpy.data.objects.remove(ob, do_unlink=True)
        if data:
            bpy.data.meshes.remove(data)
    bpy.data.collections.remove(coll)


def notes(model, measures):
    centre = measures["center"]
    lines = [
        f"Pink pear halo pendant, {model['carats']} ct centre, Pt950.  All dimensions in millimetres.",
        "",
        f"Centre stone   IGI {model['report']}: {model['length']} x {model['width']} x {model['depth']} mm, "
        f"table {centre['table_pct']:.0f}%, crown {centre['crown_pct']:.0f}%, pavilion {centre['pavilion_pct']:.0f}%, "
        f"girdle {centre['girdle_mm']:.2f} mm, pointed culet.",
        f"               Modelled weight {centre['carats_modelled']:.3f} ct.  Outline traced from the supplier photograph.",
        f"Halo           {measures['melee_count']} x {measures['melee_diameter']:.2f} mm round, leaning out "
        f"{measures['halo_tilt_deg']:.0f} degrees, pitch {measures['melee_pitch']:.3f} mm, {model['setting']['rim_style']} edge "
        f"{model['setting']['rim']:.2f} mm outside the girdles.",
        f"               The row bows with the pear: {measures['halo_bow']:.2f} mm from the flanks back to the point.  Under the "
        f"scalloped lip the wall is a smooth band, {measures['halo_band']:.2f} to {measures['halo_band_max']:.2f} mm tall, "
        f"on a {measures['band_foot']} foot.",
        f"Gaps           pear girdle to halo {measures['center_margin']:.2f} mm seen from the front, melee to melee "
        f"{measures['melee_spacing']:.3f} mm, seats cut {measures['seat_clearance']:.3f} mm clear.",
        f"Centre height  girdle against the tops of the halo stones: {measures['stone_above_halo']:+.2f} mm at the flanks, "
        f"{measures['stone_above_point']:+.2f} mm at the point, {measures['stone_above_base']:+.2f} mm at the base.  Table "
        f"{measures['crown_above_halo']:.2f} mm above the halo.",
        f"Setting        {measures['prongs']} shared prongs {measures['prong_diameter']:.2f} mm, "
        f"{measures['claws']} centre claws {measures['claw_width']:.2f} mm wide reaching {measures['claw_reach']:.2f} mm.",
        f"Body           {measures['body_height']:.2f} x {measures['body_width']:.2f} mm, "
        f"{measures['overall_depth']:.2f} mm deep, table to back {measures['table_to_back']:.2f} mm.",
        f"Gallery        flat back frame {measures['back_thickness']:.2f} mm thick, rear face {measures['culet_cover']:.2f} mm behind "
        f"the culet, set in {measures['back_inset']:.2f} mm from the halo's edge at the flanks and "
        f"{measures['back_inset_ends']:.2f} mm at the point and base.",
        f"               {measures['back_gap']:.2f} mm clear of the halo on {measures['struts']} bars that lean in "
        f"{measures['gallery_slant_deg'][0]:.0f} to {measures['gallery_slant_deg'][1]:.0f} degrees.  "
        f"Least metal outside a halo seat {measures['seat_wall']:.2f} mm.",
        f"Chain eyes     2 x {measures['eye_bore']:.2f} mm bore, {measures['eye_span']:.2f} mm across the pair.",
        f"Metal          {measures['metal_volume_mm3']:.1f} mm3, {measures['metal_mass_g']:.2f} g in Pt950Ru at 20.7 g/cm3.",
        "",
        "Collections: stones, the single casting body, and the same metal split into parts",
        "(switched off, turn on with the eye).  Seat cutters show the clearance cut around every stone.",
    ]
    text = bpy.data.texts.new("Bench notes")
    text.write("\n".join(lines) + "\n")


def build(model, preview, view_list, fine=False):
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.texts, bpy.data.cameras, bpy.data.lights,
                  bpy.data.worlds):
        for item in list(block):
            block.remove(item)
    name = f"pear-{model['key']}"
    bundle = np.load(OUT / "build" / f"{name}-parts.npz")
    measures = json.loads((OUT / f"{name}-measurements.json").read_text())
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = .001
    scene.unit_settings.length_unit = "MILLIMETERS"

    metal = pbr("Pt950 • Polished platinum", (.77, .79, .81), 1, .176)
    cutter = pbr("Seat cutters", (.95, .45, .15), 0, .5)
    white = gem_material("White round brilliant", (.98, .99, 1), (.83, .91, .98), .11)
    pink = center_material("Fancy vivid pink diamond", model["depth"], INNER_LIGHT.get(model["report"], 1))

    stones = group("01 • Centre stone and melee")
    casting = group("02 • Pt950 casting body")
    parts = group("03 • Setting parts (same metal, split)")
    cutters = group("04 • Seat cutters")
    pear = center_gem(model, measures, bundle, stones, pink)
    melee = melee_gems(model, bundle, stones, white)
    body = mesh_object("Pt950 setting • one casting body", bundle["metal_v"], bundle["metal_f"], casting, metal)
    body["Volume mm3"] = measures["metal_volume_mm3"]
    body["Mass g (Pt950Ru)"] = measures["metal_mass_g"]
    for part, label in PARTS:
        mesh_object(label.format(**measures), bundle[part + "_v"], bundle[part + "_f"], parts, metal)
    mesh_object("Stone clearance, drill holes and azures", bundle["seats_v"], bundle["seats_f"], cutters, cutter)
    hide(parts)
    hide(cutters)
    scene["Project"] = "Pink pear halo pendant: {rim} halo of {count} melee, talon claws, tapered open gallery".format(
        rim=model["setting"]["rim_style"], count=model["count"])
    scene["Measurements mm"] = json.dumps(measures)
    notes(model, measures)

    stage = setup_stage()
    rim_y = [p[1] for p in model["rim"]]
    back_z = measures["center"]["table_z"] - measures["table_to_back"]
    center = Vector((0, (max(rim_y) + min(rim_y)) / 2, (measures["center"]["table_z"] + back_z) / 2))
    orient_stage(stage, "front", center)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                region = area.spaces.active.region_3d
                region.view_location = center
                region.view_distance = 21
                region.view_rotation = (1, 0, 0, 0)
                region.view_perspective = "ORTHO"
                area.spaces.active.overlay.show_floor = False
                area.spaces.active.overlay.show_axis_x = False
                area.spaces.active.overlay.show_axis_y = False
                area.spaces.active.shading.color_type = "MATERIAL"
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 72 if fine or not preview else 20
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 12
    scene.cycles.transmission_bounces = 9
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.resolution_x = 980
    scene.render.resolution_y = 1050
    scene.render.resolution_percentage = 100 if fine or not preview else 70
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if not preview:
        light = mesh_object("Pt950 setting", bundle["web_v"], bundle["web_f"], casting, metal)
        export_glb(model, measures, light, pear, melee)
        mesh = light.data
        bpy.data.objects.remove(light, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        scene.render.filepath = f"//build/renders/{name}-front.png"
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / f"{name}-full.blend"), compress=True)
    for view in view_list:
        orient_stage(stage, view, center)
        dest = Path(os.environ.get("PEAR_CAD_PREVIEW_DIR", PREVIEWS)) if preview else RENDERS
        dest.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(dest / f"{name}-{view}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    chosen = [v for v in VIEWS if v in args] or [v for v in VIEWS if v not in EXTRA_VIEWS]
    models = json.loads((OUT / "layout.json").read_text())
    named = {model["key"] for model in models} & set(args)
    for model in models:
        if model["key"] in named or not named:
            build(model, "--preview" in args, chosen, "--fine" in args)
