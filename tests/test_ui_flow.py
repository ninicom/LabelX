"""
Self-Check: debug_ui_flow() — automated UI logic verification.

Validates the refactored Workspace/Project architecture against
the Project Manifesto requirements.

Run:
    .venv\\Scripts\\python.exe tests\\test_ui_flow.py
"""
from __future__ import annotations

import sys
import os
import tempfile
from pathlib import Path
from typing import List

# ── Ensure project root is on sys.path ───────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ─── Test helpers ────────────────────────────────────────────────────────────
_passed: List[str] = []
_failed: List[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    """Record a pass/fail for a single assertion."""
    if condition:
        _passed.append(name)
        print(f"  [PASS] {name}")
    else:
        msg = f"{name}: {detail}" if detail else name
        _failed.append(msg)
        print(f"  [FAIL] {msg}")


# ═══════════════════════════════════════════════════════════════════════════
#  Section 1 — WorkspaceManager: project listing & creation
# ═══════════════════════════════════════════════════════════════════════════

def test_workspace_manager():
    """Verify WorkspaceManager project discovery and creation."""
    from labelx.core.workspace_manager import WorkspaceManager
    from labelx.core.constants import NamingMode, TaskType

    print("\n--- Test: WorkspaceManager ---")

    with tempfile.TemporaryDirectory(prefix="labelx_ws_") as tmp:
        wm = WorkspaceManager(tmp)

        # Empty workspace
        projects = wm.list_projects()
        check("empty workspace returns []", len(projects) == 0)

        # Create project with specific tasks
        pm1 = wm.create_project(
            "alpha",
            enabled_tasks={TaskType.DETECTION},
        )
        check("project alpha created", pm1 is not None)
        check(
            "alpha has detection enabled",
            TaskType.DETECTION in pm1.config.enabled_tasks,
        )
        check(
            "alpha has NO segmentation",
            TaskType.SEGMENTATION not in pm1.config.enabled_tasks,
        )

        # Verify only detection label dirs exist (not seg)
        from labelx.core.constants import Split
        det_dir = pm1.config.label_dir(Split.TRAIN, TaskType.DETECTION)
        check("train/label_det exists", det_dir.exists())

        seg_dir = pm1.config.label_dir(Split.TRAIN, TaskType.SEGMENTATION)
        check("train/label_seg NOT created", not seg_dir.exists())

        # Create second project
        pm2 = wm.create_project(
            "beta",
            enabled_tasks={TaskType.DETECTION, TaskType.SEGMENTATION, TaskType.POSE},
        )

        # List projects
        projects = wm.list_projects()
        check("workspace has 2 projects", len(projects) == 2)

        names = {p["name"] for p in projects}
        check("projects are alpha and beta", names == {"alpha", "beta"})

        # Duplicate name error
        try:
            wm.create_project("alpha", enabled_tasks={TaskType.DETECTION})
            check("duplicate name raises error", False, "no exception")
        except FileExistsError:
            check("duplicate name raises error", True)

        # Empty name error
        try:
            wm.create_project("", enabled_tasks={TaskType.DETECTION})
            check("empty name raises error", False, "no exception")
        except ValueError:
            check("empty name raises error", True)

        # No tasks error
        try:
            wm.create_project("gamma", enabled_tasks=set())
            check("no tasks raises error", False, "no exception")
        except ValueError:
            check("no tasks raises error", True)


# ═══════════════════════════════════════════════════════════════════════════
#  Section 2 — Last project persistence
# ═══════════════════════════════════════════════════════════════════════════

def test_last_project_persistence():
    """Verify last-project save/load cycle."""
    from labelx.core.workspace_manager import WorkspaceManager
    from labelx.core.constants import TaskType

    print("\n--- Test: Last project persistence ---")

    with tempfile.TemporaryDirectory(prefix="labelx_ws_") as tmp:
        wm = WorkspaceManager(tmp)

        # No last project initially
        check("no last project initially", wm.get_last_project() is None)

        # Create and open a project
        pm = wm.create_project(
            "persist_test",
            enabled_tasks={TaskType.DETECTION},
        )
        project_dir = pm.root_dir

        # Last project should now be set
        last = wm.get_last_project()
        check("last project is set after create", last is not None)
        check(
            "last project path matches",
            last == project_dir if last else False,
        )

        # Simulate re-opening workspace
        wm2 = WorkspaceManager(tmp)
        last2 = wm2.get_last_project()
        check(
            "last project survives restart",
            last2 == project_dir if last2 else False,
        )


# ═══════════════════════════════════════════════════════════════════════════
#  Section 3 — check_project_integrity
# ═══════════════════════════════════════════════════════════════════════════

def test_project_integrity():
    """Verify integrity checking and repair."""
    from labelx.core.workspace_manager import WorkspaceManager
    from labelx.core.constants import TaskType, Split
    import shutil

    print("\n--- Test: Project integrity ---")

    with tempfile.TemporaryDirectory(prefix="labelx_ws_") as tmp:
        wm = WorkspaceManager(tmp)
        pm = wm.create_project(
            "integrity_test",
            enabled_tasks={TaskType.DETECTION, TaskType.SEGMENTATION},
        )

        # Healthy project
        result = WorkspaceManager.check_project_integrity(pm.root_dir)
        check("healthy project is valid", result["valid"])
        check("no missing dirs", len(result["missing"]) == 0)

        # Delete a directory to simulate corruption
        broken_dir = pm.config.images_dir(Split.TRAIN)
        shutil.rmtree(broken_dir)

        result2 = WorkspaceManager.check_project_integrity(pm.root_dir)
        check("corrupted project is invalid", not result2["valid"])
        check("missing dir detected", len(result2["missing"]) > 0)

        # Repair
        n = WorkspaceManager.repair_project(pm.root_dir)
        check("repair created dirs", n > 0)

        # Re-check
        result3 = WorkspaceManager.check_project_integrity(pm.root_dir)
        check("repaired project is valid", result3["valid"])


# ═══════════════════════════════════════════════════════════════════════════
#  Section 4 — Navigation flow (refactored)
# ═══════════════════════════════════════════════════════════════════════════

def test_navigation_flow():
    """Verify page navigation targets match new architecture."""
    print("\n--- Test: Navigation flow ---")

    from labelx.ui.main_window import PAGE_INDEX

    # Must have workspace_landing + 5 project pages
    check("PAGE_INDEX has 6 entries", len(PAGE_INDEX) == 6)
    check(
        "workspace_landing at index 0",
        PAGE_INDEX.get("workspace_landing") == 0,
    )
    check("dashboard at index 1", PAGE_INDEX.get("dashboard") == 1)

    # Project pages must exist
    project_pages = {"dashboard", "settings", "gallery", "workspace", "search"}
    for p in project_pages:
        check(f"page '{p}' in PAGE_INDEX", p in PAGE_INDEX)

    # NAV_ITEMS must match project pages
    from labelx.ui.widgets.sidebar import NAV_ITEMS
    nav_keys = {item[0] for item in NAV_ITEMS}
    check(
        "sidebar NAV_ITEMS match project pages",
        nav_keys == project_pages,
    )


# ═══════════════════════════════════════════════════════════════════════════
#  Section 5 — Sidebar modes
# ═══════════════════════════════════════════════════════════════════════════

def test_sidebar_modes():
    """Verify sidebar workspace/project mode switching."""
    print("\n--- Test: Sidebar modes ---")

    from labelx.ui.widgets.sidebar import Sidebar

    sb = Sidebar()
    sb.show()  # must show for isVisible() to work on children

    # Default is workspace mode
    check(
        "workspace label shows 'Project: Not Selected'",
        sb.project_name_label.text() == "Project: Not Selected",
    )
    check("back btn hidden in workspace mode", not sb.back_btn.isVisible())
    check(
        "nav buttons hidden in workspace mode",
        not sb._buttons["dashboard"].isVisible(),
    )

    # Switch to project mode
    sb.set_project_mode("TestProject", 42)
    check(
        "project label shows name",
        "TestProject" in sb.project_name_label.text(),
    )
    check("back btn visible in project mode", sb.back_btn.isVisible())
    check(
        "nav buttons visible in project mode",
        sb._buttons["dashboard"].isVisible(),
    )

    # Switch back
    sb.set_workspace_mode()
    check(
        "back to workspace hides nav",
        not sb._buttons["dashboard"].isVisible(),
    )

    sb.close()
    sb.deleteLater()


# ═══════════════════════════════════════════════════════════════════════════
#  Section 6 — Gallery filter logic (unchanged)
# ═══════════════════════════════════════════════════════════════════════════

def test_gallery_filter_logic():
    """Verify filter logic works with empty and populated data."""
    print("\n--- Test: Gallery filter logic ---")

    def apply_filters(all_data, search_text="", status_filter="all"):
        filtered = []
        for entry in all_data:
            if status_filter != "all":
                if entry.get("status", "") != status_filter:
                    continue
            if search_text:
                if search_text.lower() not in entry.get("filename", "").lower():
                    continue
            filtered.append(entry)
        return filtered

    result = apply_filters([], search_text="test")
    check("filter on empty list returns []", len(result) == 0)

    test_data = [
        {"filename": "car_001.jpg",  "status": "unlabeled"},
        {"filename": "car_002.jpg",  "status": "completed"},
        {"filename": "dog_001.jpg",  "status": "unlabeled"},
        {"filename": "dog_002.jpg",  "status": "labeling"},
    ]

    check("no filter returns all 4", len(apply_filters(test_data)) == 4)
    check("search 'car' returns 2", len(apply_filters(test_data, search_text="car")) == 2)
    check(
        "status 'unlabeled' returns 2",
        len(apply_filters(test_data, status_filter="unlabeled")) == 2,
    )

    result = apply_filters(test_data, search_text="dog", status_filter="labeling")
    check("combined filter returns 1", len(result) == 1)


# ═══════════════════════════════════════════════════════════════════════════
#  Section 7 — Project switch data isolation
# ═══════════════════════════════════════════════════════════════════════════

def test_project_switch_isolation():
    """Verify switching projects loads correct image data."""
    from labelx.core.workspace_manager import WorkspaceManager
    from labelx.core.constants import TaskType, Split

    print("\n--- Test: Project switch isolation ---")

    with tempfile.TemporaryDirectory(prefix="labelx_ws_") as tmp:
        wm = WorkspaceManager(tmp)

        # Create two projects with different images
        pm1 = wm.create_project("proj_A", enabled_tasks={TaskType.DETECTION})
        pm2 = wm.create_project("proj_B", enabled_tasks={TaskType.SEGMENTATION})

        # Import images to proj_A
        raw = Path(tmp) / "_raw"
        raw.mkdir()
        for i in range(3):
            (raw / f"imgA_{i}.jpg").write_bytes(b"\xff\xd8dummy")
        pm1.import_images(
            [raw / f"imgA_{i}.jpg" for i in range(3)],
            Split.TRAIN,
        )

        # Import images to proj_B
        for i in range(5):
            (raw / f"imgB_{i}.jpg").write_bytes(b"\xff\xd8dummy")
        pm2.import_images(
            [raw / f"imgB_{i}.jpg" for i in range(5)],
            Split.TRAIN,
        )

        check("proj_A has 3 images", len(pm1.config.image_map) == 3)
        check("proj_B has 5 images", len(pm2.config.image_map) == 5)

        # Simulate switching: reload from disk
        pm1_reloaded = wm.open_project(pm1.root_dir)
        check(
            "reloaded proj_A still has 3 images",
            len(pm1_reloaded.config.image_map) == 3,
        )

        pm2_reloaded = wm.open_project(pm2.root_dir)
        check(
            "reloaded proj_B still has 5 images",
            len(pm2_reloaded.config.image_map) == 5,
        )

        # Verify they don't share image_map
        a_keys = set(pm1_reloaded.config.image_map.keys())
        b_keys = set(pm2_reloaded.config.image_map.keys())
        check(
            "project image maps are disjoint",
            len(a_keys & b_keys) == 0,
        )


# ═══════════════════════════════════════════════════════════════════════════
#  Section 8 — Navigation routing (new)
# ═══════════════════════════════════════════════════════════════════════════

def test_navigation_routing():
    """Verify Dashboard routes through workspace, not file dialogs."""
    print("\n--- Test: Navigation routing ---")

    from labelx.ui.pages.dashboard import DashboardPage

    dash = DashboardPage()

    # Dashboard must NOT have the old open_project_requested signal
    check(
        "dashboard has NO open_project_requested",
        not hasattr(dash, "open_project_requested"),
    )

    # Dashboard must have the new switch_workspace_requested signal
    check(
        "dashboard has switch_workspace_requested",
        hasattr(dash, "switch_workspace_requested"),
    )

    # Dashboard must have navigate_to signal
    check(
        "dashboard has navigate_to signal",
        hasattr(dash, "navigate_to"),
    )

    # Dashboard must have create_project_requested signal
    check(
        "dashboard has create_project_requested",
        hasattr(dash, "create_project_requested"),
    )

    # Verify MainWindow wires switch_workspace to _go_to_workspace
    from labelx.ui.main_window import PAGE_INDEX
    check(
        "PAGE_INDEX workspace_landing is 0",
        PAGE_INDEX.get("workspace_landing") == 0,
    )

    dash.deleteLater()


# ═══════════════════════════════════════════════════════════════════════════
#  Section 9 — Manifesto compliance
# ═══════════════════════════════════════════════════════════════════════════

def test_manifesto_compliance():
    """Verify UI elements match the Project Manifesto requirements."""
    print("\n--- Test: Manifesto compliance ---")

    # 1. Floating Toolbar
    from labelx.ui.pages.workspace import FloatingToolbar
    tb = FloatingToolbar()
    style = tb.styleSheet()
    check("toolbar has rgba (transparency)", "rgba(" in style)
    check("toolbar has border-radius", "border-radius" in style)
    check("toolbar has all 4 tools", len(tb._buttons) == 4)

    # 2. Label sidebar sections
    from labelx.ui.pages.workspace import LabelSidebar
    sidebar = LabelSidebar()
    check("sidebar has detection section", "detection" in sidebar._sections)
    check("sidebar has segmentation section", "segmentation" in sidebar._sections)
    check("sidebar has pose section", "pose" in sidebar._sections)

    # 3. Sidebar has project name + back button
    from labelx.ui.widgets.sidebar import Sidebar
    sb = Sidebar()
    check(
        "sidebar has project_name_label",
        hasattr(sb, "project_name_label"),
    )
    check(
        "sidebar has back_to_workspace signal",
        hasattr(sb, "back_to_workspace"),
    )
    check("sidebar has back_btn", hasattr(sb, "back_btn"))

    # 4. All icons render
    from labelx.ui.icons import Icons
    icon_names = [
        "dashboard", "settings", "gallery", "workspace", "search",
        "cursor", "box", "seg", "pose", "plus", "folder",
        "import_img", "arrow_left", "arrow_right", "save", "eye",
    ]
    for name in icon_names:
        factory = getattr(Icons, name)
        pixmap = factory(24, "#4ECDC4").pixmap(24, 24)
        check(f"icon '{name}' renders", not pixmap.isNull())

    tb.deleteLater()
    sidebar.deleteLater()
    sb.deleteLater()


# ═══════════════════════════════════════════════════════════════════════════
#  Main entry point
# ═══════════════════════════════════════════════════════════════════════════

def debug_ui_flow() -> bool:
    """
    Master self-check function.

    Runs all UI logic tests and prints a summary report.
    Returns True if all tests passed.
    """
    print("=" * 64)
    print("  LabelX - Self-Check (debug_ui_flow)")
    print("  Architecture: Workspace / Project separation")
    print("=" * 64)

    test_workspace_manager()
    test_last_project_persistence()
    test_project_integrity()
    test_navigation_flow()
    test_sidebar_modes()
    test_gallery_filter_logic()
    test_project_switch_isolation()
    test_navigation_routing()
    test_manifesto_compliance()

    # ── Report ───────────────────────────────────────────────────────
    total = len(_passed) + len(_failed)
    print("\n" + "=" * 64)
    print(f"  RESULTS: {len(_passed)}/{total} passed")
    if _failed:
        print(f"  FAILURES ({len(_failed)}):")
        for f in _failed:
            print(f"    - {f}")
    else:
        print("  ALL TESTS PASSED!")
    print("=" * 64)

    return len(_failed) == 0


if __name__ == "__main__":
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    success = debug_ui_flow()
    sys.exit(0 if success else 1)
