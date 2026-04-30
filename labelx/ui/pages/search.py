"""
Search Page — advanced search and filter for labeled images.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import ImageStatus, TaskType
from labelx.ui.icons import Icons
from labelx.ui.theme import C, FONT_FAMILY


# ─── Status colour mapping ──────────────────────────────────────────────────
_STATUS_COLORS = {
    ImageStatus.UNLABELED.value: C.TEXT_MUTED,
    ImageStatus.LABELING.value:  C.STATUS_WARN,
    ImageStatus.COMPLETED.value: C.STATUS_OK,
}


class SearchPage(QWidget):
    """
    Search & label management page.

    Features:
      • Text search (filename)
      • Status filter
      • Class/task filter
      • Results table with sortable columns
      • Click row → open in workspace
    """

    image_open = pyqtSignal(str)   # filename to open in workspace

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._all_data: List[Dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 20)
        root.setSpacing(0)

        title = QLabel("Search & Manage")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Find images by filename, status, or class labels"
        )
        subtitle.setObjectName("PageSubtitle")
        root.addWidget(subtitle)
        root.addSpacing(20)

        # ── Filter bar ───────────────────────────────────────────────
        filter_frame = QFrame()
        filter_frame.setObjectName("CardFlat")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(16, 12, 16, 12)
        filter_layout.setSpacing(12)

        # Search input
        search_icon_lbl = QLabel()
        search_icon_lbl.setPixmap(Icons.search(18, C.TEXT_MUTED).pixmap(QSize(18, 18)))
        search_icon_lbl.setFixedSize(20, 20)
        filter_layout.addWidget(search_icon_lbl)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by filename...")
        self.search_input.setMinimumWidth(260)
        self.search_input.textChanged.connect(self._apply_filters)
        filter_layout.addWidget(self.search_input)

        # Status filter
        lbl_status = QLabel("Status:")
        lbl_status.setStyleSheet(f"color: {C.TEXT_DIM};")
        filter_layout.addWidget(lbl_status)

        self.status_combo = QComboBox()
        self.status_combo.addItem("All", "all")
        self.status_combo.addItem("Unlabeled", ImageStatus.UNLABELED.value)
        self.status_combo.addItem("Labeling",  ImageStatus.LABELING.value)
        self.status_combo.addItem("Completed", ImageStatus.COMPLETED.value)
        self.status_combo.currentIndexChanged.connect(self._apply_filters)
        filter_layout.addWidget(self.status_combo)

        # Task filter
        lbl_task = QLabel("Has Task:")
        lbl_task.setStyleSheet(f"color: {C.TEXT_DIM};")
        filter_layout.addWidget(lbl_task)

        self.task_combo = QComboBox()
        self.task_combo.addItem("Any", "all")
        for task in TaskType:
            self.task_combo.addItem(task.value.capitalize(), task.value)
        self.task_combo.currentIndexChanged.connect(self._apply_filters)
        filter_layout.addWidget(self.task_combo)

        # Class name filter
        lbl_class = QLabel("Class:")
        lbl_class.setStyleSheet(f"color: {C.TEXT_DIM};")
        filter_layout.addWidget(lbl_class)

        self.class_input = QLineEdit()
        self.class_input.setPlaceholderText("Class name...")
        self.class_input.setMaximumWidth(140)
        self.class_input.textChanged.connect(self._apply_filters)
        filter_layout.addWidget(self.class_input)

        filter_layout.addStretch()

        # Result count
        self.result_count = QLabel("0 results")
        self.result_count.setStyleSheet(
            f"color: {C.TEXT_DIM}; font-size: 12px;"
        )
        filter_layout.addWidget(self.result_count)

        root.addWidget(filter_frame)
        root.addSpacing(12)

        # ── Results table ────────────────────────────────────────────
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "Filename", "Status", "Detection", "Segmentation", "Pose"
        ])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in range(1, 5):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )

        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)

        # Styling
        self.table.setStyleSheet(f"""
            QTableWidget {{
                background: {C.BG_SURFACE};
                border: 1px solid {C.BORDER};
                border-radius: 8px;
                gridline-color: transparent;
            }}
            QTableWidget::item {{
                padding: 8px 12px;
                border-bottom: 1px solid {C.BORDER};
            }}
            QTableWidget::item:selected {{
                background: {C.BG_HOVER};
                color: {C.TEXT};
            }}
            QTableWidget::item:alternate {{
                background: {C.BG_ELEVATED};
            }}
            QHeaderView::section {{
                background: {C.BG_DARK};
                color: {C.TEXT_DIM};
                font-weight: 600;
                font-size: 11px;
                padding: 8px 12px;
                border: none;
                border-bottom: 2px solid {C.BORDER};
            }}
        """)

        self.table.cellDoubleClicked.connect(self._on_row_double_click)
        root.addWidget(self.table)

        # ── Bottom bar ───────────────────────────────────────────────
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 8, 0, 0)

        btn_open = QPushButton("  Open in Workspace")
        btn_open.setIcon(Icons.workspace(18, C.TEXT_ON_PRIMARY))
        btn_open.setIconSize(QSize(18, 18))
        btn_open.setObjectName("PrimaryBtn")
        btn_open.setMinimumHeight(38)
        btn_open.clicked.connect(self._open_selected)
        bottom.addWidget(btn_open)

        bottom.addStretch()
        root.addLayout(bottom)

    # ── Public API ───────────────────────────────────────────────────
    def load_data(self, image_data: List[Dict[str, Any]]) -> None:
        """
        Load image metadata for searching.

        Each entry: {"filename", "status", "labels": {task: label_file}}
        """
        self._all_data = list(image_data)
        self._apply_filters()

    # ── Filtering ────────────────────────────────────────────────────
    def _apply_filters(self) -> None:
        search_text = self.search_input.text().strip().lower()
        status_filter = self.status_combo.currentData()
        task_filter = self.task_combo.currentData()
        class_filter = self.class_input.text().strip().lower()

        filtered: List[Dict[str, Any]] = []

        for entry in self._all_data:
            # Text filter
            if search_text and search_text not in entry.get("filename", "").lower():
                continue
            # Status filter
            if status_filter != "all" and entry.get("status") != status_filter:
                continue
            # Task filter
            if task_filter != "all":
                labels = entry.get("labels", {})
                if task_filter not in labels:
                    continue
            # Class filter (reserved — would need label file parsing)
            # For now, pass through
            filtered.append(entry)

        self._populate_table(filtered)
        self.result_count.setText(
            f"{len(filtered)} / {len(self._all_data)} results"
        )

    def _populate_table(self, entries: List[Dict[str, Any]]) -> None:
        self.table.setRowCount(len(entries))

        for row, entry in enumerate(entries):
            fname = entry.get("filename", "")
            status = entry.get("status", ImageStatus.UNLABELED.value)
            labels = entry.get("labels", {})

            # Filename
            self.table.setItem(row, 0, QTableWidgetItem(fname))

            # Status (colored)
            status_item = QTableWidgetItem(status.capitalize())
            color = _STATUS_COLORS.get(status, C.TEXT_MUTED)
            status_item.setForeground(QColor(color))
            self.table.setItem(row, 1, status_item)

            # Task columns
            for col, task in enumerate(
                [TaskType.DETECTION, TaskType.SEGMENTATION, TaskType.POSE],
                start=2,
            ):
                has = task.value in labels
                indicator = "\u2714" if has else "\u2014"  # ✔ or —
                item = QTableWidgetItem(indicator)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if has:
                    item.setForeground(QColor(C.STATUS_OK))
                else:
                    item.setForeground(QColor(C.TEXT_MUTED))
                self.table.setItem(row, col, item)

        self.table.resizeRowsToContents()

    # ── Events ───────────────────────────────────────────────────────
    def _on_row_double_click(self, row: int, _col: int) -> None:
        item = self.table.item(row, 0)
        if item:
            self.image_open.emit(item.text())

    def _open_selected(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 0)
            if item:
                self.image_open.emit(item.text())
