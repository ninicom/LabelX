"""
MainWindow — root window with two operating modes:

  1. **Workspace mode**: Shows the workspace page (project listing).
     Sidebar is in workspace mode (nav hidden, "Project: Not Selected").

  2. **Project mode**: Shows the project-specific pages
     (Dashboard, Settings, Gallery, Labeling, Search).
     Sidebar shows full navigation + "Project: {name}".

Navigation policy:
  • All project-management actions (create, open, switch) flow through
    the WorkspacePage.  Quick Actions on Dashboard only provide
    "Switch Workspace" — never a raw file dialog.
  • When switching projects, all caches (thumbnail, image list) are
    fully cleared to prevent data leakage between projects.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import (
    CONFIG_FILENAME,
    ImageStatus,
    NamingMode,
    Split,
    TaskType,
)
from labelx.core.project_manager import ProjectManager
from labelx.core.workspace_manager import WorkspaceManager
from labelx.ui.pages.dashboard import DashboardPage
from labelx.ui.pages.gallery import GalleryPage
from labelx.ui.pages.search import SearchPage
from labelx.ui.pages.settings import SettingsPage
from labelx.ui.pages.workspace import WorkspacePage as LabelingPage
from labelx.ui.pages.workspace_page import (
    NewProjectDialog,
    WorkspacePage,
)
from labelx.ui.theme import C, build_stylesheet
from labelx.ui.widgets.sidebar import Sidebar

logger = logging.getLogger(__name__)

# Page key → stack index mapping
# Index 0 is the Workspace landing; indices 1-5 are project-internal pages.
PAGE_INDEX = {
    "workspace_landing": 0,
    "dashboard":         1,
    "settings":          2,
    "gallery":           3,
    "workspace":         4,   # labeling workspace
    "search":            5,
}

# Default workspace directory
DEFAULT_WORKSPACE = Path.home() / "LabelX_Workspace"


class MainWindow(QMainWindow):
    """Application root window."""

    def __init__(
        self,
        workspace_dir: Optional[Path] = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("LabelX - Multi-task Vision Labeler")
        self.setMinimumSize(QSize(1200, 750))
        self.resize(1440, 860)

        # Core managers
        ws_dir = workspace_dir or DEFAULT_WORKSPACE
        self.wm = WorkspaceManager(ws_dir)
        self.pm: Optional[ProjectManager] = None

        # Apply theme
        self.setStyleSheet(build_stylesheet())

        self._build_ui()
        self._connect_signals()

        # Auto-load last project or show workspace
        self._try_autoload()

    # ── UI Construction ──────────────────────────────────────────────
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)

        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Sidebar ──────────────────────────────────────────────────
        self.sidebar = Sidebar()
        root.addWidget(self.sidebar)

        # ── Page stack ───────────────────────────────────────────────
        self.stack = QStackedWidget()
        self.stack.setStyleSheet(f"background: {C.BG_BASE};")

        # Page 0: Workspace landing
        self.page_workspace_landing = WorkspacePage()

        # Pages 1-5: Project pages
        self.page_dashboard = DashboardPage()
        self.page_settings  = SettingsPage()
        self.page_gallery   = GalleryPage()
        self.page_labeling  = LabelingPage()
        self.page_search    = SearchPage()

        self.stack.addWidget(self.page_workspace_landing)  # 0
        self.stack.addWidget(self.page_dashboard)           # 1
        self.stack.addWidget(self.page_settings)            # 2
        self.stack.addWidget(self.page_gallery)             # 3
        self.stack.addWidget(self.page_labeling)            # 4
        self.stack.addWidget(self.page_search)              # 5

        root.addWidget(self.stack, stretch=1)

    def _connect_signals(self) -> None:
        # ── Sidebar ──────────────────────────────────────────────────
        self.sidebar.page_selected.connect(self._navigate_project_page)
        self.sidebar.back_to_workspace.connect(self._go_to_workspace)

        # ── Workspace landing ────────────────────────────────────────
        self.page_workspace_landing.create_project_requested.connect(
            self._create_project
        )
        self.page_workspace_landing.open_project_requested.connect(
            self._open_project_by_path
        )
        self.page_workspace_landing.open_external_requested.connect(
            self._open_external_project
        )

        # ── Dashboard ────────────────────────────────────────────────
        self.page_dashboard.create_project_requested.connect(
            self._create_project
        )
        # "Switch Workspace" on Dashboard → navigate to workspace page
        self.page_dashboard.switch_workspace_requested.connect(
            self._go_to_workspace
        )
        self.page_dashboard.navigate_to.connect(self._navigate_project_page)

        # ── Settings ─────────────────────────────────────────────────
        self.page_settings.settings_changed.connect(self._save_settings)

        # ── Gallery ──────────────────────────────────────────────────
        self.page_gallery.import_requested.connect(self._import_images)
        self.page_gallery.image_open.connect(self._open_image_in_labeling)

        # ── Labeling workspace ───────────────────────────────────────
        self.page_labeling.navigate_image.connect(self._navigate_image)

        # ── Search ───────────────────────────────────────────────────
        self.page_search.image_open.connect(self._open_image_in_labeling)

    # ── Autoload ─────────────────────────────────────────────────────
    def _try_autoload(self) -> None:
        """
        Try to auto-load the last-opened project on startup.

        If no project was previously opened (Active Project is None),
        the app defaults to the Workspace page.
        """
        last = self.wm.get_last_project()
        if last and last.exists():
            try:
                self._load_project(last)
                return
            except Exception as e:
                logger.warning("Auto-load failed: %s", e)

        # Fall back to workspace landing
        self._go_to_workspace()

    # ══════════════════════════════════════════════════════════════════
    #  Navigation
    # ══════════════════════════════════════════════════════════════════

    def _go_to_workspace(self) -> None:
        """
        Switch to workspace (project listing) mode.

        Clears the active project and all associated caches so that
        no data leaks between projects.
        """
        # ── Clear active project & caches ────────────────────────────
        self._clear_project_caches()
        self.pm = None

        # ── Switch UI to workspace mode ──────────────────────────────
        self.sidebar.set_workspace_mode()
        self.setWindowTitle("LabelX - Workspace")

        # Refresh project list from disk
        projects = self.wm.list_projects()
        self.page_workspace_landing.load_projects(projects)

        self.stack.setCurrentIndex(PAGE_INDEX["workspace_landing"])

    def _navigate_project_page(self, key: str) -> None:
        """Navigate to a project-internal page."""
        if self.pm is None:
            # Cannot navigate to project pages without an active project
            self._go_to_workspace()
            return

        idx = PAGE_INDEX.get(key)
        if idx is None or idx == 0:
            return
        self.stack.setCurrentIndex(idx)
        self.sidebar.set_active(key)

        # Refresh data when entering a page
        if key == "dashboard":
            self._refresh_dashboard()
        elif key == "gallery":
            self._refresh_gallery()
        elif key == "search":
            self._refresh_search()

    # ══════════════════════════════════════════════════════════════════
    #  Project management
    # ══════════════════════════════════════════════════════════════════

    def _create_project(self) -> None:
        """Show the create dialog and create a project."""
        dlg = NewProjectDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            pm = self.wm.create_project(
                project_name=dlg.project_name,
                enabled_tasks=dlg.enabled_tasks,
                naming_mode=NamingMode.RENAME,
            )
            self._activate_project(pm)
            QMessageBox.information(
                self,
                "Project Created",
                f"Project '{dlg.project_name}' created successfully.\n\n"
                f"Enabled tasks: "
                + ", ".join(t.value for t in dlg.enabled_tasks),
            )
        except FileExistsError as e:
            QMessageBox.warning(self, "Duplicate Project", str(e))
        except ValueError as e:
            QMessageBox.warning(self, "Invalid Input", str(e))
        except Exception as e:
            QMessageBox.critical(
                self, "Error", f"Failed to create project:\n{e}"
            )

    def _open_project_by_path(self, path: str) -> None:
        """Open a project from the workspace grid."""
        self._load_project(Path(path))

    def _open_external_project(self) -> None:
        """Open a project from outside the workspace via folder dialog."""
        d = QFileDialog.getExistingDirectory(self, "Open Project Directory")
        if not d:
            return

        config = Path(d) / CONFIG_FILENAME
        if not config.exists():
            QMessageBox.warning(
                self,
                "Invalid Project",
                f"No {CONFIG_FILENAME} found in:\n{d}\n\n"
                "Please select a valid LabelX project directory.",
            )
            return

        self._load_project(Path(d))

    def _load_project(self, project_dir: Path) -> None:
        """
        Load a project and switch to project mode.

        Flow:
          1. Run integrity check on the project directory.
          2. If invalid, offer auto-repair.
          3. Clear old project caches completely.
          4. Load ProjectManager and activate the project UI.
        """
        # Integrity check first
        check = WorkspaceManager.check_project_integrity(project_dir)
        if not check["valid"]:
            reply = QMessageBox.question(
                self,
                "Project Issues Found",
                f"{check['extra_info']}\n\n"
                f"Missing:\n" +
                "\n".join(f"  - {m}" for m in check["missing"][:10]) +
                "\n\nWould you like to repair the project automatically?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                n = WorkspaceManager.repair_project(project_dir)
                QMessageBox.information(
                    self, "Repaired",
                    f"Created {n} missing director{'y' if n == 1 else 'ies'}.",
                )
            else:
                return

        try:
            # Clear old project data before loading new one
            self._clear_project_caches()

            pm = self.wm.open_project(project_dir)
            self._activate_project(pm)
        except Exception as e:
            QMessageBox.critical(
                self, "Error", f"Failed to load project:\n{e}"
            )

    def _activate_project(self, pm: ProjectManager) -> None:
        """
        Set a ProjectManager as the active project and enter project mode.

        All UI components are refreshed with data from the new project.
        """
        self.pm = pm
        cfg = pm.config

        # Update sidebar to project mode
        self.sidebar.set_project_mode(cfg.project_name, len(cfg.image_map))
        self.setWindowTitle(f"LabelX - {cfg.project_name}")

        # Load settings page with project config
        self.page_settings.load_from_config(
            cfg.tasks, cfg.enabled_tasks
        )

        # Navigate to dashboard and refresh all data views
        self._navigate_project_page("dashboard")
        self._refresh_dashboard()
        self._refresh_gallery()
        self._refresh_search()
        self._sync_task_classes()

    # ══════════════════════════════════════════════════════════════════
    #  Cache management
    # ══════════════════════════════════════════════════════════════════

    def _clear_project_caches(self) -> None:
        """
        Release all project-specific caches when switching or closing
        a project.  Prevents data leakage between projects.
        """
        # Clear thumbnail cache
        try:
            from labelx.core.thumbnail_gen import ThumbnailGenerator
            ThumbnailGenerator.clear_cache()
        except Exception:
            pass

        # Clear gallery image data
        try:
            self.page_gallery.clear_data()
        except AttributeError:
            pass

        # Clear labeling workspace state
        try:
            self.page_labeling.clear_state()
        except AttributeError:
            pass

        # Clear search data
        try:
            self.page_search.clear_data()
        except AttributeError:
            pass

        logger.info("Project caches cleared.")

    # ══════════════════════════════════════════════════════════════════
    #  Data refresh
    # ══════════════════════════════════════════════════════════════════

    def _refresh_dashboard(self) -> None:
        if not self.pm:
            return
        cfg = self.pm.config
        task_classes = {
            t: cfg.tasks[t].get("num_classes", 0) for t in cfg.tasks
        }
        self.page_dashboard.refresh(
            stats=self.pm.stats,
            enabled_tasks=cfg.enabled_tasks,
            task_classes=task_classes,
        )

    def _build_image_data(self) -> list:
        if not self.pm:
            return []
        data = []
        for fname, meta in self.pm.config.image_map.items():
            labels = meta.get("labels", {})
            data.append({
                "filename": fname,
                "status": meta.get("status", ImageStatus.UNLABELED.value),
                "label_count": len(labels),
                "labels": labels,
            })
        return data

    def _refresh_gallery(self) -> None:
        if not self.pm:
            return
        split = Split(self.page_gallery.current_split)
        images_dir = self.pm.config.images_dir(split)
        data = self._build_image_data()
        self.page_gallery.load_images(data, images_dir)

    def _refresh_search(self) -> None:
        if not self.pm:
            return
        data = self._build_image_data()
        self.page_search.load_data(data)

    # ══════════════════════════════════════════════════════════════════
    #  Settings
    # ══════════════════════════════════════════════════════════════════

    def _save_settings(self) -> None:
        if not self.pm:
            QMessageBox.warning(
                self, "No Project",
                "Please create or open a project first.",
            )
            return
        collected = self.page_settings.collect()

        # ── Apply task data to config (in memory) ────────────────────
        for task in TaskType:
            td = collected.get(task.value, {})
            if td.get("enabled"):
                self.pm.config.enable_task(task)
                self.pm.config.set_classes(
                    task,
                    td.get("class_names", []),
                    td.get("colors"),
                )
                # Create missing label dirs
                for split in self.pm.config.splits:
                    lbl_dir = self.pm.config.label_dir(split, task)
                    lbl_dir.mkdir(parents=True, exist_ok=True)
            else:
                self.pm.config.disable_task(task)

        # ── Check for cross-task color conflicts ─────────────────────
        conflicts = self.pm.config.check_color_conflicts()
        if conflicts:
            lines = []
            for c in conflicts:
                lines.append(
                    f"  {c['color']}:  {c['class_a']}  <->  {c['class_b']}"
                )
            QMessageBox.warning(
                self,
                "Color Conflict Detected",
                "The following classes share the same color across "
                "different tasks:\n\n" + "\n".join(lines) +
                "\n\nPlease assign unique colors before saving.",
            )
            return

        # ── Persist ──────────────────────────────────────────────────
        self.pm.config.save_config()  # tasks & classes changed
        self.pm.config.save_data()    # label_dirs may have changed
        self._refresh_dashboard()
        self._sync_task_classes()
        QMessageBox.information(self, "Saved", "Settings saved successfully.")

    # ══════════════════════════════════════════════════════════════════
    #  Import
    # ══════════════════════════════════════════════════════════════════

    def _import_images(self) -> None:
        if not self.pm:
            QMessageBox.warning(
                self, "No Project",
                "Please create or open a project first.",
            )
            return
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Import Images",
            "",
            "Images (*.jpg *.jpeg *.png *.bmp *.tiff *.webp);;All (*)",
        )
        if not files:
            return
        split = Split(self.page_gallery.current_split)
        try:
            imported = self.pm.import_images(
                [Path(f) for f in files], split
            )
            self.sidebar.set_project_info(
                self.pm.config.project_name,
                len(self.pm.config.image_map),
            )
            self._refresh_gallery()
            self._refresh_dashboard()
            QMessageBox.information(
                self,
                "Import Complete",
                f"Imported {len(imported)} image(s).",
            )
        except FileExistsError as e:
            QMessageBox.warning(self, "Duplicate File", str(e))
        except Exception as e:
            QMessageBox.critical(self, "Import Error", str(e))

    # ══════════════════════════════════════════════════════════════════
    #  Labeling workspace — save / load / navigate
    # ══════════════════════════════════════════════════════════════════

    def _open_image_in_labeling(self, filename: str) -> None:
        if not self.pm:
            return
        self._save_current_labels()  # auto-save previous image
        split = Split(self.page_gallery.current_split)
        img_path = self.pm.config.images_dir(split) / filename
        self.page_labeling.load_image(img_path, filename)
        self._load_labels_for_image(filename, split)
        self._navigate_project_page("workspace")

    def _navigate_image(self, delta: int) -> None:
        """Navigate to prev/next image — auto-save then load."""
        if not self.pm:
            return
        self._save_current_labels()  # save current first
        images = sorted(self.pm.config.image_map.keys())
        if not images:
            return
        current = self.page_labeling._current_file
        if current in images:
            idx = images.index(current) + delta
            idx = max(0, min(idx, len(images) - 1))
        else:
            idx = 0
        filename = images[idx]
        split = Split(self.page_gallery.current_split)
        img_path = self.pm.config.images_dir(split) / filename
        self.page_labeling.load_image(img_path, filename)
        self._load_labels_for_image(filename, split)

    def _save_current_labels(self) -> None:
        """Save annotations for the current image to label files."""
        if not self.pm:
            return
        filename = self.page_labeling._current_file
        if not filename:
            return

        from labelx.core.label_io import (
            label_filename_for,
            save_detection,
            save_pose,
            save_segmentation,
        )

        store = self.page_labeling.canvas.store
        all_anns = store.completed_annotations()
        if not all_anns and not self._image_had_labels(filename):
            return  # nothing to save, nothing was loaded

        split = Split(self.page_gallery.current_split)
        img_w, img_h = self.page_labeling.canvas._image_size
        if img_w == 0 or img_h == 0:
            return

        lbl_name = label_filename_for(filename)
        cfg = self.pm.config
        has_any = False

        # Detection
        det_anns = store.by_task(TaskType.DETECTION)
        if cfg.tasks.get("detection", {}).get("enabled"):
            det_path = cfg.label_dir(split, TaskType.DETECTION) / lbl_name
            det_names = cfg.tasks["detection"].get("class_names", [])
            save_detection(det_anns, det_path, det_names, img_w, img_h)
            if det_anns:
                cfg.set_label_mapping(filename, TaskType.DETECTION, lbl_name)
                has_any = True

        # Segmentation
        seg_anns = store.by_task(TaskType.SEGMENTATION)
        if cfg.tasks.get("segmentation", {}).get("enabled"):
            seg_path = cfg.label_dir(split, TaskType.SEGMENTATION) / lbl_name
            seg_names = cfg.tasks["segmentation"].get("class_names", [])
            save_segmentation(seg_anns, seg_path, seg_names, img_w, img_h)
            if seg_anns:
                cfg.set_label_mapping(filename, TaskType.SEGMENTATION, lbl_name)
                has_any = True

        # Pose
        pose_anns = store.by_task(TaskType.POSE)
        if cfg.tasks.get("pose", {}).get("enabled"):
            pose_path = cfg.label_dir(split, TaskType.POSE) / lbl_name
            pose_names = cfg.tasks["pose"].get("class_names", [])
            save_pose(pose_anns, pose_path, pose_names, img_w, img_h)
            if pose_anns:
                cfg.set_label_mapping(filename, TaskType.POSE, lbl_name)
                has_any = True

        # Update status
        new_status = ImageStatus.COMPLETED if has_any else ImageStatus.UNLABELED
        cfg.set_image_status(filename, new_status)
        cfg.save_state()
        logger.info(
            "Labels saved for '%s' — %d det, %d seg, %d pose",
            filename, len(det_anns), len(seg_anns), len(pose_anns),
        )

    def _load_labels_for_image(self, filename: str, split: Split) -> None:
        """Load existing labels from disk and reconstruct on canvas."""
        if not self.pm:
            return

        from labelx.core.label_io import (
            label_filename_for,
            load_detection,
            load_pose,
            load_segmentation,
        )

        cfg = self.pm.config
        img_w, img_h = self.page_labeling.canvas._image_size
        if img_w == 0 or img_h == 0:
            return

        lbl_name = label_filename_for(filename)
        all_annotations = []

        # Detection
        if cfg.tasks.get("detection", {}).get("enabled"):
            det_path = cfg.label_dir(split, TaskType.DETECTION) / lbl_name
            det_names = cfg.tasks["detection"].get("class_names", [])
            det_colors = cfg.tasks["detection"].get("colors", {})
            all_annotations.extend(
                load_detection(det_path, det_names, det_colors, img_w, img_h)
            )

        # Segmentation
        if cfg.tasks.get("segmentation", {}).get("enabled"):
            seg_path = cfg.label_dir(split, TaskType.SEGMENTATION) / lbl_name
            seg_names = cfg.tasks["segmentation"].get("class_names", [])
            seg_colors = cfg.tasks["segmentation"].get("colors", {})
            all_annotations.extend(
                load_segmentation(seg_path, seg_names, seg_colors, img_w, img_h)
            )

        # Pose
        if cfg.tasks.get("pose", {}).get("enabled"):
            pose_path = cfg.label_dir(split, TaskType.POSE) / lbl_name
            pose_names = cfg.tasks["pose"].get("class_names", [])
            pose_colors = cfg.tasks["pose"].get("colors", {})
            kp_names = []  # TODO: load from config when pose keypoint names defined
            all_annotations.extend(
                load_pose(pose_path, pose_names, pose_colors, kp_names, img_w, img_h)
            )

        # Reconstruct on canvas
        self.page_labeling.canvas.load_annotations(all_annotations)
        self.page_labeling.label_sidebar.update_from_store(
            self.page_labeling.canvas.store
        )

        # Update status bar
        total = len(all_annotations)
        status_text = f"{total} label(s) loaded" if total else "No labels"
        self.page_labeling.label_sidebar.info_label.setText(
            self.page_labeling.label_sidebar.info_label.text()
            + f"\nStatus: {status_text}"
        )

    def _image_had_labels(self, filename: str) -> bool:
        """Check if this image previously had label files."""
        if not self.pm:
            return False
        entry = self.pm.config.image_map.get(filename, {})
        return bool(entry.get("labels"))

    # ══════════════════════════════════════════════════════════════════
    #  Keyboard shortcuts
    # ══════════════════════════════════════════════════════════════════

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()
        on_labeling = self.stack.currentIndex() == PAGE_INDEX["workspace"]

        # ── Image navigation (labeling page only) ────────────────────
        if on_labeling:
            if key in (Qt.Key.Key_Left, Qt.Key.Key_A) and not mods:
                self._navigate_image(-1)
                return
            if key in (Qt.Key.Key_Right, Qt.Key.Key_D) and not mods:
                self._navigate_image(1)
                return

            # Tool switching
            _tool_keys = {
                Qt.Key.Key_V: "cursor",
                Qt.Key.Key_B: "box",
                Qt.Key.Key_S: "seg",
                Qt.Key.Key_P: "pose",
            }
            if key in _tool_keys and not mods:
                tool = _tool_keys[key]
                self.page_labeling.toolbar._select(tool)
                return

            # Toggle labels visibility
            if key == Qt.Key.Key_H and not mods:
                eye = self.page_labeling.toolbar.eye_button
                eye.setChecked(not eye.isChecked())
                return

            # Quick class select (1-9)
            if Qt.Key.Key_1 <= key <= Qt.Key.Key_9 and not mods:
                idx = key - Qt.Key.Key_1
                self._quick_select_class(idx)
                return

        # ── Ctrl+S → save labels ─────────────────────────────────────
        if key == Qt.Key.Key_S and mods & Qt.KeyboardModifier.ControlModifier:
            self._save_current_labels()
            return

        super().keyPressEvent(event)

    def _quick_select_class(self, idx: int) -> None:
        """Select the idx-th class for the current tool's task."""
        if not self.pm:
            return
        tool = self.page_labeling.toolbar.current_tool
        task_map = {"box": "detection", "seg": "segmentation", "pose": "pose"}
        task_key = task_map.get(tool)
        if not task_key:
            return
        td = self.pm.config.tasks.get(task_key, {})
        names = td.get("class_names", [])
        colors = td.get("colors", {})
        if idx < len(names):
            name = names[idx]
            color = colors.get(name, "#FF6B6B")
            self.page_labeling.canvas.set_class(name, color)

    # _save_current_labels is defined in the labeling workspace section above

    # ══════════════════════════════════════════════════════════════════
    #  Task class sync
    # ══════════════════════════════════════════════════════════════════

    def _sync_task_classes(self) -> None:
        """Push class definitions from config to the labeling page."""
        if not self.pm:
            return
        task_classes = {}
        used_colors = set()
        for task in TaskType:
            td = self.pm.config.tasks.get(task.value, {})
            if not td.get("enabled"):
                continue
            classes = []
            for name in td.get("class_names", []):
                color = td.get("colors", {}).get(name, "#CCCCCC")
                classes.append({"name": name, "color": color})
                used_colors.add(color.upper())
            task_classes[task.value] = classes
        self.page_labeling.set_task_classes(task_classes, used_colors)
