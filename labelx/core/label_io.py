"""
Label I/O — read and write annotation files for each task type.

File formats:
  Detection  (label_det/*.txt):  YOLO format — one line per box:
      class_index  cx_norm  cy_norm  w_norm  h_norm

  Segmentation (label_seg/*.txt):  one line per polygon:
      class_index  x1_norm y1_norm  x2_norm y2_norm  ...

  Pose (label_pose/*.txt):  one line per instance:
      class_index  kp1_x_norm kp1_y_norm kp1_vis  kp2_x_norm kp2_y_norm kp2_vis ...

All coordinates are normalized [0, 1] relative to image width/height.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from labelx.core.annotations import (
    Annotation,
    BBox,
    KeypointSet,
    Polygon,
)
from labelx.core.constants import TaskType

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════
#  Detection — YOLO format
# ═════════════════════════════════════════════════════════════════════

def save_detection(
    annotations: List[Annotation],
    path: Path,
    class_names: List[str],
    img_w: int,
    img_h: int,
) -> None:
    """Write detection annotations to YOLO-format txt file."""
    lines = []
    for ann in annotations:
        if ann.task != TaskType.DETECTION or not ann.bbox:
            continue
        cls_idx = _class_index(ann.class_name, class_names)
        b = ann.bbox
        cx = (b.x + b.w / 2) / img_w
        cy = (b.y + b.h / 2) / img_h
        nw = b.w / img_w
        nh = b.h / img_h
        lines.append(f"{cls_idx} {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.debug("Saved %d detections -> %s", len(lines), path)


def load_detection(
    path: Path,
    class_names: List[str],
    colors: Dict[str, str],
    img_w: int,
    img_h: int,
) -> List[Annotation]:
    """Read YOLO-format detection labels and return Annotations."""
    if not path.exists():
        return []
    annotations = []
    for line in path.read_text(encoding="utf-8").strip().splitlines():
        parts = line.strip().split()
        if len(parts) < 5:
            continue
        cls_idx = int(parts[0])
        cx, cy, nw, nh = (float(v) for v in parts[1:5])
        name = class_names[cls_idx] if cls_idx < len(class_names) else f"class_{cls_idx}"
        color = colors.get(name, "#FF6B6B")
        x = (cx - nw / 2) * img_w
        y = (cy - nh / 2) * img_h
        w = nw * img_w
        h = nh * img_h
        ann = Annotation(
            task=TaskType.DETECTION,
            class_name=name,
            color=color,
            bbox=BBox(x, y, w, h),
            completed=True,
        )
        annotations.append(ann)
    logger.debug("Loaded %d detections <- %s", len(annotations), path)
    return annotations


# ═════════════════════════════════════════════════════════════════════
#  Segmentation — polygon format
# ═════════════════════════════════════════════════════════════════════

def save_segmentation(
    annotations: List[Annotation],
    path: Path,
    class_names: List[str],
    img_w: int,
    img_h: int,
) -> None:
    """Write segmentation annotations (class_idx + normalized polygon)."""
    lines = []
    for ann in annotations:
        if ann.task != TaskType.SEGMENTATION or not ann.polygon:
            continue
        cls_idx = _class_index(ann.class_name, class_names)
        coords = []
        for px, py in ann.polygon.points:
            coords.append(f"{px / img_w:.6f}")
            coords.append(f"{py / img_h:.6f}")
        lines.append(f"{cls_idx} " + " ".join(coords))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.debug("Saved %d segmentations -> %s", len(lines), path)


def load_segmentation(
    path: Path,
    class_names: List[str],
    colors: Dict[str, str],
    img_w: int,
    img_h: int,
) -> List[Annotation]:
    """Read polygon segmentation labels."""
    if not path.exists():
        return []
    annotations = []
    for line in path.read_text(encoding="utf-8").strip().splitlines():
        parts = line.strip().split()
        if len(parts) < 7:  # cls_idx + at least 3 points (6 coords)
            continue
        cls_idx = int(parts[0])
        coords = [float(v) for v in parts[1:]]
        if len(coords) % 2 != 0:
            continue
        name = class_names[cls_idx] if cls_idx < len(class_names) else f"class_{cls_idx}"
        color = colors.get(name, "#4ECDC4")
        pts = [(coords[i] * img_w, coords[i + 1] * img_h)
               for i in range(0, len(coords), 2)]
        poly = Polygon(points=pts)
        ann = Annotation(
            task=TaskType.SEGMENTATION,
            class_name=name,
            color=color,
            polygon=poly,
            completed=True,
        )
        annotations.append(ann)
    logger.debug("Loaded %d segmentations <- %s", len(annotations), path)
    return annotations


# ═════════════════════════════════════════════════════════════════════
#  Pose — keypoint format
# ═════════════════════════════════════════════════════════════════════

def save_pose(
    annotations: List[Annotation],
    path: Path,
    class_names: List[str],
    img_w: int,
    img_h: int,
) -> None:
    """Write pose annotations (class_idx + normalized kp triplets)."""
    lines = []
    for ann in annotations:
        if ann.task != TaskType.POSE or not ann.keypoints:
            continue
        cls_idx = _class_index(ann.class_name, class_names)
        kp_vals = []
        for kp_name in ann.keypoints.names:
            pt = ann.keypoints.points.get(kp_name)
            if pt is not None:
                kp_vals.extend([f"{pt[0] / img_w:.6f}", f"{pt[1] / img_h:.6f}", "2"])
            else:
                kp_vals.extend(["0.000000", "0.000000", "0"])
        lines.append(f"{cls_idx} " + " ".join(kp_vals))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    logger.debug("Saved %d poses -> %s", len(lines), path)


def load_pose(
    path: Path,
    class_names: List[str],
    colors: Dict[str, str],
    keypoint_names: List[str],
    img_w: int,
    img_h: int,
) -> List[Annotation]:
    """Read pose keypoint labels."""
    if not path.exists():
        return []
    n_kp = len(keypoint_names) if keypoint_names else 1
    annotations = []
    for line in path.read_text(encoding="utf-8").strip().splitlines():
        parts = line.strip().split()
        if len(parts) < 1 + n_kp * 3:
            continue
        cls_idx = int(parts[0])
        name = class_names[cls_idx] if cls_idx < len(class_names) else f"class_{cls_idx}"
        color = colors.get(name, "#BB8FCE")
        kps = KeypointSet.from_names(keypoint_names)
        for i, kp_name in enumerate(keypoint_names):
            base = 1 + i * 3
            kx = float(parts[base]) * img_w
            ky = float(parts[base + 1]) * img_h
            vis = int(float(parts[base + 2]))
            if vis > 0:
                kps.set_point(kp_name, kx, ky)
        ann = Annotation(
            task=TaskType.POSE,
            class_name=name,
            color=color,
            keypoints=kps,
            completed=True,
        )
        annotations.append(ann)
    logger.debug("Loaded %d poses <- %s", len(annotations), path)
    return annotations


# ═════════════════════════════════════════════════════════════════════
#  Helpers
# ═════════════════════════════════════════════════════════════════════

def _class_index(name: str, class_names: List[str]) -> int:
    """Return the class index; appends if missing."""
    try:
        return class_names.index(name)
    except ValueError:
        class_names.append(name)
        return len(class_names) - 1


def label_filename_for(image_filename: str) -> str:
    """Convert image filename to label filename (same stem + .txt)."""
    return Path(image_filename).stem + ".txt"
