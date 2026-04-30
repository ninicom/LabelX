"""
Workspace Page — the main labeling canvas.

Layout:
  +------------------------------------------------+-----------+
  |             Floating Toolbar (centred)          |           |
  | +--------------------------------------------+ |  Label    |
  | |                                            | |  List     |
  | |       QGraphicsView Canvas                 | |  Sidebar  |
  | |    (Zoom/Pan, Bbox/Seg/Pose draw)          | |           |
  | |                                            | |  Det      |
  | +--------------------------------------------+ |  Seg      |
  |              Navigation Bar                    |  Pose     |
  +------------------------------------------------+-----------+

Toolbar: semi-transparent with rounded corners (Manifesto compliant).
Canvas:  QGraphicsView with Fit-Vertical default scaling.
Sidebar: labels separated into Detection / Segmentation / Pose boxes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PyQt6.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from labelx.core.annotations import Annotation
from labelx.core.constants import TaskType
from labelx.core.image_loader import ImageLoader
from labelx.ui.icons import Icons
from labelx.ui.theme import C, FONT_FAMILY
from labelx.ui.widgets.canvas import LabelingCanvas
from labelx.ui.widgets.label_selector import FloatingLabelSelector


# ─── Floating Toolbar ───────────────────────────────────────────────────────

class FloatingToolbar(QFrame):
    """
    Floating toolbar for labeling tools.
    Semi-transparent background, rounded corners, centred above canvas.
    Manifesto: "bo goc, co do trong suot nhe"
    """

    tool_selected = pyqtSignal(str)

    TOOLS = [
        ("cursor", Icons.cursor,  "Cursor (V)"),
        ("box",    Icons.box,     "Bounding Box (B)"),
        ("seg",    Icons.seg,     "Segmentation (S)"),
        ("pose",   Icons.pose,    "Pose (P)"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        # Semi-transparent + rounded corners (Manifesto requirement)
        self.setStyleSheet(
            f"FloatingToolbar {{ "
            f"background: rgba(17, 19, 28, 0.88); "
            f"border: 1px solid rgba(42, 46, 66, 0.7); "
            f"border-radius: 14px; "
            f"padding: 4px 10px; }}"
        )
        self.setFixedHeight(48)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(4)

        self._buttons: dict[str, QPushButton] = {}
        self._current = "cursor"

        for key, icon_factory, tooltip in self.TOOLS:
            btn = QPushButton()
            btn.setIcon(icon_factory(22, C.TEXT_DIM))
            btn.setIconSize(QSize(22, 22))
            btn.setFixedSize(40, 36)
            btn.setToolTip(tooltip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(self._btn_style(False))
            btn.clicked.connect(lambda checked, k=key: self._select(k))
            layout.addWidget(btn)
            self._buttons[key] = btn

        # Add separator + eye (toggle labels visibility)
        sep = QFrame()
        sep.setFixedSize(1, 24)
        sep.setStyleSheet(f"background: {C.BORDER};")
        layout.addWidget(sep)

        self._eye_btn = QPushButton()
        self._eye_btn.setIcon(Icons.eye(22, C.TEXT_DIM))
        self._eye_btn.setIconSize(QSize(22, 22))
        self._eye_btn.setFixedSize(40, 36)
        self._eye_btn.setToolTip("Toggle labels visibility (H)")
        self._eye_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._eye_btn.setStyleSheet(self._btn_style(False))
        self._eye_btn.setCheckable(True)
        layout.addWidget(self._eye_btn)

        self._select("cursor")

    @staticmethod
    def _btn_style(active: bool) -> str:
        if active:
            return (
                f"QPushButton {{ background: {C.PRIMARY}; "
                f"border: none; border-radius: 8px; }}"
            )
        return (
            f"QPushButton {{ background: transparent; "
            f"border: none; border-radius: 8px; }}"
            f"QPushButton:hover {{ background: {C.BG_HOVER}; }}"
        )

    def _select(self, key: str) -> None:
        self._current = key
        for k, btn in self._buttons.items():
            if k == key:
                btn.setStyleSheet(self._btn_style(True))
                for tk, tf, _ in self.TOOLS:
                    if tk == k:
                        btn.setIcon(tf(22, C.TEXT_ON_PRIMARY))
            else:
                btn.setStyleSheet(self._btn_style(False))
                for tk, tf, _ in self.TOOLS:
                    if tk == k:
                        btn.setIcon(tf(22, C.TEXT_DIM))
        self.tool_selected.emit(key)

    @property
    def current_tool(self) -> str:
        return self._current

    @property
    def eye_button(self) -> QPushButton:
        return self._eye_btn


# ─── Label Sidebar ──────────────────────────────────────────────────────────

class LabelSidebar(QFrame):
    """
    Right sidebar showing labels grouped by task type.
    Manifesto: "Danh sach nhan da gan phai chia vao cac Box rieng biet
    theo loai (Detection, Segmentation, v.v.) o sidebar."
    """

    label_clicked = pyqtSignal(int)    # annotation uid
    label_deleted = pyqtSignal(int)    # annotation uid

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(260)
        self.setStyleSheet(
            f"LabelSidebar {{ background: {C.BG_SURFACE}; "
            f"border-left: 1px solid {C.BORDER}; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(8)

        # Header
        header = QLabel("Labels")
        header.setFont(QFont(FONT_FAMILY, 15, QFont.Weight.Bold))
        header.setStyleSheet(f"color: {C.TEXT};")
        layout.addWidget(header)

        # Task section colours
        _task_colors = {
            TaskType.DETECTION:    C.SECONDARY,     # coral
            TaskType.SEGMENTATION: C.PRIMARY,       # teal
            TaskType.POSE:         C.ACCENT_PURPLE, # purple
        }

        self._sections: dict[str, QVBoxLayout] = {}
        self._section_frames: dict[str, QFrame] = {}
        self._count_labels: dict[str, QLabel] = {}
        self._label_widgets: dict[int, QWidget] = {}  # uid -> widget

        for task in [TaskType.DETECTION, TaskType.SEGMENTATION, TaskType.POSE]:
            section_frame = QFrame()
            section_frame.setObjectName("CardFlat")
            section_frame.setStyleSheet(
                f"QFrame#CardFlat {{ "
                f"background: {C.BG_ELEVATED}; "
                f"border-radius: 8px; "
                f"border-left: 3px solid {_task_colors[task]}; }}"
            )
            section_layout = QVBoxLayout(section_frame)
            section_layout.setContentsMargins(12, 10, 12, 10)
            section_layout.setSpacing(4)

            # Section title with icon
            title_row = QHBoxLayout()
            title_row.setSpacing(6)

            if task == TaskType.DETECTION:
                icon = Icons.box(16, _task_colors[task])
            elif task == TaskType.SEGMENTATION:
                icon = Icons.seg(16, _task_colors[task])
            else:
                icon = Icons.pose(16, _task_colors[task])

            icon_lbl = QLabel()
            icon_lbl.setPixmap(icon.pixmap(QSize(16, 16)))
            icon_lbl.setFixedSize(18, 18)
            title_row.addWidget(icon_lbl)

            sec_title = QLabel(task.value.capitalize())
            sec_title.setStyleSheet(
                f"color: {_task_colors[task]}; font-size: 12px; font-weight: 600;"
            )
            title_row.addWidget(sec_title)
            title_row.addStretch()

            count_lbl = QLabel("0")
            count_lbl.setFixedSize(22, 16)
            count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            count_lbl.setStyleSheet(
                f"background: {C.BG_DARK}; color: {C.TEXT_MUTED}; "
                f"font-size: 9px; border-radius: 3px;"
            )
            title_row.addWidget(count_lbl)
            self._count_labels[task.value] = count_lbl

            section_layout.addLayout(title_row)

            # Placeholder
            placeholder = QLabel("No labels yet")
            placeholder.setObjectName(f"placeholder_{task.value}")
            placeholder.setStyleSheet(
                f"color: {C.TEXT_MUTED}; font-size: 11px; padding: 6px 0;"
            )
            section_layout.addWidget(placeholder)

            layout.addWidget(section_frame)
            self._sections[task.value] = section_layout
            self._section_frames[task.value] = section_frame

        layout.addStretch()

        # ── Image info ───────────────────────────────────────────────
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {C.BORDER};")
        layout.addWidget(sep)

        self.info_label = QLabel("No image loaded")
        self.info_label.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 11px; padding: 4px 0;"
        )
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

        # Coordinates display
        self.coord_label = QLabel("x: -- , y: --")
        self.coord_label.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 10px; font-family: monospace;"
        )
        layout.addWidget(self.coord_label)

    def update_from_store(self, store) -> None:
        """Refresh sidebar label list from annotation store."""
        # Remove old label widgets
        for uid, widget in list(self._label_widgets.items()):
            widget.setParent(None)
            widget.deleteLater()
        self._label_widgets.clear()

        # Hide/show placeholders and update counts
        for task in [TaskType.DETECTION, TaskType.SEGMENTATION, TaskType.POSE]:
            anns = store.by_task(task)
            count = len(anns)
            self._count_labels[task.value].setText(str(count))

            # Find and toggle placeholder
            section = self._sections[task.value]
            for i in range(section.count()):
                item = section.itemAt(i)
                if item and item.widget():
                    w = item.widget()
                    if w.objectName().startswith("placeholder_"):
                        w.setVisible(count == 0)

            # Add label entries
            for ann in anns:
                row = QWidget()
                row.setObjectName(f"label_row_{ann.uid}")
                hl = QHBoxLayout(row)
                hl.setContentsMargins(4, 2, 4, 2)
                hl.setSpacing(6)

                dot = QLabel()
                dot.setFixedSize(10, 10)
                dot.setStyleSheet(
                    f"background: {ann.color}; border-radius: 5px;"
                )
                hl.addWidget(dot)

                name = QLabel(ann.class_name or f"#{ann.uid}")
                name.setStyleSheet(
                    f"color: {C.TEXT_DIM}; font-size: 11px;"
                )
                hl.addWidget(name, stretch=1)

                # Delete button
                del_btn = QPushButton("\u00d7")
                del_btn.setFixedSize(18, 18)
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {C.TEXT_MUTED}; "
                    f"border: none; font-size: 13px; font-weight: bold; }}"
                    f"QPushButton:hover {{ color: {C.SECONDARY}; }}"
                )
                uid_for_del = ann.uid
                del_btn.clicked.connect(
                    lambda checked, u=uid_for_del: self.label_deleted.emit(u)
                )
                hl.addWidget(del_btn)

                row.setCursor(Qt.CursorShape.PointingHandCursor)
                row.setStyleSheet(
                    f"QWidget:hover {{ background: {C.BG_HOVER}; "
                    f"border-radius: 4px; }}"
                )
                # Click -> emit label_clicked
                uid_for_click = ann.uid
                row.mousePressEvent = (
                    lambda ev, u=uid_for_click: self.label_clicked.emit(u)
                )
                section.addWidget(row)
                self._label_widgets[ann.uid] = row

    def highlight_label(self, uid: Optional[int]) -> None:
        """Highlight the sidebar row matching *uid*, dim all others."""
        for row_uid, widget in self._label_widgets.items():
            if row_uid == uid:
                widget.setStyleSheet(
                    f"background: {C.BG_ACTIVE}; "
                    f"border-radius: 4px; "
                    f"border-left: 3px solid {C.PRIMARY};"
                )
            else:
                widget.setStyleSheet(
                    f"QWidget:hover {{ background: {C.BG_HOVER}; "
                    f"border-radius: 4px; }}"
                )


# ─── Workspace Page ─────────────────────────────────────────────────────────

class WorkspacePage(QWidget):
    """
    Labeling Workspace — canvas + toolbar + label sidebar.

    Canvas uses QGraphicsView with **Fit Vertical** default.
    """

    navigate_image = pyqtSignal(int)           # -1 = prev, +1 = next
    class_created_on_the_fly = pyqtSignal(str, str, str)  # tool, name, color

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_file: Optional[str] = None
        self._original_pixmap: Optional[QPixmap] = None
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Left: canvas area ────────────────────────────────────────
        canvas_wrapper = QWidget()
        canvas_wrapper.setStyleSheet(f"background: {C.BG_DARK};")
        wrapper_layout = QVBoxLayout(canvas_wrapper)
        wrapper_layout.setContentsMargins(0, 8, 0, 0)
        wrapper_layout.setSpacing(0)

        # Floating toolbar (centred)
        toolbar_row = QHBoxLayout()
        toolbar_row.addStretch()
        self.toolbar = FloatingToolbar()
        toolbar_row.addWidget(self.toolbar)
        toolbar_row.addStretch()
        wrapper_layout.addLayout(toolbar_row)

        # ── Interactive Canvas (QGraphicsView) ────────────────────────
        self.canvas = LabelingCanvas()
        wrapper_layout.addWidget(self.canvas, stretch=1)

        # Navigation bar
        nav_bar = QFrame()
        nav_bar.setFixedHeight(48)
        nav_bar.setStyleSheet(
            f"background: {C.BG_SURFACE}; "
            f"border-top: 1px solid {C.BORDER};"
        )
        nav_layout = QHBoxLayout(nav_bar)
        nav_layout.setContentsMargins(16, 0, 16, 0)

        btn_prev = QPushButton("  Previous")
        btn_prev.setIcon(Icons.arrow_left(18, C.TEXT_DIM))
        btn_prev.setIconSize(QSize(18, 18))
        btn_prev.clicked.connect(lambda: self.navigate_image.emit(-1))
        nav_layout.addWidget(btn_prev)

        self.filename_label = QLabel("")
        self.filename_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.filename_label.setStyleSheet(
            f"color: {C.TEXT_DIM}; font-size: 12px;"
        )
        nav_layout.addWidget(self.filename_label, stretch=1)

        btn_next = QPushButton("Next  ")
        btn_next.setIcon(Icons.arrow_right(18, C.TEXT_DIM))
        btn_next.setIconSize(QSize(18, 18))
        btn_next.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        btn_next.clicked.connect(lambda: self.navigate_image.emit(1))
        nav_layout.addWidget(btn_next)

        wrapper_layout.addWidget(nav_bar)
        root.addWidget(canvas_wrapper, stretch=1)

        # ── Right: label sidebar ─────────────────────────────────────
        self.label_sidebar = LabelSidebar()
        root.addWidget(self.label_sidebar)

    def _connect_signals(self) -> None:
        # Toolbar -> Canvas
        self.toolbar.tool_selected.connect(self.canvas.set_tool)

        # Eye toggle -> Canvas
        self.toolbar.eye_button.toggled.connect(
            lambda checked: self.canvas.set_labels_visible(not checked)
        )

        # Canvas -> Sidebar
        self.canvas.annotation_created.connect(self._on_annotation_changed)
        self.canvas.annotation_deleted.connect(self._on_annotation_changed)

        # Canvas -> Label selector popup
        self.canvas.annotation_completed.connect(self._show_label_selector)

        # Canvas selection -> Sidebar highlight
        self.canvas.annotation_selected.connect(self._on_canvas_selection)

        # Sidebar click -> Canvas highlight
        self.label_sidebar.label_clicked.connect(self.canvas.select_annotation)

        # Sidebar delete -> Canvas delete
        self.label_sidebar.label_deleted.connect(self._on_sidebar_delete)

        # Canvas -> Coord display
        self.canvas.cursor_pos_changed.connect(self._update_coords)

        # Label selector
        self._label_selector = FloatingLabelSelector()
        self._label_selector.class_selected.connect(self._on_class_selected)
        self._label_selector.class_created.connect(self._on_class_created)
        self._label_selector.cancelled.connect(self._on_label_cancelled)
        self._pending_ann: Optional[Annotation] = None

        # Last used class (for N key repeat)
        self._last_class_name = ""
        self._last_class_color = "#FF6B6B"
        self.canvas.repeat_last_requested.connect(self._repeat_last)

        # Task classes cache (set by main_window)
        self._task_classes: Dict[str, List[Dict[str, str]]] = {}
        self._global_used_colors: set = set()

    # ── Label Selector Logic ─────────────────────────────────────────
    def _show_label_selector(self, ann: Annotation, screen_pos) -> None:
        """Show the floating class selector after drawing completes."""
        self._pending_ann = ann
        task_key = ann.task.value
        classes = self._task_classes.get(task_key, [])
        self._label_selector.show_at(
            QPoint(int(screen_pos.x()), int(screen_pos.y())),
            classes, self._global_used_colors,
        )

    def _on_class_selected(self, name: str, color: str) -> None:
        if self._pending_ann:
            self.canvas.update_annotation_class(
                self._pending_ann.uid, name, color
            )
            self._last_class_name = name
            self._last_class_color = color
            self.canvas.set_class(name, color)
            self._pending_ann = None
            self.label_sidebar.update_from_store(self.canvas.store)

    def _on_class_created(self, name: str, color: str) -> None:
        """User typed a new class name -> create it on-the-fly."""
        self._on_class_selected(name, color)
        # Signal to main_window to persist the new class
        self.class_created_on_the_fly.emit(
            self.canvas._tool, name, color
        )

    def _on_label_cancelled(self) -> None:
        """User dismissed the popup -> delete the pending annotation."""
        if self._pending_ann:
            uid = self._pending_ann.uid
            self.canvas._remove_graphics(uid)
            self.canvas.store.remove(uid)
            self._pending_ann = None
            self.label_sidebar.update_from_store(self.canvas.store)

    # ── Bidirectional Sync ───────────────────────────────────────────
    def _on_canvas_selection(self, ann) -> None:
        uid = ann.uid if ann else None
        self.label_sidebar.highlight_label(uid)

    def _on_sidebar_delete(self, uid: int) -> None:
        self.canvas._remove_graphics(uid)
        self.canvas.store.remove(uid)
        self.canvas.annotation_deleted.emit(uid)
        self.label_sidebar.update_from_store(self.canvas.store)

    def _on_annotation_changed(self, *args) -> None:
        self.label_sidebar.update_from_store(self.canvas.store)

    def _update_coords(self, x: float, y: float) -> None:
        self.label_sidebar.coord_label.setText(
            f"x: {x:.0f} , y: {y:.0f}"
        )

    def _repeat_last(self) -> None:
        """N key: set the last used class and keep current tool."""
        if self._last_class_name:
            self.canvas.set_class(self._last_class_name, self._last_class_color)

    # ── Task Classes (set by main_window) ────────────────────────────
    def set_task_classes(
        self,
        task_classes: Dict[str, List[Dict[str, str]]],
        used_colors: set,
    ) -> None:
        """Cache the class definitions for the label selector."""
        self._task_classes = task_classes
        self._global_used_colors = used_colors

    # ── Public API ───────────────────────────────────────────────────
    def load_image(self, image_path: Path, filename: str) -> None:
        """Display an image on the canvas using Fit-Vertical scaling."""
        self._current_file = filename
        self.filename_label.setText(filename)

        if image_path.exists():
            self.canvas.load_image(image_path)
            pixmap = QPixmap(str(image_path))
            self.label_sidebar.info_label.setText(
                f"File: {filename}\n"
                f"Size: {pixmap.width()} x {pixmap.height()}"
            )
        else:
            self.canvas.clear_annotations()
            self.label_sidebar.info_label.setText("Image not found")

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def clear(self) -> None:
        self.canvas.clear_annotations()
        self.canvas._scene.clear()
        self.canvas._pixmap_item = None
        self.canvas._image_size = (0, 0)
        self.filename_label.setText("")
        self._current_file = None
        self.label_sidebar.info_label.setText("No image loaded")
        self.label_sidebar.coord_label.setText("x: -- , y: --")
