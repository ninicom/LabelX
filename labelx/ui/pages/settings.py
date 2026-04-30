"""
Settings Page — manage tasks, class names, and colours for each task type.

Each class row:
  [Color Swatch 24px] -10px- [Class Name (expanding)] -- [Hex #xxx] [Rename] [Remove]

All spacing, heights, and margins are controlled precisely to prevent
text clipping and overlapping.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Set

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import TaskType
from labelx.ui.icons import Icons
from labelx.ui.theme import C, BUTTON_RADIUS, FONT_FAMILY


# ── Pixel constants ─────────────────────────────────────────────────────────
_ROW_HEIGHT   = 40          # fixed height for each class row
_SWATCH_SIZE  = 22          # colour swatch square
_BTN_H        = 28          # button height
_BTN_W_SM     = 68          # small button width (Rename / Remove)
_GAP          = 10          # spacing between all elements in a row


# ── Button style strings ────────────────────────────────────────────────────
_RENAME_BTN_QSS = (
    f"QPushButton {{ "
    f"  background: #374151; color: #fff; "
    f"  border: 1px solid #4B5563; "
    f"  border-radius: {BUTTON_RADIUS}px; "
    f"  font-size: 11px; font-weight: 500; "
    f"  padding: 2px 6px; "
    f"}} "
    f"QPushButton:hover {{ "
    f"  background: #4B5563; border-color: #3B82F6; "
    f"}} "
    f"QPushButton:pressed {{ "
    f"  background: #1F2937; border-color: #3B82F6; "
    f"}}"
)

_REMOVE_BTN_QSS = (
    f"QPushButton {{ "
    f"  background: #EF4444; color: #fff; "
    f"  border: none; "
    f"  border-radius: {BUTTON_RADIUS}px; "
    f"  font-size: 11px; font-weight: 600; "
    f"  padding: 2px 6px; "
    f"}} "
    f"QPushButton:hover {{ background: #DC2626; }} "
    f"QPushButton:pressed {{ background: #B91C1C; }}"
)


class ColorSwatch(QFrame):
    """Small clickable colour swatch."""

    clicked = pyqtSignal()

    def __init__(self, color: str, size: int = _SWATCH_SIZE, parent=None):
        super().__init__(parent)
        self._color = color
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply()

    @property
    def color(self) -> str:
        return self._color

    @color.setter
    def color(self, c: str):
        self._color = c
        self._apply()

    def _apply(self):
        self.setStyleSheet(
            f"background: {self._color}; border-radius: 4px; "
            f"border: 2px solid {C.BORDER};"
        )

    def mousePressEvent(self, event):
        self.clicked.emit()
        super().mousePressEvent(event)


class ClassEditor(QFrame):
    """
    Editor widget for a single task type.

    Shows: enable toggle, class list with colour swatches + rename/remove.

    Parameters:
        color_pool_fn:  Callable that returns the set of all hex colours
                        used across ALL task editors (global pool).
                        Used to avoid cross-task colour duplication.
    """

    changed = pyqtSignal()

    def __init__(
        self,
        task: TaskType,
        enabled: bool = False,
        class_names: Optional[List[str]] = None,
        colors: Optional[Dict[str, str]] = None,
        color_pool_fn: Optional[callable] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.task = task
        self._color_pool_fn = color_pool_fn or (lambda: set())
        self.setObjectName("Card")
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # ── Header row: toggle + task name ───────────────────────────
        header = QHBoxLayout()
        self.toggle = QCheckBox()
        self.toggle.setChecked(enabled)
        self.toggle.stateChanged.connect(lambda: self.changed.emit())
        header.addWidget(self.toggle)

        title = QLabel(task.value.capitalize())
        title.setFont(QFont(FONT_FAMILY, 15, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.TEXT};")
        header.addWidget(title)
        header.addStretch()

        count_label = QLabel()
        count_label.setStyleSheet(
            f"color: {C.TEXT_DIM}; font-size: 12px;"
        )
        self._count_label = count_label
        header.addWidget(count_label)
        layout.addLayout(header)

        # ── Class list ───────────────────────────────────────────────
        self.class_list = QListWidget()
        self.class_list.setMinimumHeight(120)
        self.class_list.setMaximumHeight(360)
        self.class_list.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.class_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.class_list.setStyleSheet(
            f"QListWidget {{ "
            f"  background: {C.BG_DARK}; "
            f"  border: 1px solid {C.BORDER}; "
            f"  border-radius: {BUTTON_RADIUS}px; "
            f"  padding: 4px; "
            f"}} "
            f"QListWidget::item {{ "
            f"  padding: 0px; margin: 1px 0; border: none; "
            f"  background: transparent; "
            f"  color: transparent;"
            f"}} "
            f"QListWidget::item:selected {{ "
            f"  background: {C.BG_HOVER}; border-radius: 4px; "
            f"}}"
        )
        layout.addWidget(self.class_list)

        # ── Add row ──────────────────────────────────────────────────
        add_row = QHBoxLayout()
        add_row.setSpacing(8)

        self.input = QLineEdit()
        self.input.setPlaceholderText("New class name...")
        self.input.setStyleSheet(
            f"QLineEdit {{ "
            f"  background: {C.BG_DARK}; color: {C.TEXT}; "
            f"  border: 1px solid {C.BORDER}; "
            f"  border-radius: {BUTTON_RADIUS}px; "
            f"  padding: 8px 12px; "
            f"}} "
            f"QLineEdit:focus {{ border-color: {C.PRIMARY}; }} "
            f"QLineEdit::placeholder {{ color: {C.TEXT_MUTED}; }}"
        )
        self.input.returnPressed.connect(self._add_class)
        add_row.addWidget(self.input)

        btn_add = QPushButton("Add")
        btn_add.setObjectName("  SuccessBtn")
        btn_add.setIcon(Icons.plus(14, C.TEXT))
        btn_add.setIconSize(QSize(14, 14))
        btn_add.setFixedHeight(36)
        btn_add.setFixedWidth(80)
        btn_add.clicked.connect(self._add_class)
        add_row.addWidget(btn_add)

        layout.addLayout(add_row)

        # Populate
        self._colors: Dict[str, str] = dict(colors or {})
        for name in (class_names or []):
            self._insert_class_item(name)
        self._update_count()

    # ── Public getters ───────────────────────────────────────────────
    @property
    def is_enabled(self) -> bool:
        return self.toggle.isChecked()

    def get_class_names(self) -> List[str]:
        names = []
        for i in range(self.class_list.count()):
            names.append(self.class_list.item(i).text())
        return names

    def get_colors(self) -> Dict[str, str]:
        return dict(self._colors)

    # ── Internal ─────────────────────────────────────────────────────
    def _add_class(self) -> None:
        name = self.input.text().strip()
        if not name:
            return
        # Check duplicate
        for i in range(self.class_list.count()):
            if self.class_list.item(i).text() == name:
                return
        self._insert_class_item(name)
        self.input.clear()
        self._update_count()
        self.changed.emit()

    def _remove_class_at(self, row: int) -> None:
        """Remove the class at the given row index."""
        if row < 0 or row >= self.class_list.count():
            return
        # Destroy the item-widget BEFORE removing the item
        old_widget = self.class_list.itemWidget(self.class_list.item(row))
        if old_widget:
            self.class_list.removeItemWidget(self.class_list.item(row))
            old_widget.setParent(None)
            old_widget.deleteLater()
        item = self.class_list.takeItem(row)
        if item:
            self._colors.pop(item.text(), None)
        self._update_count()
        self.changed.emit()

    def _rename_class_at(self, row: int) -> None:
        """Rename the class at the given row index via an input dialog."""
        if row < 0 or row >= self.class_list.count():
            return
        item = self.class_list.item(row)
        old_name = item.text()

        new_name, ok = QInputDialog.getText(
            self,
            "Rename Class",
            f"Rename '{old_name}' to:",
            QLineEdit.EchoMode.Normal,
            old_name,
        )
        new_name = new_name.strip() if ok else ""
        if not new_name or new_name == old_name:
            return

        # Check duplicate
        for i in range(self.class_list.count()):
            if self.class_list.item(i).text() == new_name:
                QMessageBox.warning(
                    self, "Duplicate",
                    f"A class named '{new_name}' already exists.",
                )
                return

        # Preserve the old colour under the new name
        color = self._colors.pop(old_name, None)
        if color:
            self._colors[new_name] = color

        item.setText(new_name)
        self._rebuild_row(row, new_name)
        self.changed.emit()

    def _change_color_at(self, row: int) -> None:
        """Open a color picker for the class at the given row.

        Warns if the chosen colour is already used by another task.
        """
        if row < 0 or row >= self.class_list.count():
            return
        item = self.class_list.item(row)
        name = item.text()
        old_color = self._colors.get(name, "#ffffff")

        color = QColorDialog.getColor(
            QColor(old_color), self, f"Pick color for '{name}'"
        )
        if not color.isValid():
            return

        new_hex = color.name().upper()

        # Check global conflict (skip our own current color for this name)
        global_pool = self._color_pool_fn()
        own_upper = old_color.upper()
        # Remove our old color from the pool so self-replacement is ok
        global_pool.discard(own_upper)
        if new_hex in global_pool:
            QMessageBox.warning(
                self,
                "Color Conflict",
                f"The color {color.name()} is already used by a class "
                f"in another Task.\n\nPlease choose a different color.",
            )
            return

        self._colors[name] = color.name()
        self._rebuild_row(row, name)
        self.changed.emit()

    def _insert_class_item(self, name: str) -> None:
        from labelx.core.config import generate_unique_color

        if name not in self._colors:
            # Use the global color pool to avoid cross-task duplicates
            global_pool = self._color_pool_fn()
            self._colors[name] = generate_unique_color(global_pool)

        item = QListWidgetItem()
        item.setText(name)
        item.setSizeHint(QSize(0, _ROW_HEIGHT))
        self.class_list.addItem(item)

        row = self.class_list.count() - 1
        self._rebuild_row(row, name)

    def _clear_list(self) -> None:
        """Destroy ALL item-widgets and clear the QListWidget completely.

        This ensures no orphaned widgets linger behind new ones.
        Must be called before any bulk re-population (e.g. load_from_config).
        """
        for i in range(self.class_list.count()):
            w = self.class_list.itemWidget(self.class_list.item(i))
            if w:
                self.class_list.removeItemWidget(self.class_list.item(i))
                w.setParent(None)
                w.deleteLater()
        self.class_list.clear()

    def _rebuild_all_rows(self) -> None:
        """Rebuild every row widget (needed after remove/rename to fix indices).

        Destroys old widgets first, then creates fresh ones.
        """
        for i in range(self.class_list.count()):
            name = self.class_list.item(i).text()
            self._rebuild_row(i, name)

    def _rebuild_row(self, row: int, name: str) -> None:
        """
        Build (or rebuild) the custom widget for a single class row.

        Layout: [Swatch 24px] -10px- [Name (expand)] -stretch- [Hex] [Rename] [Remove]

        Always destroys the previous item-widget first so nothing
        is orphaned underneath the new one.
        """
        color = self._colors.get(name, C.TEXT_DIM)
        item = self.class_list.item(row)

        # ── Destroy old widget if present ─────────────────────────────
        old = self.class_list.itemWidget(item)
        if old:
            self.class_list.removeItemWidget(item)
            old.setParent(None)
            old.deleteLater()

        # ── Container widget ─────────────────────────────────────────
        widget = QWidget()
        widget.setFixedHeight(_ROW_HEIGHT)
        widget.setStyleSheet("background: transparent;")

        hl = QHBoxLayout(widget)
        hl.setContentsMargins(8, 2, 8, 2)
        hl.setSpacing(_GAP)

        # ── 1. Colour swatch (fixed 24×24, clickable) ────────────────
        swatch = ColorSwatch(color, size=24)
        swatch.setFixedSize(24, 24)
        swatch.clicked.connect(lambda r=row: self._change_color_at(r))
        hl.addWidget(swatch)

        # ── 2. Class name label (expanding, never clipped) ───────────
        label = QLabel(name)
        label.setStyleSheet(
            f"color: {color}; font-weight: 600; font-size: 13px; "
            f"background: transparent; padding-left: 2px;"
        )
        label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        label.setMinimumWidth(60)
        label.setMinimumHeight(24)
        hl.addWidget(label)

        # ── 3. Hex colour code (fixed width, muted, right-aligned) ───
        hex_lbl = QLabel(color.upper())
        hex_lbl.setStyleSheet(
            f"color: {C.TEXT_MUTED}; font-size: 10px; "
            f"font-family: 'Consolas', 'Courier New', monospace; "
            f"background: transparent;"
        )
        hex_lbl.setFixedWidth(62)
        hex_lbl.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        hl.addWidget(hex_lbl)

        # ── 4. Rename button (grey, border highlight on press) ───────
        btn_rename = QPushButton("Rename")
        btn_rename.setFixedSize(_BTN_W_SM, _BTN_H)
        btn_rename.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_rename.setStyleSheet(_RENAME_BTN_QSS)
        btn_rename.clicked.connect(lambda _, r=row: self._rename_class_at(r))
        hl.addWidget(btn_rename)

        # ── 5. Remove button (red, high contrast) ────────────────────
        btn_rm = QPushButton("Remove")
        btn_rm.setFixedSize(_BTN_W_SM, _BTN_H)
        btn_rm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_rm.setStyleSheet(_REMOVE_BTN_QSS)
        btn_rm.clicked.connect(lambda _, r=row: self._remove_class_at(r))
        hl.addWidget(btn_rm)

        # ── Apply to list item ───────────────────────────────────────
        # ColorSwatch signal không có tham số mặc định
        swatch.clicked.connect(lambda it=item: self._change_color_at(self.class_list.row(it)))
        
        # QPushButton signal mặc định trả về biến 'checked' (boolean), nên ta dùng `_` để hứng
        btn_rename.clicked.connect(lambda _, it=item: self._rename_class_at(self.class_list.row(it)))
        
        btn_rm.clicked.connect(lambda _, it=item: self._remove_class_at(self.class_list.row(it)))
        
        item.setSizeHint(QSize(0, _ROW_HEIGHT))
        self.class_list.setItemWidget(item, widget)

    def _update_count(self) -> None:
        n = self.class_list.count()
        self._count_label.setText(f"{n} class{'es' if n != 1 else ''}")


class SettingsPage(QWidget):
    """
    Class & Task Settings page.

    Emits ``settings_changed()`` after the user clicks Save.
    """

    settings_changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._editors: Dict[str, ClassEditor] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 20)
        root.setSpacing(0)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Configure task types and class definitions for your project"
        )
        subtitle.setObjectName("PageSubtitle")
        root.addWidget(subtitle)
        root.addSpacing(20)

        # ── Scroll area ──────────────────────────────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 8, 0)
        cl.setSpacing(16)

        for task in TaskType:
            editor = ClassEditor(
                task, enabled=False,
                color_pool_fn=self._get_global_color_pool,
            )
            cl.addWidget(editor)
            self._editors[task.value] = editor

        # ── Save button ──────────────────────────────────────────────
        cl.addSpacing(8)
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        save_btn = QPushButton("  Save Settings")
        save_btn.setIcon(Icons.save(18, C.TEXT))
        save_btn.setIconSize(QSize(18, 18))
        save_btn.setObjectName("   SuccessBtn")
        save_btn.setMinimumHeight(44)
        save_btn.setMinimumWidth(180)
        save_btn.clicked.connect(self.settings_changed.emit)
        btn_row.addWidget(save_btn)
        cl.addLayout(btn_row)

        cl.addStretch()
        scroll.setWidget(content)
        root.addWidget(scroll)

    # ── Public API ───────────────────────────────────────────────────
    def load_from_config(self, tasks_data: dict, enabled_tasks: set) -> None:
        """Populate editors from the project's config data.

        Uses ``_clear_list()`` to fully destroy old item-widgets
        before re-populating, preventing ghost overlays.
        """
        for task in TaskType:
            editor = self._editors.get(task.value)
            if not editor:
                continue
            td = tasks_data.get(task.value, {})
            editor.toggle.setChecked(task in enabled_tasks)
            # ── Destroy ALL old widgets, then clear items ────────
            editor._clear_list()
            editor._colors = dict(td.get("colors", {}))
            for name in td.get("class_names", []):
                editor._insert_class_item(name)
            editor._update_count()

    def collect(self) -> Dict[str, dict]:
        """
        Return current editor state as:
        ``{ task_value: { "enabled": bool, "class_names": [...], "colors": {...} } }``
        """
        result = {}
        for task in TaskType:
            editor = self._editors[task.value]
            result[task.value] = {
                "enabled": editor.is_enabled,
                "class_names": editor.get_class_names(),
                "colors": editor.get_colors(),
            }
        return result

    # ── Global color pool ────────────────────────────────────────────
    def _get_global_color_pool(self) -> set:
        """Return the set of ALL hex colours used across ALL task editors.

        This is passed as a callback to each ClassEditor so it can
        avoid assigning duplicate colours without tight coupling.
        """
        pool: set = set()
        for editor in self._editors.values():
            for c in editor.get_colors().values():
                pool.add(c.upper())
        return pool
