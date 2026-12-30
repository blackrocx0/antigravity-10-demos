"""
Case 03 Bonus: Blender Python (bpy) procedural Mechanical Watch Assembly animation script.
Run inside Blender:
  blender --background --python blender_watch_assembly.py
"""
import math

try:
    import bpy
except ImportError:
    bpy = None


def build_watch_assembly():
    if bpy is None:
        raise RuntimeError("Run inside Blender: blender --background --python blender_watch_assembly.py")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 180

    brass = bpy.data.materials.new("WatchBrass")
    brass.use_nodes = True
    bsdf = brass.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.88, 0.68, 0.22, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.95
    bsdf.inputs["Roughness"].default_value = 0.2

    gear_specs = [
        ("MainspringBarrel", (-1.5, -1.0, 0.0), 1.4, 1, 50),
        ("CenterWheel", (0.0, 0.0, 0.15), 1.25, 25, 80),
        ("ThirdWheel", (1.4, -0.5, 0.3), 0.95, 50, 110),
        ("BalanceWheel", (-1.6, 1.2, 0.45), 0.85, 80, 140),
    ]
    for name, loc, radius, f_start, f_end in gear_specs:
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=0.16, location=(loc[0], loc[1], loc[2] + 5.0))
        obj = bpy.context.active_object
        obj.name = name
        obj.data.materials.append(brass)
        obj.keyframe_insert(data_path="location", frame=f_start)
        obj.location = loc
        obj.keyframe_insert(data_path="location", frame=f_end)
        obj.rotation_euler = (0, 0, math.radians(360))
        obj.keyframe_insert(data_path="rotation_euler", frame=180)

    print("Watch assembly Blender animation created.")


if __name__ == "__main__":
    if bpy is None:
        print("Blender (bpy) not installed; run via `blender --background --python blender_watch_assembly.py`.")
    else:
        build_watch_assembly()
