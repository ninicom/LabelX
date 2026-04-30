"""
FloatingLabelSelector — popup menu for choosing a class after drawing.

Appears near the cursor when an annotation is completed.
Shows task-specific class list with search + on-the-fly class creation.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

from PyQt6.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.core.config import generate_unique_color
from labelx.ui.theme import C, FONT_FAMILY


class FloatingLabelSelector(QFrame):
    """
    Floating popup for selecting a class name after drawing.

    Signals:
        class_selected(name, color)  — user picked an existing class.
        class_created(name, color)   — user created a new class on-the-fly.
        cancelled()                  — user dismissed the popup.
    """

    class_selected = pyqtSignal(str, str)   # name, color
    class_created = pyqtSignal(str, str)    # name, color
    cancelled = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
        )
        self.setFixedSize(240, 320)
        self.setStyleSheet(
            f"FloatingLabelSelector {{ "
            f"background: {C.BG_ELEVATED}; "
            f"border: 1px solid {C.BORDER_FOCUS}; "
            f"border-radius: 10px; "
            f"padding: 8px; }}"
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        self._classes: List[Dict[str, str]] = []  # [{name, color}]
        self._used_colors: set = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        # Header
        header = QLabel("Select Class")
        header.setFont(QFont(FONT_FAMILY, 11, QFont.Weight.Bold))
        header.setStyleSheet(f"color: {C.TEXT};")
        layout.addWidget(header)

        # Search / create input
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search or type new class...")
        self.search_input.setStyleSheet(
            f"background: {C.BG_DARK}; color: {C.TEXT}; "
            f"border: 1px solid {C.BORDER}; border-radius: 6px; "
            f"padding: 6px 8px; font-size: 12px;"
        )
        self.search_input.textChanged.connect(self._filter_list)
        self.search_input.returnPressed.connect(self._on_enter)
        layout.addWidget(self.search_input)

        # Class list
        self.class_list = QListWidget()
        self.class_list.setStyleSheet(
            f"QListWidget {{ background: {C.BG_DARK}; border: none; "
            f"border-radius: 6px; }}"
            f"QListWidget::item {{ color: {C.TEXT}; padding: 6px 8px; "
            f"border-radius: 4px; }}"
            f"QListWidget::item:hover {{ background: {C.BG_HOVER}; }}"
            f"QListWidget::item:selected {{ background: {C.PRIMARY}; "
            f"color: {C.TEXT_ON_PRIMARY}; }}"
        )
        self.class_list.itemDoubleClicked.connect(self._on_item_selected)
        self.class_list.itemClicked.connect(self._on_item_selected)
        layout.addWidget(self.class_list, stretch=1)

        # Hint
        hint = QLabel("Click to select • Type + Enter to create new")
        hint.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 9px;"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Number shortcuts hint
        shortcut_hint = QLabel("Press 1-9 for quick select")
        shortcut_hint.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 9px; font-style: italic;"
        )
        layout.addWidget(shortcut_hint)

    def show_at(
        self,
        global_pos: QPoint,
        classes: List[Dict[str, str]],
        used_colors: set,
    ) -> None:
        """Show the selector at the given global position."""
        self._classes = list(classes)
        self._used_colors = set(used_colors)
        self._populate_list(classes)
        self.search_input.clear()
        self.search_input.setFocus()

        # Position: ensure it stays on screen
        screen = self.screen().availableGeometry() if self.screen() else None
        x, y = global_pos.x(), global_pos.y()
        if screen:
            if x + self.width() > screen.right():
                x = screen.right() - self.width()
            if y + self.height() > screen.bottom():
                y = screen.bottom() - self.height()
        self.move(x, y)
        self.show()

    def _populate_list(self, classes: List[Dict[str, str]]) -> None:
        self.class_list.clear()
        for i, cls in enumerate(classes):
            prefix = f"[{i+1}] " if i < 9 else "    "
            item = QListWidgetItem(f"{prefix}{cls['name']}")
            item.setData(Qt.ItemDataRole.UserRole, cls)
            # Color indicator via icon-like decoration
            item.setForeground(QColor(C.TEXT))
            self.class_list.addItem(item)

    def _filter_list(self, text: str) -> None:
        text_lower = text.strip().lower()
        filtered = [
            c for c in self._classes
            if text_lower in c["name"].lower()
        ] if text_lower else self._classes
        self._populate_list(filtered)

    def _on_item_selected(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self.class_selected.emit(data["name"], data["color"])
            self.hide()

    def _on_enter(self) -> None:
        text = self.search_input.text().strip()
        if not text:
            return

        # Check if it matches an existing class
        for cls in self._classes:
            if cls["name"].lower() == text.lower():
                self.class_selected.emit(cls["name"], cls["color"])
                self.hide()
                return

        # Create new class on-the-fly
        new_color = generate_unique_color(self._used_colors)
        self.class_created.emit(text, new_color)
        self.hide()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        # Escape to cancel
        if key == Qt.Key.Key_Escape:
            self.cancelled.emit()
            self.hide()
            return

        # Number keys 1-9 for quick select
        if Qt.Key.Key_1 <= key <= Qt.Key.Key_9:
            idx = key - Qt.Key.Key_1
            if idx < self.class_list.count():
                item = self.class_list.item(idx)
                self._on_item_selected(item)
                return

        super().keyPressEvent(event)
