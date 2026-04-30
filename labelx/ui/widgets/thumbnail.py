"""
ThumbnailCard — a single image preview card for the gallery grid.

Shows the compressed thumbnail, a status badge, the filename,
and the number of labels.  Emits ``clicked(filename)`` on click
and ``double_clicked(filename)`` on double-click (open in workspace).
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image as PILImage
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from labelx.core.constants import ImageStatus
from labelx.core.thumbnail_gen import ThumbnailGenerator
from labelx.ui.theme import C, THUMB_SIZE

# Shared thumbnail generator
_thumb_gen = ThumbnailGenerator(max_size=(THUMB_SIZE, THUMB_SIZE))


def pil_to_qpixmap(pil_image: PILImage.Image) -> QPixmap:
    """Convert a PIL Image (RGB) → QPixmap."""
    img = pil_image.convert("RGBA")
    data = img.tobytes("raw", "RGBA")
    qimg = QImage(data, img.width, img.height, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg)


# ─── Status → visual mapping ────────────────────────────────────────────────
_STATUS_COLORS = {
    ImageStatus.UNLABELED.value: C.TEXT_MUTED,
    ImageStatus.LABELING.value:  C.STATUS_WARN,
    ImageStatus.COMPLETED.value: C.STATUS_OK,
}
_STATUS_LABELS = {
    ImageStatus.UNLABELED.value: "Unlabeled",
    ImageStatus.LABELING.value:  "Labeling",
    ImageStatus.COMPLETED.value: "Completed",
}


class ThumbnailCard(QFrame):
    """
    A card that displays:
    - Compressed image preview (with optional label overlays)
    - Status badge (colour-coded dot)
    - Filename
    - Label count
    """

    clicked = pyqtSignal(str)            # filename
    double_clicked = pyqtSignal(str)     # filename

    def __init__(
        self,
        filename: str,
        image_path: Optional[Path] = None,
        status: str = ImageStatus.UNLABELED.value,
        label_count: int = 0,
        labels: Optional[List[Dict[str, Any]]] = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.filename = filename
        self._selected = False
        self.setObjectName("Card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(THUMB_SIZE + 16, THUMB_SIZE + 60)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # ── Image preview ────────────────────────────────────────────
        self.preview_label = QLabel()
        self.preview_label.setFixedSize(THUMB_SIZE, THUMB_SIZE)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet(
            f"background: {C.BG_DARK}; border-radius: 6px;"
        )
        layout.addWidget(self.preview_label, alignment=Qt.AlignmentFlag.AlignCenter)

        # Generate the thumbnail
        if image_path and Path(image_path).exists():
            pil_img = _thumb_gen.generate(image_path, labels=labels)
            pixmap = pil_to_qpixmap(pil_img)
            self.preview_label.setPixmap(
                pixmap.scaled(
                    THUMB_SIZE,
                    THUMB_SIZE,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            self.preview_label.setText("No Preview")
            self.preview_label.setStyleSheet(
                f"background: {C.BG_DARK}; border-radius: 6px; "
                f"color: {C.TEXT_MUTED}; font-size: 11px;"
            )

        # ── Info row ─────────────────────────────────────────────────
        info_row = QHBoxLayout()
        info_row.setContentsMargins(0, 0, 0, 0)
        info_row.setSpacing(6)

        # Status dot
        dot = QLabel("\u25CF")  # ●
        dot_color = _STATUS_COLORS.get(status, C.TEXT_MUTED)
        dot.setStyleSheet(f"color: {dot_color}; font-size: 10px;")
        dot.setToolTip(_STATUS_LABELS.get(status, status))
        dot.setFixedWidth(14)
        info_row.addWidget(dot)

        # Filename (truncated)
        display_name = filename
        if len(display_name) > 18:
            display_name = display_name[:15] + "..."
        name_label = QLabel(display_name)
        name_label.setStyleSheet(f"color: {C.TEXT_DIM}; font-size: 11px;")
        name_label.setToolTip(filename)
        info_row.addWidget(name_label)
        info_row.addStretch()

        # Label count badge
        if label_count > 0:
            badge = QLabel(f"{label_count}")
            badge.setFixedSize(20, 16)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(
                f"background: {C.PRIMARY}; color: {C.TEXT_ON_PRIMARY}; "
                f"font-size: 9px; font-weight: 700; border-radius: 3px;"
            )
            info_row.addWidget(badge)

        layout.addLayout(info_row)

    # ── Selection ────────────────────────────────────────────────────
    @property
    def selected(self) -> bool:
        return self._selected

    @selected.setter
    def selected(self, val: bool) -> None:
        self._selected = val
        if val:
            self.setStyleSheet(
                f"ThumbnailCard {{ background: {C.BG_SURFACE}; "
                f"border: 2px solid {C.PRIMARY}; "
                f"border-radius: 10px; }}"
            )
        else:
            self.setStyleSheet("")

    # ── Events ───────────────────────────────────────────────────────
    def mousePressEvent(self, event):
        self.clicked.emit(self.filename)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit(self.filename)
        super().mouseDoubleClickEvent(event)

    def enterEvent(self, event):
        if not self._selected:
            self.setStyleSheet(
                f"ThumbnailCard {{ background: {C.BG_HOVER}; "
                f"border: 1px solid {C.BORDER_FOCUS}; "
                f"border-radius: 10px; }}"
            )
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._selected:
            self.setStyleSheet("")
        super().leaveEvent(event)
