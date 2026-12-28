"""
Headless Blender entry point for Indoor Karting POV (.glb assets).
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).

Examples:
    blender --background --factory-startup --python-exit-code 1 --python tools/generate_kart_assets.py
    blender --background --factory-startup --python-exit-code 1 --python tools/generate_kart_assets.py -- --only driver opponent
    blender --background --factory-startup --python-exit-code 1 --python tools/generate_kart_assets.py -- --list
"""

import argparse
import os
import sys
import time
from pathlib import Path

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from kart_assets.build_cockpit import (
    build_pedal,
    build_steering_column,
    build_steering_knuckle,
    build_steering_wheel,
    build_tie_rod,
)
from kart_assets.build_driver import (
    build_driver_calf,
    build_driver_forearm,
    build_driver_glove,
    build_driver_helmet,
    build_driver_shoe,
    build_driver_thigh,
    build_driver_torso,
    build_driver_upper_arm,
)
from kart_assets.build_kart import (
    build_kart_chassis,
    build_kart_wheel_generic,
)
from kart_assets.build_opponents_props import (
    build_barrier_barrel,
    build_opponent_kart,
    build_tire_barrier,
    build_tire_stack,
    build_track_cone,
)
from kart_assets.scene_utils import OUT_DIR, cleanup_temp_files


def _build_tasks():
    return [
        ("steering_wheel", "cockpit", ("steering_wheel.glb",), build_steering_wheel),
        ("steering_column", "cockpit", ("steering_column.glb",), build_steering_column),
        ("tie_rod", "cockpit", ("tie_rod.glb",), build_tie_rod),
        ("knuckle_left", "cockpit", ("knuckle_left.glb",), lambda: build_steering_knuckle(-1.0, "knuckle_left.glb")),
        ("knuckle_right", "cockpit", ("knuckle_right.glb",), lambda: build_steering_knuckle(1.0, "knuckle_right.glb")),
        ("pedal_gas", "cockpit", ("pedal_gas.glb",), lambda: build_pedal("pedal_gas.glb", is_gas=True)),
        ("pedal_brake", "cockpit", ("pedal_brake.glb",), lambda: build_pedal("pedal_brake.glb", is_gas=False)),
        (
            "kart_wheel",
            "wheels",
            ("kart_wheel.glb",),
            lambda: build_kart_wheel_generic("kart_wheel.glb", "KartFrontWheel", 0.135, 0.068, is_rear=False),
        ),
        (
            "kart_rear_wheel",
            "wheels",
            ("kart_rear_wheel.glb",),
            lambda: build_kart_wheel_generic("kart_rear_wheel.glb", "KartRearWheel", 0.145, 0.105, is_rear=True),
        ),
        ("kart_chassis", "chassis", ("kart_chassis.glb",), build_kart_chassis),
        (
            "driver_glove_l",
            "driver",
            ("driver_glove_l.glb",),
            lambda: build_driver_glove(-1.0, "driver_glove_l.glb"),
        ),
        (
            "driver_glove_r",
            "driver",
            ("driver_glove_r.glb",),
            lambda: build_driver_glove(1.0, "driver_glove_r.glb"),
        ),
        ("driver_torso", "driver", ("driver_torso.glb",), build_driver_torso),
        ("driver_upper_arm", "driver", ("driver_upper_arm.glb",), build_driver_upper_arm),
        ("driver_forearm", "driver", ("driver_forearm.glb",), build_driver_forearm),
        ("driver_thigh", "driver", ("driver_thigh.glb",), build_driver_thigh),
        ("driver_calf", "driver", ("driver_calf.glb",), build_driver_calf),
        (
            "driver_shoe_l",
            "driver",
            ("driver_shoe_l.glb",),
            lambda: build_driver_shoe(-1.0, "driver_shoe_l.glb"),
        ),
        (
            "driver_shoe_r",
            "driver",
            ("driver_shoe_r.glb",),
            lambda: build_driver_shoe(1.0, "driver_shoe_r.glb"),
        ),
        (
            "driver_helmet",
            "driver",
            ("driver_helmet.glb",),
            lambda: build_driver_helmet(filename="driver_helmet.glb"),
        ),
        (
            "opponent_kart_blue",
            "opponent",
            ("opponent_kart_blue.glb",),
            lambda: build_opponent_kart(filename="opponent_kart_blue.glb"),
        ),
        ("tire_barrier", "props", ("tire_barrier.glb",), lambda: build_tire_barrier("tire_barrier.glb")),
        ("tire_stack", "props", ("tire_stack.glb",), lambda: build_tire_stack("tire_stack.glb", count=3)),
        ("barrier_barrel", "props", ("barrier_barrel.glb",), lambda: build_barrier_barrel("barrier_barrel.glb")),
        ("track_cone", "props", ("track_cone.glb",), lambda: build_track_cone("track_cone.glb")),
    ]


def _parse_cli_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Generate Indoor Karting POV GLB assets in headless Blender.")
    parser.add_argument(
        "--only",
        nargs="+",
        default=None,
        help="Filter by group (cockpit, wheels, chassis, driver, opponent, props), task name, or .glb stem.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available tasks and output files, then exit.",
    )
    return parser.parse_args(argv)


def _select_tasks(tasks, filters):
    if not filters:
        return list(tasks)
    wanted = {item.strip().lower().removesuffix(".glb") for item in filters if item.strip()}
    selected = []
    for task in tasks:
        name, group, outputs, _ = task
        stems = {os.path.splitext(out)[0].lower() for out in outputs}
        if name.lower() in wanted or group.lower() in wanted or bool(stems & wanted):
            selected.append(task)
    if not selected:
        raise RuntimeError(f"No matching asset tasks for --only {sorted(wanted)}")
    return selected


def _verify_outputs(expected_files):
    missing_or_empty = []
    total_bytes = 0
    for filename in expected_files:
        path = os.path.join(OUT_DIR, filename)
        if not os.path.isfile(path):
            missing_or_empty.append(f"{filename} (missing)")
            continue
        size = os.path.getsize(path)
        if size <= 0:
            missing_or_empty.append(f"{filename} (empty)")
            continue
        total_bytes += size
    if missing_or_empty:
        raise RuntimeError("Asset verification failed: " + ", ".join(missing_or_empty))
    return total_bytes


def main():
    args = _parse_cli_args()
    tasks = _build_tasks()

    if args.list:
        print("Available asset tasks:")
        for name, group, outputs, _ in tasks:
            print(f"  [{group}] {name}: {', '.join(outputs)}")
        return

    selected = _select_tasks(tasks, args.only)
    os.makedirs(OUT_DIR, exist_ok=True)
    expected_files = [filename for _, _, outputs, _ in selected for filename in outputs]

    print(f"=== Generating {len(expected_files)} Indoor Karting POV assets into {OUT_DIR} ===")
    t0 = time.monotonic()
    try:
        for name, group, outputs, fn in selected:
            step_t0 = time.monotonic()
            print(f"[BUILD] ({group}) {name} -> {', '.join(outputs)}")
            fn()
            print(f"[DONE]  {name} in {time.monotonic() - step_t0:.2f}s")
        total_bytes = _verify_outputs(expected_files)
    finally:
        cleanup_temp_files()

    elapsed = time.monotonic() - t0
    print(f"=== Exported {len(expected_files)} GLB files ({total_bytes / 1024.0:.1f} KB) in {elapsed:.2f}s ===")


if __name__ == "__main__":
    main()
