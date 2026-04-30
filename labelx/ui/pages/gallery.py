"""
Gallery Page — grid of image thumbnails with search and filters.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import ImageStatus, Split
from labelx.ui.icons import Icons
from labelx.ui.theme import C, THUMB_SIZE, THUMB_SPACING
from labelx.ui.widgets.flow_layout import FlowLayout
from labelx.ui.widgets.thumbnail import ThumbnailCard


class GalleryPage(QWidget):
    """
    Image Gallery — browse imported images with thumbnails.

    Emits:
        image_selected(filename)   — single-click on a card.
        image_open(filename)       — double-click → open in workspace.
        import_requested()         — user clicked the Import button.
    """

    image_selected = pyqtSignal(str)
    image_open     = pyqtSignal(str)
    import_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards: Dict[str, ThumbnailCard] = {}
        self._all_data: List[Dict[str, Any]] = []   # full dataset for filtering
        self._images_dir: Optional[Path] = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 20)
        root.setSpacing(0)

        # ── Header ───────────────────────────────────────────────────
        title = QLabel("Gallery")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Browse, search, and filter your dataset images"
        )
        subtitle.setObjectName("PageSubtitle")
        root.addWidget(subtitle)
        root.addSpacing(16)

        # ── Toolbar: search + filters + import ───────────────────────
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        # Search
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by filename...")
        self.search_input.setMinimumWidth(220)
        self.search_input.textChanged.connect(self._apply_filters)
        toolbar.addWidget(self.search_input)

        # Status filter
        self.status_combo = QComboBox()
        self.status_combo.addItem("All Status", "all")
        self.status_combo.addItem("Unlabeled", ImageStatus.UNLABELED.value)
        self.status_combo.addItem("Labeling",  ImageStatus.LABELING.value)
        self.status_combo.addItem("Completed", ImageStatus.COMPLETED.value)
        self.status_combo.currentIndexChanged.connect(self._apply_filters)
        toolbar.addWidget(self.status_combo)

        # Split selector
        self.split_combo = QComboBox()
        self.split_combo.addItem("Train", Split.TRAIN.value)
        self.split_combo.addItem("Test",  Split.TEST.value)
        self.split_combo.addItem("Valid", Split.VALID.value)
        self.split_combo.currentIndexChanged.connect(
            lambda: self._on_split_changed()
        )
        toolbar.addWidget(self.split_combo)

        toolbar.addStretch()

        # Count label
        self.count_label = QLabel("0 images")
        self.count_label.setStyleSheet(
            f"color: {C.TEXT_DIM}; font-size: 12px;"
        )
        toolbar.addWidget(self.count_label)

        # Import button
        btn_import = QPushButton("  Import Images")
        btn_import.setIcon(Icons.import_img(18, C.TEXT_ON_PRIMARY))
        btn_import.setIconSize(QSize(18, 18))
        btn_import.setObjectName("PrimaryBtn")
        btn_import.setMinimumHeight(36)
        btn_import.clicked.connect(self.import_requested.emit)
        toolbar.addWidget(btn_import)

        root.addLayout(toolbar)
        root.addSpacing(12)

        # ── Gallery grid (scroll area + flow layout) ─────────────────
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.grid_container = QWidget()
        self.flow_layout = FlowLayout(self.grid_container, spacing=THUMB_SPACING)
        self.grid_container.setLayout(self.flow_layout)
        self.scroll_area.setWidget(self.grid_container)

        root.addWidget(self.scroll_area)

    # ── Public API ───────────────────────────────────────────────────
    def set_images_dir(self, path: Path) -> None:
        self._images_dir = path

    def load_images(
        self,
        image_data: List[Dict[str, Any]],
        images_dir: Optional[Path] = None,
    ) -> None:
        """
        Populate the gallery with image entries.

        Each entry in *image_data* is a dict:
            {"filename": str, "status": str, "label_count": int, "labels": [...]}
        """
        if images_dir:
            self._images_dir = images_dir

        self._all_data = list(image_data)
        self._apply_filters()

    def _on_split_changed(self) -> None:
        """Emit or handle split change — the main window should reload."""
        # The main window will listen and call load_images with new data
        pass

    @property
    def current_split(self) -> str:
        return self.split_combo.currentData()

    # ── Filtering ────────────────────────────────────────────────────
    def _apply_filters(self) -> None:
        search_text = self.search_input.text().strip().lower()
        status_filter = self.status_combo.currentData()

        filtered: List[Dict[str, Any]] = []
        for entry in self._all_data:
            # Status filter
            if status_filter != "all":
                if entry.get("status", "") != status_filter:
                    continue
            # Search filter
            if search_text:
                if search_text not in entry.get("filename", "").lower():
                    continue
            filtered.append(entry)

        self._render_grid(filtered)
        self.count_label.setText(
            f"{len(filtered)} / {len(self._all_data)} images"
        )

    def _render_grid(self, entries: List[Dict[str, Any]]) -> None:
        """Clear and re-populate the flow layout with thumbnail cards."""
        # Clear existing
        self._cards.clear()
        while self.flow_layout.count():
            item = self.flow_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        for entry in entries:
            fname = entry["filename"]
            img_path = (
                self._images_dir / fname
                if self._images_dir
                else None
            )
            # NOTE: entry["labels"] contains label FILE MAPPINGS
            # (e.g. {"detection": "file.txt"}), NOT drawable
            # annotations. Pass None — overlays will be drawn
            # only when actual annotation data is parsed.
            card = ThumbnailCard(
                filename=fname,
                image_path=img_path,
                status=entry.get("status", ImageStatus.UNLABELED.value),
                label_count=entry.get("label_count", 0),
                labels=None,
            )
            card.clicked.connect(self._on_card_click)
            card.double_clicked.connect(self.image_open.emit)
            self.flow_layout.addWidget(card)
            self._cards[fname] = card
        # Defer geometry update to next event-loop tick so the
        # scroll area has a valid (non-zero) size before FlowLayout
        # tries to arrange the cards.
        QTimer.singleShot(0, self._deferred_relayout)

    def _deferred_relayout(self) -> None:
        """Update geometry after the widget has been shown and sized."""
        self.grid_container.updateGeometry()
        self.grid_container.adjustSize()
        self.flow_layout.invalidate()
        self.scroll_area.viewport().update()

    def showEvent(self, event) -> None:
        """Re-trigger layout when the page becomes visible (tab switch)."""
        super().showEvent(event)
        QTimer.singleShot(0, self._deferred_relayout)

    def _on_card_click(self, filename: str) -> None:
        # Deselect all, select clicked
        for card in self._cards.values():
            card.selected = False
        if filename in self._cards:
            self._cards[filename].selected = True
        self.image_selected.emit(filename)
