"""
Demo script - shows how to use ProjectManager end-to-end.

Run from the repo root:
    python -m examples.demo_project
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from pathlib import Path
import tempfile

from labelx.core.constants import TaskType, NamingMode, Split, ImageStatus
from labelx.core.project_manager import ProjectManager


def main() -> None:
    # 1. Create a project in a temporary directory
    with tempfile.TemporaryDirectory(prefix="labelx_demo_") as tmp:
        root = Path(tmp) / "MyDataset"

        print("=" * 60)
        print("  LabelX - Project Manager Demo")
        print("=" * 60)

        # -- Create project -------------------------------------------
        pm = ProjectManager(
            project_name="my_dataset",
            root_dir=root,
            naming_mode=NamingMode.RENAME,
            enabled_tasks={TaskType.DETECTION, TaskType.SEGMENTATION},
        )
        pm.create_project()
        print(f"\n[OK] Project created at: {root}")

        # -- Define classes -------------------------------------------
        pm.set_classes(
            TaskType.DETECTION,
            ["car", "person", "bicycle", "traffic_light"],
        )
        pm.set_classes(
            TaskType.SEGMENTATION,
            ["road", "sidewalk", "building", "sky"],
        )
        print("[OK] Classes configured")

        # -- Add an extra task later ----------------------------------
        pm.add_task(TaskType.POSE)
        pm.set_classes(TaskType.POSE, ["person"])
        print("[OK] Pose task added dynamically")

        # -- Simulate image import ------------------------------------
        # Create dummy images for the demo
        dummy_dir = Path(tmp) / "_raw_images"
        dummy_dir.mkdir()
        for i in range(5):
            (dummy_dir / f"photo_{i}.jpg").write_bytes(b"\xff\xd8dummy")

        imported = pm.import_directory(dummy_dir, Split.TRAIN)
        print(f"[OK] Imported {len(imported)} images into train/images/")

        # -- Query ----------------------------------------------------
        unlabeled = pm.list_images(status=ImageStatus.UNLABELED)
        print(f"[LIST] Unlabeled images: {unlabeled}")
        print(f"[STATS] {pm.stats}")

        # -- Show resulting config ------------------------------------
        config_path = root / "config.yaml"
        print(f"\n-- config.yaml ({'exists' if config_path.exists() else 'MISSING'}) --")
        print(config_path.read_text(encoding="utf-8"))

        # -- Show directory tree --------------------------------------
        print("\n-- Directory tree --")
        for p in sorted(root.rglob("*")):
            depth = len(p.relative_to(root).parts)
            indent = "  " * depth
            icon = "[DIR]" if p.is_dir() else "[FILE]"
            print(f"{indent}{icon} {p.name}")

        # -- Re-load project ------------------------------------------
        pm2 = ProjectManager.load(root)
        print(f"\n[RELOAD] {pm2}")
        print(f"   Images: {pm2.list_images()}")


if __name__ == "__main__":
    main()
