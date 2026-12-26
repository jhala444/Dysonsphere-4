"""Build the whole film from code and save it.

    blender -b --factory-startup --python scripts/build_scene.py -- --out build/dyson.blend
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
from dyson import cameras, clearance, look, materials, palette, ships, star, structure  # noqa: E402
from dyson.timeline import ROOT, config, scene_fingerprint, shot_table  # noqa: E402
from dyson.world import Ctx  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/dyson.blend")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if bpy.app.version < (5, 3, 0):
        raise SystemExit(f"[dyson] Blender 5.3+ required, found {bpy.app.version_string}")
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg, _ = config()
    out = Path(args.out) if Path(args.out).is_absolute() else ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)

    pal = palette.extract()
    mats = materials.build(pal, ao=cfg["material_ao"])
    ctx = Ctx(mats, pal, cfg)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, cfg["total_frames"]
    sc.render.fps = cfg["fps"]

    structure.Structure(ctx).build()
    star.build(ctx)
    look.world(pal, cfg["seed"])
    look.lights(ctx)
    fleet = ships.Fleet(ctx)
    fleet.traffic()
    print(f"[dyson] structure built in {time.time() - t0:.1f}s")

    table = shot_table()
    aspect = cfg["resolution"][0] / cfg["resolution"][1]
    for shot in table:
        sc.frame_set((shot["start"] + shot["end"]) // 2)
        col = fleet.hero(shot, cameras.cam_info(shot, aspect), clearance.Clearance())
        cam = cameras.build(ctx, shot, col)
        marker = sc.timeline_markers.new(shot["id"], frame=shot["start"])
        marker.camera = cam
        print(f"[dyson] {shot['id']} {shot['name']}: camera and fly-bys ready")

    look.compositor()
    look.render_settings(cfg, "final")
    select_shot(table[0]["id"])
    sc.camera = bpy.data.objects[f"CAM_{table[0]['id']}"]
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)

    meshes = [o for o in sc.objects if o.type == "MESH"]
    stats = {
        "fingerprint": scene_fingerprint(),
        "blender": bpy.app.version_string,
        "objects": len(sc.objects),
        "mesh_instances": len(meshes),
        "unique_triangles": sum(len(p.vertices) - 2 for me in bpy.data.meshes for p in me.polygons),
        "instanced_triangles": sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes),
        "tagged_mechanisms": ctx.mech_count,
        "palette": pal,
        "build_seconds": round(time.time() - t0, 1),
    }
    (out.parent / "build_stats.json").write_text(json.dumps(stats, indent=2))
    print("[dyson] saved", out, json.dumps({k: v for k, v in stats.items() if k != "palette"}))


def select_shot(shot_id):
    """Only one shot's fly-by ships and fill light are active at a time."""
    for col in bpy.context.scene.collection.children:
        if col.name.startswith("shot_"):
            col.hide_render = col.hide_viewport = col.name != f"shot_{shot_id}"


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
