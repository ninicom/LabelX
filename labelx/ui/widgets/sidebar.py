"""
Sidebar — vertical navigation panel with project context.

Two modes:
  1. **Workspace mode**: only the logo + "Back to Workspace" are shown.
  2. **Project mode**: full navigation with current project name displayed
     under the logo, plus a "Back to Workspace" link.
"""
from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.ui.icons import Icons
from labelx.ui.theme import C, FONT_FAMILY, SIDEBAR_WIDTH


# ─── Navigation items: (key, icon_factory, label) ────────────────────────────
NAV_ITEMS = [
    ("dashboard", Icons.dashboard, "Dashboard"),
    ("settings",  Icons.settings,  "Settings"),
    ("gallery",   Icons.gallery,   "Gallery"),
    ("workspace", Icons.workspace, "Labeling"),
    ("search",    Icons.search,    "Search"),
]


class NavButton(QFrame):
    """Single navigation item in the sidebar."""

    clicked = pyqtSignal(str)

    def __init__(
        self,
        key: str,
        icon_factory,
        label: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.key = key
        self._active = False
        self._icon_factory = icon_factory

        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 12, 0)
        layout.setSpacing(10)

        # Icon
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(24, 24)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon_label)

        # Text
        self.text_label = QLabel(label)
        self.text_label.setFont(QFont(FONT_FAMILY, 13))
        layout.addWidget(self.text_label)
        layout.addStretch()

        # Active indicator bar
        self.indicator = QFrame(self)
        self.indicator.setFixedSize(3, 24)
        self.indicator.setStyleSheet("background: transparent; border-radius: 1px;")

        self._apply_style(False)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.indicator.move(0, (self.height() - 24) // 2)

    def set_active(self, active: bool) -> None:
        self._active = active
        self._apply_style(active)

    def _apply_style(self, active: bool) -> None:
        if active:
            self.setStyleSheet(
                f"NavButton {{ background: {C.SIDEBAR_ACTIVE}; "
                f"border-radius: 8px; }}"
            )
            icon = self._icon_factory(20, C.PRIMARY)
            self.icon_label.setPixmap(icon.pixmap(QSize(20, 20)))
            self.text_label.setStyleSheet(f"color: {C.TEXT}; font-weight: 600;")
            self.indicator.setStyleSheet(
                f"background: {C.PRIMARY}; border-radius: 1px;"
            )
        else:
            self.setStyleSheet(
                "NavButton { background: transparent; border-radius: 8px; }"
            )
            icon = self._icon_factory(20, C.TEXT_DIM)
            self.icon_label.setPixmap(icon.pixmap(QSize(20, 20)))
            self.text_label.setStyleSheet(
                f"color: {C.TEXT_DIM}; font-weight: 400;"
            )
            self.indicator.setStyleSheet(
                "background: transparent; border-radius: 1px;"
            )

    def enterEvent(self, event):
        if not self._active:
            self.setStyleSheet(
                f"NavButton {{ background: {C.SIDEBAR_HOVER}; "
                f"border-radius: 8px; }}"
            )
            icon = self._icon_factory(20, C.TEXT)
            self.icon_label.setPixmap(icon.pixmap(QSize(20, 20)))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._apply_style(self._active)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self.clicked.emit(self.key)
        super().mousePressEvent(event)


class Sidebar(QFrame):
    """
    Vertical sidebar with navigation buttons and project context.

    Signals:
        page_selected(key: str)
        back_to_workspace()
    """

    page_selected = pyqtSignal(str)
    back_to_workspace = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedWidth(SIDEBAR_WIDTH)
        self.setStyleSheet(
            f"Sidebar {{ background: {C.SIDEBAR_BG}; "
            f"border-right: 1px solid {C.BORDER}; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 16, 10, 16)
        layout.setSpacing(2)

        # ── Logo / Title ─────────────────────────────────────────────
        logo_label = QLabel("LabelX")
        logo_label.setFont(QFont(FONT_FAMILY, 20, QFont.Weight.Bold))
        logo_label.setStyleSheet(f"color: {C.PRIMARY}; padding: 4px 8px;")
        layout.addWidget(logo_label)

        # Project name (Manifesto: "Logo luon di kem voi ten Project")
        self.project_name_label = QLabel("No Project Selected")
        self.project_name_label.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 11px; "
            f"padding: 0 8px 4px; font-weight: 500;"
        )
        self.project_name_label.setWordWrap(True)
        layout.addWidget(self.project_name_label)

        # ── Back to Workspace button ─────────────────────────────────
        self.back_btn = QPushButton("  Back to Workspace")
        self.back_btn.setIcon(Icons.arrow_left(16, C.TEXT_DIM))
        self.back_btn.setIconSize(QSize(16, 16))
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; "
            f"color: {C.TEXT_DIM}; font-size: 11px; "
            f"border: none; text-align: left; padding: 4px 8px; }}"
            f"QPushButton:hover {{ color: {C.PRIMARY}; }}"
        )
        self.back_btn.clicked.connect(self.back_to_workspace.emit)
        layout.addWidget(self.back_btn)

        # Separator
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {C.BORDER};")
        layout.addWidget(sep)
        layout.addSpacing(8)

        # ── Nav section label ────────────────────────────────────────
        self.nav_label = QLabel("NAVIGATION")
        self.nav_label.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 10px; "
            f"font-weight: 700; letter-spacing: 1px; padding: 4px 8px;"
        )
        layout.addWidget(self.nav_label)
        layout.addSpacing(4)

        # ── Nav buttons ──────────────────────────────────────────────
        self._buttons: dict[str, NavButton] = {}
        self._nav_widgets: list[QWidget] = []  # for hiding in workspace mode

        for key, icon_factory, label in NAV_ITEMS:
            btn = NavButton(key, icon_factory, label)
            btn.clicked.connect(self._on_nav_click)
            layout.addWidget(btn)
            self._buttons[key] = btn
            self._nav_widgets.append(btn)

        self._nav_widgets.append(self.nav_label)

        layout.addStretch()

        # ── Project info (bottom) ────────────────────────────────────
        sep2 = QFrame()
        sep2.setFixedHeight(1)
        sep2.setStyleSheet(f"background: {C.BORDER};")
        layout.addWidget(sep2)
        layout.addSpacing(8)

        self.info_label = QLabel("")
        self.info_label.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 11px; padding: 2px 8px;"
        )
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

        # Default state
        self.set_workspace_mode()

    # ── Public ───────────────────────────────────────────────────────
    def set_workspace_mode(self) -> None:
        """Switch to workspace mode — hide nav, show 'Project: Not Selected'."""
        self.project_name_label.setText("Project: Not Selected")
        self.project_name_label.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 11px; "
            f"padding: 0 8px 4px; font-weight: 500;"
        )
        self.back_btn.setVisible(False)
        self.info_label.setText("")
        for w in self._nav_widgets:
            w.setVisible(False)

    def set_project_mode(self, project_name: str, image_count: int) -> None:
        """Switch to project mode — show nav + project info."""
        self.project_name_label.setText(f"Project: {project_name}")
        self.project_name_label.setStyleSheet(
            f"color: {C.PRIMARY}; font-size: 11px; "
            f"padding: 0 8px 4px; font-weight: 600;"
        )
        self.back_btn.setVisible(True)
        self.info_label.setText(f"Images: {image_count}")
        for w in self._nav_widgets:
            w.setVisible(True)

    def set_active(self, key: str) -> None:
        for k, btn in self._buttons.items():
            btn.set_active(k == key)

    def set_project_info(self, name: str, image_count: int) -> None:
        """Update project info display."""
        self.set_project_mode(name, image_count)

    # ── Internal ─────────────────────────────────────────────────────
    def _on_nav_click(self, key: str) -> None:
        self.set_active(key)
        self.page_selected.emit(key)
