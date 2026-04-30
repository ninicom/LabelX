"""
LabelingCanvas — QGraphicsView-based interactive canvas.

Features:
  - Zoom at cursor (Ctrl+Scroll), Pan (middle-drag or Space+drag)
  - Coordinate mapping: screen <-> image space
  - Drawing tools: BBox (click-drag), Polygon (click vertices), Pose (click keypoints)
  - Visual feedback: dashed preview, solid completed, handle nodes
  - Fit-Vertical default scaling
  - Toggle label visibility (opacity=0 but still interactive)
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QPointF, QRectF, QSizeF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QWidget,
)

from labelx.core.annotations import (
    Annotation,
    AnnotationStore,
    BBox,
    KeypointSet,
    Polygon,
)
from labelx.core.constants import TaskType
from labelx.ui.theme import C

# ─── Constants ───────────────────────────────────────────────────────────────
_HANDLE_RADIUS = 4        # handle node radius (pixels, screen space)
_CLICK_TOLERANCE = 6      # px tolerance for edge/vertex hit-testing
_LABEL_BORDER_W = 2.5     # annotation border width
_LABEL_FILL_ALPHA = 75    # 0-255, ~0.3 opacity
_PREVIEW_DASH = [6, 4]    # dash pattern while drawing
_ZOOM_FACTOR = 1.15       # per scroll-tick
_MIN_ZOOM = 0.05
_MAX_ZOOM = 20.0


class LabelingCanvas(QGraphicsView):
    """Interactive labeling canvas with zoom/pan and multi-tool drawing."""

    # Signals
    annotation_created = pyqtSignal(object)   # Annotation
    annotation_completed = pyqtSignal(object, object)  # Annotation, QPoint(screen pos)
    annotation_selected = pyqtSignal(object)  # Annotation or None
    annotation_deleted = pyqtSignal(int)      # uid
    cursor_pos_changed = pyqtSignal(float, float)  # image x, y
    repeat_last_requested = pyqtSignal()      # N key pressed

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        # Scene
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)

        # Rendering
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(
            QGraphicsView.ViewportUpdateMode.FullViewportUpdate
        )
        self.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse
        )
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setStyleSheet(f"background: {C.BG_DARK}; border: none;")

        # Image
        self._pixmap_item: Optional[QGraphicsPixmapItem] = None
        self._image_size: Tuple[int, int] = (0, 0)

        # Annotations
        self.store = AnnotationStore()
        self._graphics: Dict[int, list] = {}  # uid -> list of QGraphicsItems

        # Tool state
        self._tool = "cursor"          # cursor | box | seg | pose
        self._drawing = False
        self._draw_start: Optional[QPointF] = None
        self._current_ann: Optional[Annotation] = None
        self._preview_items: list = []
        self._selected_uid: Optional[int] = None

        # Pan state
        self._panning = False
        self._pan_start = QPointF()
        self._space_held = False

        # Labels visibility
        self._labels_visible = True

        # Current class info (set by workspace page)
        self._class_name = ""
        self._class_color = "#FF6B6B"

    # ═══════════════════════════════════════════════════════════════════
    #  Public API
    # ═══════════════════════════════════════════════════════════════════

    def load_image(self, path: Path) -> None:
        """Load an image and fit it vertically."""
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return
        self._scene.clear()
        self._graphics.clear()
        self._preview_items.clear()
        self.store.clear()

        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._pixmap_item.setZValue(-1000)
        self._image_size = (pixmap.width(), pixmap.height())
        self._scene.setSceneRect(QRectF(0, 0, pixmap.width(), pixmap.height()))

        self.fit_vertical()

    def fit_vertical(self) -> None:
        """Scale to fit image height in viewport."""
        if not self._pixmap_item:
            return
        vp = self.viewport().size()
        if vp.height() < 10:
            return
        img_w, img_h = self._image_size
        scale = (vp.height() - 16) / max(img_h, 1)
        self.resetTransform()
        self.scale(scale, scale)
        self.centerOn(self._pixmap_item)

    def set_tool(self, tool: str) -> None:
        """Switch active drawing tool."""
        self._cancel_drawing()
        self._tool = tool
        if tool == "cursor":
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def set_class(self, name: str, color: str) -> None:
        """Set the current class name and color for new annotations."""
        self._class_name = name
        self._class_color = color

    def set_labels_visible(self, visible: bool) -> None:
        """Toggle annotation visibility."""
        self._labels_visible = visible
        for uid, items in self._graphics.items():
            for item in items:
                item.setOpacity(1.0 if visible else 0.0)

    def clear_annotations(self) -> None:
        """Remove all annotations and their graphics."""
        for uid in list(self._graphics.keys()):
            self._remove_graphics(uid)
        self.store.clear()
        self._selected_uid = None

    def load_annotations(self, annotations: List[Annotation]) -> None:
        """Load a list of annotations and render them."""
        self.clear_annotations()
        for ann in annotations:
            self.store.add(ann)
            self._render_annotation(ann)

    # ═══════════════════════════════════════════════════════════════════
    #  Coordinate Mapping
    # ═══════════════════════════════════════════════════════════════════

    def _screen_to_image(self, screen_pos) -> QPointF:
        """Convert view/screen position to image coordinates."""
        return self.mapToScene(screen_pos.toPoint() if hasattr(screen_pos, 'toPoint') else screen_pos)

    def _image_to_screen(self, scene_pos: QPointF):
        """Convert image/scene position to view coordinates."""
        return self.mapFromScene(scene_pos)

    # ═══════════════════════════════════════════════════════════════════
    #  Mouse Events — Zoom / Pan
    # ═══════════════════════════════════════════════════════════════════

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Zoom at cursor position."""
        delta = event.angleDelta().y()
        if delta > 0:
            factor = _ZOOM_FACTOR
        elif delta < 0:
            factor = 1.0 / _ZOOM_FACTOR
        else:
            return
        current = self.transform().m11()
        if current * factor < _MIN_ZOOM or current * factor > _MAX_ZOOM:
            return
        self.scale(factor, factor)

    def keyPressEvent(self, event) -> None:
        mods = event.modifiers()
        key = event.key()
        if key == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif key == Qt.Key.Key_Backspace:
            self._handle_backspace()
        elif key == Qt.Key.Key_Z and mods & Qt.KeyboardModifier.ControlModifier:
            self._handle_backspace()  # Ctrl+Z = undo last point
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._handle_enter()
        elif key == Qt.Key.Key_Delete:
            self._delete_selected()
        elif key == Qt.Key.Key_Escape:
            self._cancel_drawing()
        elif key == Qt.Key.Key_N:
            self.repeat_last_requested.emit()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = False
            self.setCursor(
                Qt.CursorShape.ArrowCursor if self._tool == "cursor"
                else Qt.CursorShape.CrossCursor
            )
        else:
            super().keyReleaseEvent(event)

    # ═══════════════════════════════════════════════════════════════════
    #  Mouse Events — Drawing & Selection
    # ═══════════════════════════════════════════════════════════════════

    def mousePressEvent(self, event) -> None:
        # Pan with middle button or space+left
        if event.button() == Qt.MouseButton.MiddleButton or (
            self._space_held and event.button() == Qt.MouseButton.LeftButton
        ):
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)

        img_pos = self._screen_to_image(event.position())
        if not self._is_in_image(img_pos):
            return

        if self._tool == "cursor":
            self._handle_select(img_pos)
        elif self._tool == "box":
            self._start_bbox(img_pos)
        elif self._tool == "seg":
            self._add_polygon_point(img_pos)
        elif self._tool == "pose":
            self._add_keypoint(img_pos)

    def mouseMoveEvent(self, event) -> None:
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            hs = self.horizontalScrollBar()
            vs = self.verticalScrollBar()
            hs.setValue(int(hs.value() - delta.x()))
            vs.setValue(int(vs.value() - delta.y()))
            return

        img_pos = self._screen_to_image(event.position())
        if self._image_size[0] > 0:
            self.cursor_pos_changed.emit(img_pos.x(), img_pos.y())

        if self._drawing:
            if self._tool == "box":
                self._update_bbox_preview(img_pos)
            elif self._tool == "seg":
                self._update_polygon_preview(img_pos)

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._panning:
            self._panning = False
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self._space_held
                else (Qt.CursorShape.ArrowCursor if self._tool == "cursor"
                      else Qt.CursorShape.CrossCursor)
            )
            return

        if event.button() == Qt.MouseButton.LeftButton and self._drawing:
            if self._tool == "box":
                self._finish_bbox(self._screen_to_image(event.position()))

        super().mouseReleaseEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)

    # ═══════════════════════════════════════════════════════════════════
    #  BBox Drawing
    # ═══════════════════════════════════════════════════════════════════

    def _start_bbox(self, pos: QPointF) -> None:
        self._drawing = True
        self._draw_start = pos
        self._clear_preview()

    def _update_bbox_preview(self, pos: QPointF) -> None:
        self._clear_preview()
        if not self._draw_start:
            return
        rect = self._make_rect(self._draw_start, pos)
        color = QColor(self._class_color)

        pen = QPen(color, _LABEL_BORDER_W / self.transform().m11())
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setDashPattern(_PREVIEW_DASH)

        fill = QColor(color)
        fill.setAlpha(_LABEL_FILL_ALPHA)

        item = self._scene.addRect(rect, pen, QBrush(fill))
        item.setZValue(9000)
        self._preview_items.append(item)

    def _finish_bbox(self, pos: QPointF) -> None:
        self._drawing = False
        self._clear_preview()
        if not self._draw_start:
            return
        rect = self._make_rect(self._draw_start, pos)
        if rect.width() < 3 or rect.height() < 3:
            return  # too small

        ann = Annotation(
            task=TaskType.DETECTION,
            class_name=self._class_name,
            color=self._class_color,
            bbox=BBox(rect.x(), rect.y(), rect.width(), rect.height()),
            completed=True,
        )
        self.store.add(ann)
        self._render_annotation(ann)
        self.annotation_created.emit(ann)
        # Emit screen position for label selector popup
        screen_pt = self.mapToGlobal(self._image_to_screen(
            QPointF(rect.x() + rect.width(), rect.y())
        ))
        self.annotation_completed.emit(ann, screen_pt)
        self._draw_start = None

    # ═══════════════════════════════════════════════════════════════════
    #  Polygon Drawing
    # ═══════════════════════════════════════════════════════════════════

    def _add_polygon_point(self, pos: QPointF) -> None:
        if not self._drawing:
            # Start new polygon
            self._drawing = True
            poly = Polygon()
            self._current_ann = Annotation(
                task=TaskType.SEGMENTATION,
                class_name=self._class_name,
                color=self._class_color,
                polygon=poly,
                completed=False,
            )

        poly = self._current_ann.polygon

        # Check if clicking near first point to close
        if len(poly.points) >= 3:
            dx = pos.x() - poly.points[0][0]
            dy = pos.y() - poly.points[0][1]
            close_dist = 10.0 / max(self.transform().m11(), 0.01)
            if math.sqrt(dx * dx + dy * dy) < close_dist:
                self._finish_polygon()
                return

        poly.add_point(pos.x(), pos.y())
        self._update_polygon_preview(pos)

    def _update_polygon_preview(self, cursor: QPointF) -> None:
        self._clear_preview()
        if not self._current_ann or not self._current_ann.polygon:
            return
        pts = self._current_ann.polygon.points
        if not pts:
            return

        color = QColor(self._class_color)
        pen = QPen(color, _LABEL_BORDER_W / max(self.transform().m11(), 0.01))
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setDashPattern(_PREVIEW_DASH)

        # Draw placed segments
        for i in range(len(pts) - 1):
            line = self._scene.addLine(
                pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], pen
            )
            line.setZValue(9000)
            self._preview_items.append(line)

        # Rubber-band line to cursor
        rub_pen = QPen(color, _LABEL_BORDER_W / max(self.transform().m11(), 0.01))
        rub_pen.setStyle(Qt.PenStyle.DotLine)
        line = self._scene.addLine(
            pts[-1][0], pts[-1][1], cursor.x(), cursor.y(), rub_pen
        )
        line.setZValue(9000)
        self._preview_items.append(line)

        # Vertex dots
        r = _HANDLE_RADIUS / max(self.transform().m11(), 0.01)
        for i, (px, py) in enumerate(pts):
            dot_color = QColor("#FFFFFF") if i == 0 else color
            dot = self._scene.addEllipse(
                px - r, py - r, r * 2, r * 2,
                QPen(Qt.PenStyle.NoPen), QBrush(dot_color),
            )
            dot.setZValue(9001)
            self._preview_items.append(dot)

    def _finish_polygon(self) -> None:
        self._drawing = False
        self._clear_preview()
        if not self._current_ann:
            return
        ann = self._current_ann
        ann.completed = True
        self._current_ann = None
        self.store.add(ann)
        self._render_annotation(ann)
        self.annotation_created.emit(ann)
        # Popup position at first vertex
        pts = ann.polygon.points
        if pts:
            screen_pt = self.mapToGlobal(self._image_to_screen(
                QPointF(pts[0][0], pts[0][1])
            ))
            self.annotation_completed.emit(ann, screen_pt)

    # ═══════════════════════════════════════════════════════════════════
    #  Pose Keypoint Drawing
    # ═══════════════════════════════════════════════════════════════════

    def _add_keypoint(self, pos: QPointF) -> None:
        if not self._drawing:
            self._drawing = True
            self._current_ann = Annotation(
                task=TaskType.POSE,
                class_name=self._class_name,
                color=self._class_color,
                keypoints=KeypointSet.from_names(
                    self._keypoint_names or ["point"]
                ),
                completed=False,
            )

        kps = self._current_ann.keypoints
        next_name = kps.next_unset()
        if next_name is None:
            self._finish_pose()
            return

        kps.set_point(next_name, pos.x(), pos.y())
        self._render_pose_preview()

        # Auto-complete if all keypoints placed
        if kps.next_unset() is None:
            self._finish_pose()

    def _render_pose_preview(self) -> None:
        self._clear_preview()
        if not self._current_ann or not self._current_ann.keypoints:
            return
        kps = self._current_ann.keypoints
        color = QColor(self._class_color)
        r = _HANDLE_RADIUS * 1.5 / max(self.transform().m11(), 0.01)
        font_size = max(8, int(10 / max(self.transform().m11(), 0.01)))

        for name in kps.names:
            pt = kps.points.get(name)
            if pt is None:
                continue
            px, py = pt
            dot = self._scene.addEllipse(
                px - r, py - r, r * 2, r * 2,
                QPen(QColor("#FFFFFF"), 1), QBrush(color),
            )
            dot.setZValue(9001)
            self._preview_items.append(dot)

            txt = self._scene.addSimpleText(name)
            txt.setPos(px + r + 2, py - r)
            txt.setBrush(QBrush(QColor("#FFFFFF")))
            txt.setZValue(9002)
            self._preview_items.append(txt)

    def _finish_pose(self) -> None:
        self._drawing = False
        self._clear_preview()
        if not self._current_ann:
            return
        ann = self._current_ann
        ann.completed = True
        self._current_ann = None
        self.store.add(ann)
        self._render_annotation(ann)
        self.annotation_created.emit(ann)
        # Popup near first placed keypoint
        for name in ann.keypoints.names:
            pt = ann.keypoints.points.get(name)
            if pt:
                screen_pt = self.mapToGlobal(self._image_to_screen(
                    QPointF(pt[0], pt[1])
                ))
                self.annotation_completed.emit(ann, screen_pt)
                break

    # ═══════════════════════════════════════════════════════════════════
    #  Selection & Editing
    # ═══════════════════════════════════════════════════════════════════

    def _handle_select(self, pos: QPointF) -> None:
        """Select annotation under cursor (tolerance-aware)."""
        best_uid = None
        best_dist = float("inf")
        tol = _CLICK_TOLERANCE / max(self.transform().m11(), 0.01)

        for ann in self.store.all():
            if not ann.completed:
                continue
            if ann.task == TaskType.DETECTION and ann.bbox:
                if ann.bbox.contains(pos.x(), pos.y()):
                    area = ann.bbox.w * ann.bbox.h
                    if area < best_dist:
                        best_dist = area
                        best_uid = ann.uid
            elif ann.task == TaskType.SEGMENTATION and ann.polygon:
                if ann.polygon.contains(pos.x(), pos.y()):
                    best_uid = ann.uid
                    best_dist = 0

        self._highlight(best_uid)
        sel = self.store.get(best_uid) if best_uid else None
        self.annotation_selected.emit(sel)

    def _highlight(self, uid: Optional[int]) -> None:
        """Highlight selected annotation, dim others."""
        self._selected_uid = uid
        for ann_uid, items in self._graphics.items():
            for item in items:
                if ann_uid == uid:
                    item.setOpacity(1.0)
                    item.setZValue(8000)
                else:
                    item.setOpacity(0.6 if self._labels_visible else 0.0)
                    item.setZValue(100)

    def _delete_selected(self) -> None:
        if self._selected_uid is None:
            return
        uid = self._selected_uid
        self._remove_graphics(uid)
        self.store.remove(uid)
        self.annotation_deleted.emit(uid)
        self._selected_uid = None

    def select_annotation(self, uid: int) -> None:
        """Programmatically select an annotation (bidirectional sync)."""
        self._highlight(uid)
        ann = self.store.get(uid)
        if ann:
            # Scroll canvas to center on the annotation
            if ann.bbox:
                cx, cy = ann.bbox.center
                self.centerOn(QPointF(cx, cy))
            elif ann.polygon and ann.polygon.points:
                px, py = ann.polygon.points[0]
                self.centerOn(QPointF(px, py))

    def update_annotation_class(self, uid: int, name: str, color: str) -> None:
        """Update class name and color for an existing annotation."""
        ann = self.store.get(uid)
        if not ann:
            return
        ann.class_name = name
        ann.color = color
        # Re-render
        self._remove_graphics(uid)
        self._render_annotation(ann)

    # ═══════════════════════════════════════════════════════════════════
    #  Keyboard Handlers
    # ═══════════════════════════════════════════════════════════════════

    def _handle_backspace(self) -> None:
        if self._drawing and self._tool == "seg" and self._current_ann:
            self._current_ann.polygon.remove_last()
            if not self._current_ann.polygon.points:
                self._cancel_drawing()
            else:
                self._update_polygon_preview(QPointF(0, 0))

    def _handle_enter(self) -> None:
        if self._drawing and self._tool == "seg":
            if self._current_ann and len(self._current_ann.polygon.points) >= 3:
                self._finish_polygon()

    def _cancel_drawing(self) -> None:
        self._drawing = False
        self._draw_start = None
        self._current_ann = None
        self._clear_preview()

    # ═══════════════════════════════════════════════════════════════════
    #  Rendering Completed Annotations
    # ═══════════════════════════════════════════════════════════════════

    def _render_annotation(self, ann: Annotation) -> None:
        items = []
        color = QColor(ann.color)
        pen = QPen(color, _LABEL_BORDER_W / max(self.transform().m11(), 0.01))
        fill = QColor(color)
        fill.setAlpha(_LABEL_FILL_ALPHA)

        if ann.task == TaskType.DETECTION and ann.bbox:
            b = ann.bbox
            rect_item = self._scene.addRect(
                QRectF(b.x, b.y, b.w, b.h), pen, QBrush(fill)
            )
            rect_item.setZValue(100)
            items.append(rect_item)

            # Label tag
            tag = self._scene.addSimpleText(ann.class_name)
            tag.setPos(b.x, b.y - 14 / max(self.transform().m11(), 0.01))
            tag.setBrush(QBrush(color))
            tag.setZValue(101)
            items.append(tag)

        elif ann.task == TaskType.SEGMENTATION and ann.polygon:
            pts = ann.polygon.points
            if len(pts) >= 3:
                qpoly = QPolygonF([QPointF(x, y) for x, y in pts])
                poly_item = self._scene.addPolygon(qpoly, pen, QBrush(fill))
                poly_item.setZValue(100)
                items.append(poly_item)

                tag = self._scene.addSimpleText(ann.class_name)
                tag.setPos(pts[0][0], pts[0][1] - 14 / max(self.transform().m11(), 0.01))
                tag.setBrush(QBrush(color))
                tag.setZValue(101)
                items.append(tag)

        elif ann.task == TaskType.POSE and ann.keypoints:
            r = _HANDLE_RADIUS * 1.5 / max(self.transform().m11(), 0.01)
            for name in ann.keypoints.names:
                pt = ann.keypoints.points.get(name)
                if pt is None:
                    continue
                px, py = pt
                dot = self._scene.addEllipse(
                    px - r, py - r, r * 2, r * 2,
                    QPen(QColor("#FFFFFF"), 1), QBrush(color),
                )
                dot.setZValue(100)
                items.append(dot)

                txt = self._scene.addSimpleText(name)
                txt.setPos(px + r + 2, py - r)
                txt.setBrush(QBrush(QColor("#FFFFFF")))
                txt.setZValue(101)
                items.append(txt)

        if not self._labels_visible:
            for item in items:
                item.setOpacity(0.0)

        self._graphics[ann.uid] = items

    # ═══════════════════════════════════════════════════════════════════
    #  Helpers
    # ═══════════════════════════════════════════════════════════════════

    def _clear_preview(self) -> None:
        for item in self._preview_items:
            self._scene.removeItem(item)
        self._preview_items.clear()

    def _remove_graphics(self, uid: int) -> None:
        for item in self._graphics.pop(uid, []):
            self._scene.removeItem(item)

    def _is_in_image(self, pos: QPointF) -> bool:
        w, h = self._image_size
        return 0 <= pos.x() <= w and 0 <= pos.y() <= h

    @staticmethod
    def _make_rect(p1: QPointF, p2: QPointF) -> QRectF:
        x = min(p1.x(), p2.x())
        y = min(p1.y(), p2.y())
        w = abs(p2.x() - p1.x())
        h = abs(p2.y() - p1.y())
        return QRectF(x, y, w, h)

    # Keypoint names (set by workspace page based on config)
    _keypoint_names: Optional[List[str]] = None

    def set_keypoint_names(self, names: List[str]) -> None:
        self._keypoint_names = names
