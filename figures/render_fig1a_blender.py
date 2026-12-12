import math
import os
import bpy
from mathutils import Vector

from pathlib import Path
OUT_DIR = str(Path(__file__).resolve().parent)
os.makedirs(OUT_DIR, exist_ok=True)
OUT_PNG = os.path.join(OUT_DIR, "fig1a_scene.png")

# Reset scene cleanly
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Render engine: Cycles CPU (deterministic, clean studio contact shadows, transparent RGBA)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 36
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.transparent_max_bounces = 4
scene.cycles.seed = 2718

scene.render.resolution_x = 1620
scene.render.resolution_y = 1340
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.compression = 15

# Crisp studio color management for sculpted face shading on white print page
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = -0.35

# Subtle cool ambient fill so shadow faces retain sculpted architectural contrast
world = bpy.data.worlds.new("StudioWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.94, 0.96, 0.99, 1.0)
    bg.inputs[1].default_value = 0.22


def hex_to_linear(hex_str):
    h = hex_str.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def srgb_to_lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (srgb_to_lin(r), srgb_to_lin(g), srgb_to_lin(b), 1.0)


def make_matte_mat(name, hex_color, roughness=0.72, specular=0.25):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = hex_to_linear(hex_color)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    return mat


# Inspection palette + sculpted architectural cool-gray neutrals
mat_station_base = make_matte_mat("StationBase", "#B8C2CE", roughness=0.78, specular=0.18)
mat_station_top = make_matte_mat("StationTop", "#D8DFE8", roughness=0.72, specular=0.18)
mat_station_trim = make_matte_mat("StationTrim", "#6C7887", roughness=0.68, specular=0.25)
mat_body_light = make_matte_mat("BodyLight", "#B5C0CC", roughness=0.66, specular=0.26)
mat_navy = make_matte_mat("P1Navy", "#203F5A", roughness=0.62, specular=0.28)
mat_slate = make_matte_mat("P1Slate", "#404852", roughness=0.72, specular=0.22)
mat_ochre = make_matte_mat("P1Ochre", "#CF592E", roughness=0.64, specular=0.26)
mat_teal = make_matte_mat("P1Teal", "#007D78", roughness=0.62, specular=0.28)
mat_wheel = make_matte_mat("WheelDark", "#252B33", roughness=0.82, specular=0.12)
mat_floor_pad = make_matte_mat("FloorPad", "#CFD7E0", roughness=0.86, specular=0.06)


def add_beveled_box(name, loc, size, mat, bevel=0.032, rot_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (size[0], size[1], size[2])
    obj.rotation_euler = (0.0, 0.0, rot_z)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = bevel
    mod.segments = 3
    mod.limit_method = "ANGLE"
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


def add_cylinder(name, loc, radius, depth, mat, rot=(0.0, 0.0, 0.0), vertices=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    return obj


# Shadow catcher floor plane (transparent RGBA with soft studio contact shadows!)
bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0.0, 0.0, 0.0))
floor = bpy.context.active_object
floor.name = "ShadowCatcherFloor"
floor.is_shadow_catcher = True
floor.data.materials.append(make_matte_mat("FloorMat", "#FFFFFF", roughness=0.9))


# Build Station u (left-back: specialist inspection console, profile p)
def build_station_u(cx, cy):
    # Subtle floor bay pad
    add_beveled_box("BayPad_u", (cx, cy, 0.012), (1.58, 1.18, 0.024), mat_floor_pad, bevel=0.008)
    # Main bench body
    add_beveled_box("Bench_u", (cx, cy, 0.23), (1.28, 0.84, 0.46), mat_station_base, bevel=0.032)
    # Clean light worktop slab
    add_beveled_box("Top_u", (cx, cy, 0.475), (1.32, 0.88, 0.05), mat_station_top, bevel=0.014)
    # Vertical specialist diagnostic panel at rear
    add_beveled_box("Panel_u", (cx, cy + 0.28, 0.83), (0.98, 0.14, 0.68), mat_station_base, bevel=0.026)
    # Recessed navy status screen band indicating profile-p requirement
    add_beveled_box("Screen_u", (cx, cy + 0.205, 0.88), (0.76, 0.03, 0.34), mat_navy, bevel=0.010)
    # Side vertical indicator bar
    add_beveled_box("Trim_u", (cx - 0.56, cy - 0.415, 0.24), (0.06, 0.03, 0.36), mat_navy, bevel=0.008)


# Build Station v (right-back: flexible inspection column, profile p or q)
def build_station_v(cx, cy):
    add_beveled_box("BayPad_v", (cx, cy, 0.012), (1.58, 1.18, 0.024), mat_floor_pad, bevel=0.008)
    add_beveled_box("Bench_v", (cx, cy, 0.23), (1.28, 0.84, 0.46), mat_station_base, bevel=0.032)
    add_beveled_box("Top_v", (cx, cy, 0.475), (1.32, 0.88, 0.05), mat_station_top, bevel=0.014)
    # Dual-interface inspection pedestal / column
    add_cylinder("ColBase_v", (cx, cy + 0.14, 0.54), 0.24, 0.08, mat_station_trim)
    add_cylinder("ColShaft_v", (cx, cy + 0.14, 0.84), 0.13, 0.56, mat_station_base)
    # Dual-capability collar rings (navy + teal -> accepts p or q!)
    add_cylinder("ColRingP_v", (cx, cy + 0.14, 0.96), 0.145, 0.085, mat_navy)
    add_cylinder("ColRingQ_v", (cx, cy + 0.14, 0.84), 0.145, 0.085, mat_teal)
    add_cylinder("ColCap_v", (cx, cy + 0.14, 1.15), 0.16, 0.07, mat_station_trim)


# Build Profile-p robot chassis (compact heavy sensor rover; p2 has ochre backup bands!)
def build_robot_p(name, cx, cy, is_backup=False, rot_z=0.12):
    parent = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(parent)
    parent.location = (cx, cy, 0.0)
    parent.rotation_euler = (0.0, 0.0, rot_z)

    # Four cylindrical wheels
    for dx in (-0.23, 0.23):
        for dy in (-0.25, 0.25):
            w = add_cylinder(f"{name}_wheel_{dx}_{dy}", (dx, dy, 0.095), 0.095, 0.07, mat_wheel, rot=(math.pi / 2, 0.0, 0.0))
            w.parent = parent

    # Chassis body
    body = add_beveled_box(f"{name}_body", (0.0, 0.0, 0.22), (0.72, 0.48, 0.24), mat_body_light, bevel=0.036)
    body.parent = parent

    # Navy profile-p top sensor housing
    top_mat = mat_navy
    head = add_beveled_box(f"{name}_head", (0.04, 0.0, 0.39), (0.44, 0.34, 0.14), top_mat, bevel=0.026)
    head.parent = parent

    # Sensor turret lens facing stations (+Y)
    turret = add_cylinder(f"{name}_turret", (0.04, 0.10, 0.49), 0.095, 0.08, mat_station_trim)
    turret.parent = parent

    # Visual backup stripe distinction for p2 (two crisp ochre bands!)
    if is_backup:
        for dx in (-0.18, 0.18):
            stripe = add_beveled_box(f"{name}_stripe_{dx}", (dx, 0.0, 0.225), (0.095, 0.505, 0.248), mat_ochre, bevel=0.010)
            stripe.parent = parent
    else:
        # Subtle navy front bumper accent for p1
        bumper = add_beveled_box(f"{name}_bumper", (0.0, 0.24, 0.19), (0.50, 0.03, 0.09), mat_navy, bevel=0.008)
        bumper.parent = parent


# Build Profile-q robot chassis (sleek narrow cylindrical-mast rover in teal)
def build_robot_q(name, cx, cy, rot_z=-0.18):
    parent = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(parent)
    parent.location = (cx, cy, 0.0)
    parent.rotation_euler = (0.0, 0.0, rot_z)

    for dx in (-0.25, 0.25):
        for dy in (-0.20, 0.20):
            w = add_cylinder(f"{name}_wheel_{dx}_{dy}", (dx, dy, 0.085), 0.085, 0.06, mat_wheel, rot=(math.pi / 2, 0.0, 0.0))
            w.parent = parent

    # Narrow elongated chassis
    body = add_beveled_box(f"{name}_body", (0.0, 0.0, 0.20), (0.76, 0.38, 0.21), mat_body_light, bevel=0.034)
    body.parent = parent

    # Teal profile-q deck cap
    deck = add_beveled_box(f"{name}_deck", (0.0, 0.0, 0.315), (0.64, 0.30, 0.055), mat_teal, bevel=0.016)
    deck.parent = parent

    # Distinct cylindrical inspection mast (unmistakable silhouette vs p1/p2!)
    mast = add_cylinder(f"{name}_mast", (0.0, 0.0, 0.47), 0.075, 0.28, mat_teal)
    mast.parent = parent
    probe = add_cylinder(f"{name}_probe", (0.0, 0.0, 0.63), 0.115, 0.08, mat_station_trim)
    probe.parent = parent



# Two facing inspection bays and a shared reserve on a marked apron.
for i,(x,station,band) in enumerate([(-1.1,build_station_u,mat_navy),(1.1,build_station_v,mat_teal)]):
    add_beveled_box(f"Bay_{i}", (x,0.16,0.008), (2.06,3.14,0.035), mat_station_top, bevel=0.016)
    station(x,0.82)
    for y in (-0.9,-0.54,-0.18):
        for offset in (-0.55,0.55):
            add_beveled_box(f"DockMark_{i}", (x+offset,y,0.031), (0.040,0.25,0.015), band, bevel=0.003)
    add_beveled_box(f"ServiceLine_{i}", (x,-1.26,0.042), (1.12,0.048,0.022), band, bevel=0.006)
    for a in (-0.82,0.82):
        add_cylinder("Post", (x+a,1.4,0.185),0.055,0.32,mat_station_trim)
        add_cylinder("Light", (x+a,1.4,0.365),0.057,0.065,band)
add_beveled_box("Reserve pad", (0,-1.62,0.020), (1.12,0.94,0.045),mat_station_base,bevel=0.018)
add_beveled_box("Reserve line", (0,-2.02,0.056), (0.97,0.045,0.018),mat_ochre,bevel=0.006)
build_robot_p("Robot_p1", -1.1, -0.54, rot_z=0)
build_robot_p("Robot_p2", 0, -1.6, is_backup=True, rot_z=0)
build_robot_q("Robot_q1", 1.1, -0.54, rot_z=0)
for obj in bpy.context.collection.objects:
    if obj.type == 'EMPTY':
        obj.location.z = 0.045
        obj.scale *= 1.18

# Orthographic isometric studio camera
cam_data = bpy.data.cameras.new("IsoCam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 5.16
cam_obj = bpy.data.objects.new("IsoCam", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_pos = Vector((2.35, -9.2, 8.4))
target = Vector((0.0, 0.0, 0.34))
cam_obj.location = cam_pos
direction = target - cam_pos
cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# Clean soft studio 3-point area lighting
def add_area_light(name, loc, target_pt, energy, size, color=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name=name, type="AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    lo = bpy.data.objects.new(name=name, object_data=ld)
    bpy.context.collection.objects.link(lo)
    lo.location = Vector(loc)
    lo.rotation_euler = (Vector(target_pt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lo


add_area_light("KeyLight", (-4.2, -4.5, 7.2), (0.0, 0.0, 0.3), energy=420.0, size=4.0, color=(1.0, 0.99, 0.97))
add_area_light("FillLight", (5.5, -2.5, 4.2), (0.0, 0.0, 0.3), energy=120.0, size=4.2, color=(0.93, 0.96, 1.0))
add_area_light("RimLight", (-1.0, 6.2, 5.0), (0.0, 0.0, 0.4), energy=140.0, size=3.8, color=(1.0, 1.0, 1.0))

scene.render.filepath = OUT_PNG
bpy.ops.render.render(write_still=True)
print("Rendered successfully to:", OUT_PNG)
