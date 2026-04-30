"""
Dashboard Page — project overview, statistics cards, and quick actions.

Quick Actions now route through the Workspace page for project management.
The old "Open Project" (file dialog) is removed; replaced with
"Switch Workspace" which navigates to the workspace landing page.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import ImageStatus, TaskType
from labelx.ui.icons import Icons
from labelx.ui.theme import C, FONT_FAMILY


class StatCard(QFrame):
    """A single statistic card with icon, value, and label."""

    def __init__(
        self,
        icon: str,
        value: str,
        label: str,
        accent: str = C.PRIMARY,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumSize(200, 110)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(6)

        # Icon + value row
        top = QHBoxLayout()
        icon_lbl = QLabel(icon)
        icon_lbl.setFont(QFont(FONT_FAMILY, 22))
        icon_lbl.setStyleSheet(f"color: {accent};")
        icon_lbl.setFixedWidth(36)
        top.addWidget(icon_lbl)
        top.addStretch()

        val_lbl = QLabel(value)
        val_lbl.setFont(QFont(FONT_FAMILY, 28, QFont.Weight.Bold))
        val_lbl.setStyleSheet(f"color: {C.TEXT};")
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        top.addWidget(val_lbl)
        layout.addLayout(top)

        # Label
        desc = QLabel(label)
        desc.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 12px;")
        layout.addWidget(desc)

        # Store ref for updates
        self._value_label = val_lbl

    def set_value(self, v: str) -> None:
        self._value_label.setText(v)


class DashboardPage(QWidget):
    """
    Project Dashboard — shows overview stats and quick actions.

    Signals:
        create_project_requested()   — open the new-project dialog
        switch_workspace_requested() — navigate back to workspace page
        navigate_to(page_key: str)   — navigate to another project page
    """

    create_project_requested = pyqtSignal()
    switch_workspace_requested = pyqtSignal()
    navigate_to = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 20)
        root.setSpacing(0)

        # ── Header ───────────────────────────────────────────────────
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel("Project overview and quick actions")
        subtitle.setObjectName("PageSubtitle")
        root.addWidget(subtitle)
        root.addSpacing(24)

        # ── Scroll area for content ──────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 8, 0)
        cl.setSpacing(20)

        # ── Stat cards row ───────────────────────────────────────────
        stats_grid = QGridLayout()
        stats_grid.setSpacing(16)

        self.card_total   = StatCard("\u25A6", "0", "Total Images",
                                     C.PRIMARY)
        self.card_labeled = StatCard("\u2714", "0", "Completed",
                                     C.STATUS_OK)
        self.card_wip     = StatCard("\u270E", "0", "In Progress",
                                     C.STATUS_WARN)
        self.card_unlabel = StatCard("\u25CB", "0", "Unlabeled",
                                     C.TEXT_DIM)

        stats_grid.addWidget(self.card_total,   0, 0)
        stats_grid.addWidget(self.card_labeled, 0, 1)
        stats_grid.addWidget(self.card_wip,     0, 2)
        stats_grid.addWidget(self.card_unlabel, 0, 3)
        cl.addLayout(stats_grid)

        # ── Tasks overview ───────────────────────────────────────────
        section = QLabel("Enabled Tasks")
        section.setObjectName("SectionTitle")
        cl.addWidget(section)

        self.tasks_container = QHBoxLayout()
        self.tasks_container.setSpacing(12)

        self._task_widgets: dict[str, QFrame] = {}
        for task in TaskType:
            card = QFrame()
            card.setObjectName("Card")
            card.setMinimumSize(160, 70)
            card.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 12, 16, 12)

            name_lbl = QLabel(task.value.capitalize())
            name_lbl.setStyleSheet(
                f"font-weight: 600; font-size: 14px; color: {C.TEXT};"
            )
            card_layout.addWidget(name_lbl)

            status_lbl = QLabel("Disabled")
            status_lbl.setObjectName(f"task_status_{task.value}")
            status_lbl.setStyleSheet(
                f"color: {C.TEXT_MUTED}; font-size: 11px;"
            )
            card_layout.addWidget(status_lbl)

            self.tasks_container.addWidget(card)
            self._task_widgets[task.value] = card

        cl.addLayout(self.tasks_container)

        # ── Quick actions ────────────────────────────────────────────
        section2 = QLabel("Quick Actions")
        section2.setObjectName("SectionTitle")
        cl.addWidget(section2)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(12)

        btn_new = QPushButton("  New Project")
        btn_new.setIcon(Icons.plus(18, C.TEXT_ON_PRIMARY))
        btn_new.setIconSize(QSize(18, 18))
        btn_new.setObjectName("PrimaryBtn")
        btn_new.setMinimumHeight(44)
        btn_new.clicked.connect(self.create_project_requested.emit)
        actions_row.addWidget(btn_new)

        # "Switch Workspace" → navigates to workspace page (no file dialog)
        btn_switch = QPushButton("  Switch Workspace")
        btn_switch.setIcon(Icons.arrow_left(18, C.TEXT))
        btn_switch.setIconSize(QSize(18, 18))
        btn_switch.setMinimumHeight(44)
        btn_switch.clicked.connect(self.switch_workspace_requested.emit)
        actions_row.addWidget(btn_switch)

        btn_gallery = QPushButton("  Browse Gallery")
        btn_gallery.setIcon(Icons.gallery(18, C.TEXT))
        btn_gallery.setIconSize(QSize(18, 18))
        btn_gallery.setMinimumHeight(44)
        btn_gallery.clicked.connect(lambda: self.navigate_to.emit("gallery"))
        actions_row.addWidget(btn_gallery)

        btn_label = QPushButton("  Start Labeling")
        btn_label.setIcon(Icons.workspace(18, C.TEXT))
        btn_label.setIconSize(QSize(18, 18))
        btn_label.setMinimumHeight(44)
        btn_label.clicked.connect(
            lambda: self.navigate_to.emit("workspace")
        )
        actions_row.addWidget(btn_label)

        cl.addLayout(actions_row)

        cl.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll)

    # ── Public update method ─────────────────────────────────────────
    def refresh(
        self,
        stats: dict[str, int] | None = None,
        enabled_tasks: set | None = None,
        task_classes: dict[str, int] | None = None,
    ) -> None:
        """Refresh dashboard cards from ProjectManager data."""
        if stats:
            total = sum(stats.values())
            self.card_total.set_value(str(total))
            self.card_labeled.set_value(
                str(stats.get(ImageStatus.COMPLETED.value, 0))
            )
            self.card_wip.set_value(
                str(stats.get(ImageStatus.LABELING.value, 0))
            )
            self.card_unlabel.set_value(
                str(stats.get(ImageStatus.UNLABELED.value, 0))
            )

        if enabled_tasks is not None and task_classes is not None:
            for task in TaskType:
                card = self._task_widgets.get(task.value)
                if card is None:
                    continue
                status_lbl = card.findChild(
                    QLabel, f"task_status_{task.value}"
                )
                if task in enabled_tasks:
                    n = task_classes.get(task.value, 0)
                    status_lbl.setText(f"Enabled  |  {n} classes")
                    status_lbl.setStyleSheet(
                        f"color: {C.STATUS_OK}; font-size: 11px;"
                    )
                else:
                    status_lbl.setText("Disabled")
                    status_lbl.setStyleSheet(
                        f"color: {C.TEXT_MUTED}; font-size: 11px;"
                    )
