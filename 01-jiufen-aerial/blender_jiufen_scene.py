"""
Case 01 Bonus: Blender Python (bpy) procedural scene generator for Rainy Night Jiufen Old Street & A-Mei Tea House.
Run headless if Blender is installed:
  blender --background --python blender_jiufen_scene.py
"""
import math

try:
    import bpy
except ImportError:
    bpy = None


def build_jiufen_scene():
    if bpy is None:
        raise RuntimeError("This script must be run inside Blender (blender --background --python blender_jiufen_scene.py).")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.frame_start = 1
    scene.frame_end = 240

    # Misty night world background
    world = bpy.data.worlds.new("JiufenNight")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.015, 0.025, 0.05, 1.0)
        bg.inputs[1].default_value = 0.4

    # Wet stone Shuqi Road staircase
    stone_mat = bpy.data.materials.new("WetStone")
    stone_mat.use_nodes = True
    bsdf = stone_mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.08, 0.1, 0.13, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.16

    for i in range(36):
        t = i / 35.0
        bpy.ops.mesh.primitive_cube_add(size=1, location=(math.sin(t * 2.0) * 0.6, 20.0 - t * 28.0, t * 10.0))
        step = bpy.context.active_object
        step.scale = (2.2, 0.45, 0.18)
        step.data.materials.append(stone_mat)

    # Lanterns along stairs
    lantern_mat = bpy.data.materials.new("RedLantern")
    lantern_mat.use_nodes = True
    lbsdf = lantern_mat.node_tree.nodes["Principled BSDF"]
    lbsdf.inputs["Base Color"].default_value = (0.95, 0.12, 0.08, 1.0)
    lbsdf.inputs["Emission Color"].default_value = (1.0, 0.2, 0.05, 1.0)
    lbsdf.inputs["Emission Strength"].default_value = 12.0

    for i in range(0, 36, 3):
        t = i / 35.0
        for side in (-1, 1):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(side * 2.1, 20.0 - t * 28.0, t * 10.0 + 2.4))
            l = bpy.context.active_object
            l.scale = (1.0, 1.0, 1.35)
            l.data.materials.append(lantern_mat)

    # Camera flythrough animation
    bpy.ops.object.camera_add(location=(0.0, 24.0, 3.8))
    cam = bpy.context.active_object
    scene.camera = cam
    cam.rotation_euler = (math.radians(78), 0, 0)
    cam.keyframe_insert(data_path="location", frame=1)
    cam.location = (3.0, -4.0, 16.5)
    cam.keyframe_insert(data_path="location", frame=240)
    print("Jiufen Blender scene constructed successfully.")


if __name__ == "__main__":
    if bpy is None:
        print("Blender (bpy) not found in standard Python; run via `blender --background --python blender_jiufen_scene.py`.")
    else:
        build_jiufen_scene()
