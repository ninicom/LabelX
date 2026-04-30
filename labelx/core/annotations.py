"""
Annotation data model for multi-task labeling.

All coordinates are stored in **original image space** (pixels)
regardless of the current zoom/pan state of the canvas.

Each annotation has:
  - A unique ``uid`` (auto-incremented)
  - A ``task`` type (detection, segmentation, pose)
  - A ``class_name`` and ``color``
  - Task-specific geometry (bbox, polygon vertices, keypoints)
  - A ``completed`` flag (False while still being drawn)
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from labelx.core.constants import TaskType

# Global auto-increment counter for annotation UIDs
_uid_counter = itertools.count(1)


def _next_uid() -> int:
    return next(_uid_counter)


# ─── Geometry primitives ─────────────────────────────────────────────────────

@dataclass
class BBox:
    """Axis-aligned bounding box in image coordinates."""
    x: float          # top-left x
    y: float          # top-left y
    w: float          # width
    h: float          # height

    @property
    def rect(self) -> Tuple[float, float, float, float]:
        return (self.x, self.y, self.w, self.h)

    @property
    def center(self) -> Tuple[float, float]:
        return (self.x + self.w / 2, self.y + self.h / 2)

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    def corners(self) -> List[Tuple[float, float]]:
        """Return [TL, TR, BR, BL]."""
        return [
            (self.x, self.y),
            (self.x + self.w, self.y),
            (self.x + self.w, self.y + self.h),
            (self.x, self.y + self.h),
        ]


@dataclass
class Polygon:
    """Closed polygon in image coordinates."""
    points: List[Tuple[float, float]] = field(default_factory=list)

    def add_point(self, x: float, y: float) -> None:
        self.points.append((x, y))

    def remove_last(self) -> None:
        if self.points:
            self.points.pop()

    def is_closed(self) -> bool:
        """True if there are ≥3 points and the last is near the first."""
        if len(self.points) < 3:
            return False
        dx = self.points[-1][0] - self.points[0][0]
        dy = self.points[-1][1] - self.points[0][1]
        return (dx * dx + dy * dy) < 100  # 10px tolerance

    def contains(self, px: float, py: float) -> bool:
        """Ray-casting point-in-polygon test."""
        n = len(self.points)
        if n < 3:
            return False
        inside = False
        j = n - 1
        for i in range(n):
            xi, yi = self.points[i]
            xj, yj = self.points[j]
            if ((yi > py) != (yj > py)) and (
                px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi
            ):
                inside = not inside
            j = i
        return inside


@dataclass
class KeypointSet:
    """Ordered list of named keypoints in image coordinates."""
    names: List[str] = field(default_factory=list)
    points: Dict[str, Optional[Tuple[float, float]]] = field(
        default_factory=dict,
    )

    @classmethod
    def from_names(cls, names: List[str]) -> "KeypointSet":
        return cls(
            names=list(names),
            points={n: None for n in names},
        )

    def set_point(self, name: str, x: float, y: float) -> None:
        self.points[name] = (x, y)

    def next_unset(self) -> Optional[str]:
        """Return the name of the next keypoint that has not been placed."""
        for n in self.names:
            if self.points.get(n) is None:
                return n
        return None

    @property
    def placed_count(self) -> int:
        return sum(1 for v in self.points.values() if v is not None)


# ─── Annotation ──────────────────────────────────────────────────────────────

@dataclass
class Annotation:
    """A single label annotation on an image.

    Attributes:
        uid:         Unique ID.
        task:        Which labeling task (detection, segmentation, pose).
        class_name:  The class label.
        color:       Hex colour string for rendering.
        bbox:        Bounding box geometry (detection).
        polygon:     Polygon geometry (segmentation).
        keypoints:   Keypoint set (pose).
        completed:   True once the user has finished drawing.
        visible:     Whether to render this annotation.
    """
    uid: int = field(default_factory=_next_uid)
    task: TaskType = TaskType.DETECTION
    class_name: str = ""
    color: str = "#FF6B6B"

    # Geometry (only one will be populated based on task)
    bbox: Optional[BBox] = None
    polygon: Optional[Polygon] = None
    keypoints: Optional[KeypointSet] = None

    completed: bool = False
    visible: bool = True

    @property
    def label_text(self) -> str:
        return f"{self.class_name} ({self.task.value})"


# ─── Annotation Store ────────────────────────────────────────────────────────

class AnnotationStore:
    """Container for all annotations on a single image.

    Provides CRUD operations and serialization helpers.
    """

    def __init__(self) -> None:
        self._annotations: Dict[int, Annotation] = {}

    def add(self, ann: Annotation) -> None:
        self._annotations[ann.uid] = ann

    def remove(self, uid: int) -> Optional[Annotation]:
        return self._annotations.pop(uid, None)

    def get(self, uid: int) -> Optional[Annotation]:
        return self._annotations.get(uid)

    def all(self) -> List[Annotation]:
        return list(self._annotations.values())

    def by_task(self, task: TaskType) -> List[Annotation]:
        return [a for a in self._annotations.values() if a.task == task]

    def clear(self) -> None:
        self._annotations.clear()

    @property
    def count(self) -> int:
        return len(self._annotations)

    def completed_annotations(self) -> List[Annotation]:
        return [a for a in self._annotations.values() if a.completed]
