"""
Icon Factory — QPainter-based icon rendering.

Provides crisp, resolution-independent icons without any external font
or SVG dependency.  Every icon is drawn programmatically via QPainter
onto a QPixmap, then wrapped in a QIcon.

Usage:
    from labelx.ui.icons import Icons
    button.setIcon(Icons.box(24, "#4ECDC4"))
"""
from __future__ import annotations

from functools import lru_cache

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)


def _pm(size: int) -> tuple[QPixmap, QPainter]:
    """Create a transparent pixmap + antialiased painter."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return pm, p


def _pen(color: str, width: float = 1.8) -> QPen:
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


# ─── Navigation icons ───────────────────────────────────────────────────────

def icon_dashboard(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """4-square grid icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    m = size * 0.18                 # margin
    g = size * 0.08                 # gap
    s = (size - 2 * m - g) / 2     # square side
    for r in range(2):
        for c in range(2):
            x = m + c * (s + g)
            y = m + r * (s + g)
            p.drawRoundedRect(QRectF(x, y, s, s), 2, 2)
    p.end()
    return QIcon(pm)


def icon_settings(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Gear / cog icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    cx, cy = size / 2, size / 2
    r_out = size * 0.38
    r_in = size * 0.22
    # Draw outer gear teeth as a polygon
    import math
    teeth = 8
    pts = []
    for i in range(teeth * 2):
        angle = math.pi * 2 * i / (teeth * 2) - math.pi / 2
        r = r_out if i % 2 == 0 else r_in * 1.15
        pts.append(QPointF(cx + r * math.cos(angle), cy + r * math.sin(angle)))
    poly = QPolygonF(pts)
    p.drawPolygon(poly)
    # Center circle
    p.drawEllipse(QPointF(cx, cy), r_in * 0.6, r_in * 0.6)
    p.end()
    return QIcon(pm)


def icon_gallery(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Image grid icon (landscape frame with mountain)."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    m = size * 0.15
    p.drawRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), 3, 3)
    # Mountain triangle
    base_y = size * 0.72
    p.drawLine(
        QPointF(size * 0.2, base_y),
        QPointF(size * 0.42, size * 0.38),
    )
    p.drawLine(
        QPointF(size * 0.42, size * 0.38),
        QPointF(size * 0.62, base_y),
    )
    # Small peak
    p.drawLine(
        QPointF(size * 0.52, base_y),
        QPointF(size * 0.68, size * 0.5),
    )
    p.drawLine(
        QPointF(size * 0.68, size * 0.5),
        QPointF(size * 0.82, base_y),
    )
    # Sun
    p.setBrush(QBrush(QColor(color)))
    p.drawEllipse(QPointF(size * 0.72, size * 0.32), size * 0.07, size * 0.07)
    p.end()
    return QIcon(pm)


def icon_workspace(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Pen / edit icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    # Pencil body
    p.drawLine(QPointF(size * 0.7, size * 0.15), QPointF(size * 0.2, size * 0.65))
    p.drawLine(QPointF(size * 0.2, size * 0.65), QPointF(size * 0.15, size * 0.85))
    p.drawLine(QPointF(size * 0.15, size * 0.85), QPointF(size * 0.35, size * 0.8))
    p.drawLine(QPointF(size * 0.35, size * 0.8), QPointF(size * 0.85, size * 0.3))
    # Tip
    p.drawLine(QPointF(size * 0.85, size * 0.3), QPointF(size * 0.7, size * 0.15))
    p.end()
    return QIcon(pm)


def icon_search(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Magnifying glass icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.8))
    cx, cy = size * 0.42, size * 0.42
    r = size * 0.24
    p.drawEllipse(QPointF(cx, cy), r, r)
    # Handle
    import math
    hx = cx + r * math.cos(math.pi / 4)
    hy = cy + r * math.sin(math.pi / 4)
    p.drawLine(QPointF(hx, hy), QPointF(size * 0.82, size * 0.82))
    p.end()
    return QIcon(pm)


# ─── Toolbar icons ──────────────────────────────────────────────────────────

def icon_cursor(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Mouse pointer / cursor icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.4))
    p.setBrush(QBrush(QColor(color)))
    pts = [
        QPointF(size * 0.25, size * 0.15),
        QPointF(size * 0.25, size * 0.75),
        QPointF(size * 0.42, size * 0.62),
        QPointF(size * 0.58, size * 0.82),
        QPointF(size * 0.66, size * 0.76),
        QPointF(size * 0.50, size * 0.56),
        QPointF(size * 0.65, size * 0.50),
    ]
    p.drawPolygon(QPolygonF(pts))
    p.end()
    return QIcon(pm)


def icon_box(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Bounding box icon — rectangle with corner handles."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    m = size * 0.2
    rect = QRectF(m, m, size - 2 * m, size - 2 * m)
    p.drawRect(rect)
    # Corner handles
    hs = size * 0.08
    p.setBrush(QBrush(QColor(color)))
    for x in [rect.left(), rect.right()]:
        for y in [rect.top(), rect.bottom()]:
            p.drawRect(QRectF(x - hs, y - hs, hs * 2, hs * 2))
    p.end()
    return QIcon(pm)


def icon_seg(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Segmentation / polygon icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    pts = [
        QPointF(size * 0.5, size * 0.12),
        QPointF(size * 0.85, size * 0.4),
        QPointF(size * 0.75, size * 0.82),
        QPointF(size * 0.3, size * 0.85),
        QPointF(size * 0.15, size * 0.5),
    ]
    p.drawPolygon(QPolygonF(pts))
    # Vertex dots
    p.setBrush(QBrush(QColor(color)))
    for pt in pts:
        p.drawEllipse(pt, size * 0.04, size * 0.04)
    p.end()
    return QIcon(pm)


def icon_pose(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Pose / stick figure icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    cx = size / 2
    # Head
    p.drawEllipse(QPointF(cx, size * 0.2), size * 0.09, size * 0.09)
    # Spine
    p.drawLine(QPointF(cx, size * 0.29), QPointF(cx, size * 0.58))
    # Arms
    p.drawLine(QPointF(cx, size * 0.38), QPointF(size * 0.22, size * 0.52))
    p.drawLine(QPointF(cx, size * 0.38), QPointF(size * 0.78, size * 0.52))
    # Legs
    p.drawLine(QPointF(cx, size * 0.58), QPointF(size * 0.28, size * 0.85))
    p.drawLine(QPointF(cx, size * 0.58), QPointF(size * 0.72, size * 0.85))
    # Joint dots
    p.setBrush(QBrush(QColor(color)))
    joints = [
        QPointF(cx, size * 0.38),
        QPointF(size * 0.22, size * 0.52),
        QPointF(size * 0.78, size * 0.52),
        QPointF(cx, size * 0.58),
        QPointF(size * 0.28, size * 0.85),
        QPointF(size * 0.72, size * 0.85),
    ]
    for j in joints:
        p.drawEllipse(j, size * 0.035, size * 0.035)
    p.end()
    return QIcon(pm)


# ─── Action icons ───────────────────────────────────────────────────────────

def icon_plus(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Plus / add icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 2.0))
    m = size * 0.25
    cx, cy = size / 2, size / 2
    p.drawLine(QPointF(cx, m), QPointF(cx, size - m))
    p.drawLine(QPointF(m, cy), QPointF(size - m, cy))
    p.end()
    return QIcon(pm)


def icon_folder(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Folder icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    m = size * 0.12
    # Folder body
    body = QRectF(m, size * 0.32, size - 2 * m, size * 0.52)
    p.drawRoundedRect(body, 2, 2)
    # Tab
    p.drawLine(QPointF(m, size * 0.32), QPointF(m, size * 0.25))
    p.drawLine(QPointF(m, size * 0.25), QPointF(size * 0.4, size * 0.25))
    p.drawLine(QPointF(size * 0.4, size * 0.25), QPointF(size * 0.48, size * 0.32))
    p.end()
    return QIcon(pm)


def icon_import(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Download / import icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.8))
    cx = size / 2
    # Arrow down
    p.drawLine(QPointF(cx, size * 0.15), QPointF(cx, size * 0.6))
    p.drawLine(QPointF(cx, size * 0.6), QPointF(size * 0.32, size * 0.45))
    p.drawLine(QPointF(cx, size * 0.6), QPointF(size * 0.68, size * 0.45))
    # Tray
    p.drawLine(QPointF(size * 0.18, size * 0.65), QPointF(size * 0.18, size * 0.82))
    p.drawLine(QPointF(size * 0.18, size * 0.82), QPointF(size * 0.82, size * 0.82))
    p.drawLine(QPointF(size * 0.82, size * 0.82), QPointF(size * 0.82, size * 0.65))
    p.end()
    return QIcon(pm)


def icon_arrow_left(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    pm, p = _pm(size)
    p.setPen(_pen(color, 2.0))
    cy = size / 2
    p.drawLine(QPointF(size * 0.7, cy), QPointF(size * 0.25, cy))
    p.drawLine(QPointF(size * 0.25, cy), QPointF(size * 0.45, size * 0.3))
    p.drawLine(QPointF(size * 0.25, cy), QPointF(size * 0.45, size * 0.7))
    p.end()
    return QIcon(pm)


def icon_arrow_right(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    pm, p = _pm(size)
    p.setPen(_pen(color, 2.0))
    cy = size / 2
    p.drawLine(QPointF(size * 0.3, cy), QPointF(size * 0.75, cy))
    p.drawLine(QPointF(size * 0.75, cy), QPointF(size * 0.55, size * 0.3))
    p.drawLine(QPointF(size * 0.75, cy), QPointF(size * 0.55, size * 0.7))
    p.end()
    return QIcon(pm)


def icon_save(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Floppy disk / save icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    m = size * 0.15
    p.drawRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), 2, 2)
    # Top slot
    p.drawRect(QRectF(size * 0.32, m, size * 0.36, size * 0.22))
    # Bottom label area
    p.drawRect(QRectF(size * 0.25, size * 0.55, size * 0.5, size * 0.25))
    p.end()
    return QIcon(pm)


def icon_eye(size: int = 20, color: str = "#e4e6ef") -> QIcon:
    """Eye / visibility icon."""
    pm, p = _pm(size)
    p.setPen(_pen(color, 1.6))
    cx, cy = size / 2, size / 2
    # Eye outline (two arcs)
    path = QPainterPath()
    path.moveTo(size * 0.1, cy)
    path.cubicTo(
        QPointF(size * 0.3, size * 0.2),
        QPointF(size * 0.7, size * 0.2),
        QPointF(size * 0.9, cy),
    )
    path.cubicTo(
        QPointF(size * 0.7, size * 0.8),
        QPointF(size * 0.3, size * 0.8),
        QPointF(size * 0.1, cy),
    )
    p.drawPath(path)
    # Iris
    p.drawEllipse(QPointF(cx, cy), size * 0.12, size * 0.12)
    p.setBrush(QBrush(QColor(color)))
    p.drawEllipse(QPointF(cx, cy), size * 0.06, size * 0.06)
    p.end()
    return QIcon(pm)


# ─── Convenience container ──────────────────────────────────────────────────
class Icons:
    """Static container for all icon factories."""
    dashboard   = staticmethod(icon_dashboard)
    settings    = staticmethod(icon_settings)
    gallery     = staticmethod(icon_gallery)
    workspace   = staticmethod(icon_workspace)
    search      = staticmethod(icon_search)
    cursor      = staticmethod(icon_cursor)
    box         = staticmethod(icon_box)
    seg         = staticmethod(icon_seg)
    pose        = staticmethod(icon_pose)
    plus        = staticmethod(icon_plus)
    folder      = staticmethod(icon_folder)
    import_img  = staticmethod(icon_import)
    arrow_left  = staticmethod(icon_arrow_left)
    arrow_right = staticmethod(icon_arrow_right)
    save        = staticmethod(icon_save)
    eye         = staticmethod(icon_eye)
