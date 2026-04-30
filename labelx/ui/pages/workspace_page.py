"""
Workspace Page — the *landing page* of LabelX.

Shows a card-grid of all projects inside the workspace directory.
The first card is always a "+ Create New Project" action card.
Users can also open an external project folder from here.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import TaskType
from labelx.ui.icons import Icons
from labelx.ui.theme import C, CARD_RADIUS, FONT_FAMILY


# ─── Task colour mapping ────────────────────────────────────────────────────
_TASK_COLORS = {
    TaskType.DETECTION.value:      C.SECONDARY,
    TaskType.SEGMENTATION.value:   C.PRIMARY,
    TaskType.POSE.value:           C.ACCENT_PURPLE,
    TaskType.CLASSIFICATION.value: C.ACCENT_GOLD,
}
_TASK_ICONS = {
    TaskType.DETECTION.value:      Icons.box,
    TaskType.SEGMENTATION.value:   Icons.seg,
    TaskType.POSE.value:           Icons.pose,
    TaskType.CLASSIFICATION.value: Icons.settings,
}

# ── Shared transparent-child stylesheet for cards ────────────────────────────
# Ensures ALL child labels inside a card have transparent backgrounds so
# they never show an opaque block over the card surface / hover gradient.
_CARD_CHILD_TRANSPARENT = (
    "QLabel { background: transparent; }"
    "QPushButton { background: transparent; }"
)


# ─── New Project Dialog ─────────────────────────────────────────────────────
class NewProjectDialog(QDialog):
    """
    Modal dialog for creating a new project.

    Collects: project name + enabled task types (checkboxes).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create New Project")
        self.setMinimumWidth(480)
        self.setStyleSheet(f"QDialog {{ background: {C.BG_SURFACE}; }}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        title = QLabel("Create New Project")
        title.setFont(QFont(FONT_FAMILY, 18, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.TEXT};")
        layout.addWidget(title)

        desc = QLabel(
            "Set a project name and choose which labeling tasks to enable.\n"
            "Only selected task folders will be created."
        )
        desc.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 12px;")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # ── Name input ───────────────────────────────────────────────
        form = QFormLayout()
        form.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. traffic_dataset")
        form.addRow("Project Name:", self.name_input)
        layout.addLayout(form)

        # ── Task checkboxes ──────────────────────────────────────────
        tasks_label = QLabel("Select Task Types:")
        tasks_label.setStyleSheet(
            f"color: {C.TEXT}; font-weight: 600; font-size: 13px;"
        )
        layout.addWidget(tasks_label)

        tasks_frame = QFrame()
        tasks_frame.setStyleSheet(
            f"background: {C.BG_ELEVATED}; border-radius: 8px; "
            f"border: 1px solid {C.BORDER};"
        )
        tasks_layout = QVBoxLayout(tasks_frame)
        tasks_layout.setContentsMargins(16, 12, 16, 12)
        tasks_layout.setSpacing(8)

        self._task_checks: Dict[str, QCheckBox] = {}
        for task in TaskType:
            cb = QCheckBox(f"  {task.value.capitalize()}")
            cb.setStyleSheet(f"font-size: 13px;")
            # Default: detection and segmentation checked
            if task in (TaskType.DETECTION, TaskType.SEGMENTATION):
                cb.setChecked(True)
            tasks_layout.addWidget(cb)
            self._task_checks[task.value] = cb

        layout.addWidget(tasks_frame)

        # ── Buttons ──────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        create_btn = QPushButton("  Create Project")
        create_btn.setIcon(Icons.plus(18, C.TEXT_ON_PRIMARY))
        create_btn.setIconSize(QSize(18, 18))
        create_btn.setObjectName("PrimaryBtn")
        create_btn.clicked.connect(self._validate_and_accept)
        btn_row.addWidget(create_btn)

        layout.addLayout(btn_row)

    def _validate_and_accept(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Error", "Please enter a project name.")
            return
        # Check at least one task selected
        if not any(cb.isChecked() for cb in self._task_checks.values()):
            QMessageBox.warning(
                self, "Error",
                "Please select at least one task type."
            )
            return
        self.accept()

    @property
    def project_name(self) -> str:
        return self.name_input.text().strip()

    @property
    def enabled_tasks(self) -> Set[TaskType]:
        tasks: Set[TaskType] = set()
        for task in TaskType:
            if self._task_checks[task.value].isChecked():
                tasks.add(task)
        return tasks


# ─── "Create New" Card ───────────────────────────────────────────────────────
class CreateNewCard(QFrame):
    """A special card that acts as a '+ Create New Project' button."""

    clicked = pyqtSignal()

    _STYLE_IDLE = (
        f"QFrame#Card {{ "
        f"  border: 2px dashed {C.BORDER}; "
        f"  border-radius: {CARD_RADIUS}px; "
        f"  background: transparent; "
        f"}} "
        + _CARD_CHILD_TRANSPARENT
    )
    _STYLE_HOVER = (
        f"QFrame#Card {{ "
        f"  border: 2px dashed {C.PRIMARY}; "
        f"  border-radius: {CARD_RADIUS}px; "
        f"  background: {C.BG_HOVER}; "
        f"}} "
        + _CARD_CHILD_TRANSPARENT
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(280, 140)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.setStyleSheet(self._STYLE_IDLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Plus icon
        icon_lbl = QLabel("\u2795")
        icon_lbl.setFont(QFont(FONT_FAMILY, 28))
        icon_lbl.setStyleSheet(f"color: {C.PRIMARY};")
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_lbl)

        # Label
        text = QLabel("Create New Project")
        text.setFont(QFont(FONT_FAMILY, 13, QFont.Weight.DemiBold))
        text.setStyleSheet(f"color: {C.TEXT_DIM};")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(text)

    def mousePressEvent(self, event):
        self.clicked.emit()
        super().mousePressEvent(event)

    def enterEvent(self, event):
        self.setStyleSheet(self._STYLE_HOVER)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self._STYLE_IDLE)
        super().leaveEvent(event)


# ─── Project Card ────────────────────────────────────────────────────────────
class ProjectCard(QFrame):
    """A card representing a single project in the workspace."""

    clicked = pyqtSignal(str)          # project path
    delete_requested = pyqtSignal(str) # project path

    _STYLE_IDLE = (
        f"QFrame#Card {{ background: {C.BG_SURFACE}; "
        f"border: 1px solid {C.BORDER}; "
        f"border-radius: {CARD_RADIUS}px; }} "
        + _CARD_CHILD_TRANSPARENT
    )
    _STYLE_HOVER = (
        f"QFrame#Card {{ background: {C.BG_HOVER}; "
        f"border: 1px solid {C.PRIMARY_DIM}; "
        f"border-radius: {CARD_RADIUS}px; }} "
        + _CARD_CHILD_TRANSPARENT
    )

    def __init__(
        self,
        project_data: Dict[str, Any],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._project_path = project_data["path"]
        self.setObjectName("Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(280, 140)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.setStyleSheet(self._STYLE_IDLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        # Project name
        name = QLabel(project_data["name"])
        name.setFont(QFont(FONT_FAMILY, 16, QFont.Weight.Bold))
        name.setStyleSheet(f"color: {C.TEXT};")
        layout.addWidget(name)

        # Image count
        img_count = project_data.get("image_count", 0)
        info = QLabel(f"{img_count} image{'s' if img_count != 1 else ''}")
        info.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 12px;")
        layout.addWidget(info)

        # Task badges
        tasks_row = QHBoxLayout()
        tasks_row.setSpacing(6)
        for task_val in project_data.get("enabled_tasks", []):
            badge = QLabel(f" {task_val.capitalize()} ")
            color = _TASK_COLORS.get(task_val, C.TEXT_DIM)
            badge.setStyleSheet(
                f"background: {color}20; color: {color}; "
                f"font-size: 10px; font-weight: 600; "
                f"border-radius: 3px; padding: 2px 6px;"
            )
            tasks_row.addWidget(badge)
        tasks_row.addStretch()
        layout.addLayout(tasks_row)

        layout.addStretch()

        # Path (muted)
        path_lbl = QLabel(str(Path(self._project_path).name))
        path_lbl.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 10px;"
        )
        path_lbl.setToolTip(self._project_path)
        layout.addWidget(path_lbl)

    def mousePressEvent(self, event):
        self.clicked.emit(self._project_path)
        super().mousePressEvent(event)

    def enterEvent(self, event):
        self.setStyleSheet(self._STYLE_HOVER)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self._STYLE_IDLE)
        super().leaveEvent(event)


# ─── Workspace Page ──────────────────────────────────────────────────────────
class WorkspacePage(QWidget):
    """
    Landing page: shows all projects in the workspace.

    The first card in the grid is always a "+ Create New Project" card.

    Signals:
        create_project_requested()
        open_project_requested(path: str)
        open_external_requested()   — user wants to open a project from outside
    """

    create_project_requested = pyqtSignal()
    open_project_requested = pyqtSignal(str)
    open_external_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(0)

        # ── Header ───────────────────────────────────────────────────
        header = QHBoxLayout()

        title_col = QVBoxLayout()
        title = QLabel("Workspace")
        title.setObjectName("PageTitle")
        title_col.addWidget(title)

        subtitle = QLabel("Select a project or create a new one")
        subtitle.setObjectName("PageSubtitle")
        title_col.addWidget(subtitle)

        header.addLayout(title_col)
        header.addStretch()

        # Action buttons (header) — styled to match Dashboard Quick Actions
        btn_new = QPushButton("  New Project")
        btn_new.setIcon(Icons.plus(18, C.TEXT_ON_PRIMARY))
        btn_new.setIconSize(QSize(18, 18))
        btn_new.setObjectName("PrimaryBtn")
        btn_new.setMinimumHeight(44)
        btn_new.clicked.connect(self.create_project_requested.emit)
        header.addWidget(btn_new)

        btn_open_ext = QPushButton("  Open External")
        btn_open_ext.setIcon(Icons.folder(18, C.TEXT))
        btn_open_ext.setIconSize(QSize(18, 18))
        btn_open_ext.setMinimumHeight(44)
        btn_open_ext.clicked.connect(self.open_external_requested.emit)
        header.addWidget(btn_open_ext)

        root.addLayout(header)
        root.addSpacing(24)

        # ── Project count ────────────────────────────────────────────
        self.count_label = QLabel("0 projects")
        self.count_label.setStyleSheet(
            f"color: {C.TEXT_DIM}; font-size: 12px; padding-bottom: 8px;"
        )
        root.addWidget(self.count_label)

        # ── Scroll area for project cards ────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self._grid_container = QWidget()
        self._grid_layout = QGridLayout(self._grid_container)
        self._grid_layout.setSpacing(16)
        self._grid_layout.setContentsMargins(0, 0, 8, 0)

        scroll.setWidget(self._grid_container)
        root.addWidget(scroll)

    # ── Public API ───────────────────────────────────────────────────
    def load_projects(self, projects: List[Dict[str, Any]]) -> None:
        """
        Populate the grid with project cards.

        The first cell is always a '+ Create New Project' action card.
        """
        # Clear existing cards
        while self._grid_layout.count():
            item = self._grid_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        self.count_label.setText(
            f"{len(projects)} project{'s' if len(projects) != 1 else ''}"
        )

        cols = 3

        # ── First card: always "Create New" ──────────────────────────
        create_card = CreateNewCard()
        create_card.clicked.connect(self.create_project_requested.emit)
        self._grid_layout.addWidget(create_card, 0, 0)

        # ── Project cards fill the remaining cells ───────────────────
        for idx, proj in enumerate(projects):
            card = ProjectCard(proj)
            card.clicked.connect(self.open_project_requested.emit)
            # offset by 1 because slot 0 is the Create card
            pos = idx + 1
            row, col = divmod(pos, cols)
            self._grid_layout.addWidget(card, row, col)

        # Fill remaining columns with spacers for uniform sizing
        total = len(projects) + 1   # +1 for the Create card
        remainder = total % cols
        if remainder:
            last_row = total // cols
            for col in range(remainder, cols):
                spacer = QWidget()
                spacer.setSizePolicy(
                    QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
                )
                self._grid_layout.addWidget(spacer, last_row, col)
