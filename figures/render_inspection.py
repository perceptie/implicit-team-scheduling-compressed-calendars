"""Render the two counterfactual deployments in Fig. 1. Run in Blender 5.2."""
from pathlib import Path
import math
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 32
scene.cycles.seed = 141
scene.cycles.max_bounces = 5
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1850, 1240
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = True
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = -.24
scene.world = bpy.data.worlds.new("Diffuse")
scene.world.color = (0.48, .56, .68)


def material(key, color, metal=0.0, rough=.52):
    m = bpy.data.materials.new(key)
    if m.node_tree is None:
        m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = [((int(color[j:j+2],16)/255+.055)/1.055)**2.4
                                           for j in (0, 2, 4)] + [1]
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    return m


white = material("Ceramic", "EEF4FC")
deck = material("Deck", "CFDCEC", .04)
alloy = material("Machined alloy", "8B9FB5", .36)
dark = material("Rubber", "172A44")
lens = material("Glass", "25415A", .45, .2)
blue = material("Specialist", "3164C5", .14)
orange = material("Spare", "EC7339", .06)
teal = material("Probe", "079987", .08)
aqua = material("Detector", "6EEADA", .18)
gold = material("Contacts", "FFB551", .35)


def finish(name, mat, bevel=0):
    ob = bpy.context.object
    ob.name = name
    ob.data.materials.append(mat)
    if bevel:
        mod = ob.modifiers.new("Edge", "BEVEL")
        mod.width, mod.segments = bevel, 4
        mod.harden_normals = True
        ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return ob


def box(pos, dims, mat, radius=.03, name="Panel"):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    bpy.context.object.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(name, mat, radius)


def cylinder(pos, r, h, mat, axis="Z", name="Roller"):
    rot = {"Z":(0,0,0), "X":(0,math.pi/2,0), "Y":(math.pi/2,0,0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=r, depth=h, location=pos, rotation=rot)
    return finish(name, mat, min(.015,h/5,r/5))


def link(a, b, r, mat):
    a, b = Vector(a), Vector(b)
    ob = cylinder((a+b)*.5,r,(b-a).length,mat,name="Arm")
    ob.rotation_euler = (b-a).to_track_quat("Z","Y").to_euler()


def station(x, vertical):
    # An optical inspection target and a cylindrical gauge fixture.
    box((x,0,-.117),(2.77,3.18,.235),alloy,.095)
    box((x,0,-.029),(2.74,3.16,.089),white,.055)
    box((x,.846,.09),(2.32,1.06,.16),dark,.065)
    box((x,.846,.405),(2.22,.995,.58),deck,.055)
    box((x,.846,.692),(2.37,1.095,.106),alloy,.03)
    for dx in (-.69,.69):
        box((x+dx,.325,.51),(.52,.025,.047),alloy,.01)
        for j in range(4):
            box((x+dx+.095*j-.143,.331,.33),(.039,.036,.15),dark,.008)
    for sign in (-1,1):
        box((x+sign*1.11,-.695,.02),(.047,1.41,.014),alloy,.003)
        for j in range(3):
            box((x+.17*j-.17+sign*.83,-1.354,.025),(.113,.055,.015),gold,.003)
    if vertical:
        for sign in (-1,1):
            cylinder((x+sign*.742,1.141,1.135),.066,.833,alloy)
        box((x,1.115,1.286),(1.8,.246,1.026),dark,.065)
        box((x,.985,1.286),(1.673,.032,.911),alloy,.023)
        for i in (-1,1):
            cylinder((x+.421*i,.916,1.286),.328,.131,dark,"Y")
            cylinder((x+.421*i,.842,1.286),.231,.068,deck,"Y")
            cylinder((x+.421*i,.795,1.286),.145,.072,lens,"Y")
            cylinder((x+.421*i,.755,1.286),.063,.029,aqua,"Y")
    else:
        for i in (-1,0,1):
            xm=x+i*.686
            cylinder((xm,.845,.816),.312,.159,dark)
            cylinder((xm,.845,1.096),.235,.536,alloy)
            for z in [.89,1.286]:
                cylinder((xm,.845,z),.258,.08,white)
            cylinder((xm,.845,1.39),.277,.135,dark)
            cylinder((xm,.845,1.46),.194,.042,gold)
            cylinder((xm,.845,1.486),.114,.031,lens)


def robot(x, col, probe=False):
    y=-.738
    for i in (-1,1):
        for j in (-1,1):
            cylinder((x+i*.576,y+j*.327,.228),.211,.167,dark,"X")
            cylinder((x+i*.665,y+j*.327,.228),.117,.03,alloy,"X")
            cylinder((x+i*.687,y+j*.327,.228),.054,.02,col,"X")
    box((x,y,.272),(1.089,1.18,.295),dark,.071,"Undercarriage")
    box((x,y,.488),(1.25,1.24,.325),col,.095,"Body")
    box((x,y,.638),(1.127,1.119,.106),white,.041)
    box((x,y-.615,.476),(.82,.073,.143),lens,.022)
    for i in (-1,1):
        box((x+.294*i,y-.662,.474),(.16,.031,.072),aqua,.014)
    cylinder((x,y,.728),.375,.10,dark)
    cylinder((x,y,.818),.318,.124,col)
    if probe:
        cylinder((x,y,1.053),.132,.361,alloy)
        cylinder((x,y,1.284),.352,.307,col)
        cylinder((x,y,1.434),.36,.084,lens)
        cylinder((x,y,1.502),.314,.061,teal)
        cylinder((x,y+.328,1.287),.104,.902,alloy,"Y")
        cylinder((x,y+.821,1.287),.152,.141,dark,"Y")
        cylinder((x,y+.957,1.287),.061,.191,gold,"Y")
    else:
        elbow=(x-.274,y+.101,1.419)
        wrist=(x+.066,y+.58,1.184)
        link((x,y,.827),elbow,.16,col)
        link(elbow,wrist,.122,alloy)
        for pos,r in [(elbow,.195),(wrist,.139)]:
            cylinder(pos,r,.442,col,"X")
            cylinder((pos[0]+.24,pos[1],pos[2]),r*.57,.062,dark,"X")
        box((x+.081,.069,1.19),(.597,.286,.308),col,.053)
        for i in (-1,1):
            cylinder((x+.081+.14*i,.24,1.19),.101,.111,lens,"Y")


for x in (-1.421,1.421):
    station(x,x<0)
robot(-1.421,blue)
cam = bpy.data.objects.new("Parallel camera",bpy.data.cameras.new("Orthographic"))
scene.collection.objects.link(cam)
cam.location=(3.1,-13.1,9.2)
cam.rotation_euler=(Vector((0,0,.606))-cam.location).to_track_quat("-Z","Y").to_euler()
cam.data.type="ORTHO"
cam.data.ortho_scale=6.65
scene.camera=cam
for name,pos,power,size in [("Key",(-4,-3,8),765,5.3),("Fill",(4,-2,6),365,4),
                            ("Rim",(-1,5,6),470,4.7)]:
    data=bpy.data.lights.new(name,"AREA")
    light=bpy.data.objects.new(name,data)
    scene.collection.objects.link(light)
    light.location=pos
    data.energy,data.size=power,size
    light.rotation_euler=(Vector((0,0,.3))-light.location).to_track_quat("-Z","Y").to_euler()
for stem,mat,probe in [("fixed",orange,False),("joint",teal,True)]:
    fixed=set(scene.objects)
    robot(1.421,mat,probe)
    scene.render.filepath=str(HERE/("inspection_"+stem+".png"))
    bpy.ops.render.render(write_still=True)
    for obj in set(scene.objects)-fixed:
        bpy.data.objects.remove(obj,do_unlink=True)
