"""
Constants & Enums shared across the LabelX system.
"""
from enum import Enum, auto
from typing import Dict, List


# ─── Task Types ──────────────────────────────────────────────────────────────
class TaskType(str, Enum):
    """Supported labeling task types."""
    DETECTION      = "detection"
    SEGMENTATION   = "segmentation"
    POSE           = "pose"
    CLASSIFICATION = "classification"


# ─── Image Status ────────────────────────────────────────────────────────────
class ImageStatus(str, Enum):
    """Status of an image in the labeling workflow."""
    UNLABELED  = "unlabeled"
    LABELING   = "labeling"
    COMPLETED  = "completed"


# ─── Naming Mode ─────────────────────────────────────────────────────────────
class NamingMode(str, Enum):
    """Naming convention when importing images."""
    KEEP_ORIGINAL = "keep_original"
    RENAME        = "rename"          # tenduan_idImg.ext


# ─── Split Names ─────────────────────────────────────────────────────────────
class Split(str, Enum):
    """Dataset splits."""
    TRAIN = "train"
    TEST  = "test"
    VALID = "valid"


# ─── Default folder mapping: TaskType -> sub-folder name ─────────────────────
TASK_LABEL_DIRS: Dict[TaskType, str] = {
    TaskType.DETECTION:      "label_det",
    TaskType.SEGMENTATION:   "label_seg",
    TaskType.POSE:           "label_pose",
    TaskType.CLASSIFICATION: "label_cls",
}

# Default splits that every project gets
DEFAULT_SPLITS: List[Split] = [Split.TRAIN, Split.TEST, Split.VALID]

# Image extensions recognised when scanning directories
SUPPORTED_IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp",
}

# YAML config file names
CONFIG_FILENAME = "config.yaml"
DATA_FILENAME   = "data.yaml"
STATE_FILENAME  = "project_state.yaml"
