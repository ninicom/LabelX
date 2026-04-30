"""
ProjectConfig – read / write / validate the 3-file configuration system
that accompanies every LabelX project.

File layout:
  config.yaml          — static project blueprint (name, tasks, classes, colors)
  data.yaml            — dataset structure / paths (YOLO-compatible)
  project_state.yaml   — dynamic labeling state (image_map with statuses)

The class keeps all data in memory as a single object. Callers choose
which slice to persist via targeted ``save_*()`` methods so that, e.g.,
labeling only rewrites project_state.yaml without touching the task
definitions in config.yaml.
"""
from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import yaml

from labelx.core.constants import (
    CONFIG_FILENAME,
    DATA_FILENAME,
    DEFAULT_SPLITS,
    STATE_FILENAME,
    TASK_LABEL_DIRS,
    ImageStatus,
    NamingMode,
    Split,
    TaskType,
)

logger = logging.getLogger(__name__)


# ─── Distinct color palette for label classes ────────────────────────────────
# First 20 colours are hand-picked for high contrast on dark backgrounds.
# Beyond this, generate_unique_color() uses HSL stepping.
_DEFAULT_PALETTE = [
    "#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FFEAA7",
    "#DDA0DD", "#98D8C8", "#F7DC6F", "#BB8FCE", "#82E0AA",
    "#F1948A", "#85C1E9", "#F0B27A", "#AED6F1", "#D2B4DE",
    "#A3E4D7", "#FAD7A0", "#A9CCE3", "#D5F5E3", "#FADBD8",
]


def _hsl_to_hex(h: float, s: float, l: float) -> str:
    """Convert HSL (0-360, 0-1, 0-1) to a hex color string."""
    import colorsys
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l, s)
    return f"#{int(r*255):02X}{int(g*255):02X}{int(b*255):02X}"


def generate_unique_color(used_colors: set[str]) -> str:
    """Generate a new color guaranteed not to be in *used_colors*.

    Strategy:
      1. Try the hand-picked palette first.
      2. If exhausted, use golden-ratio HSL stepping to produce
         maximally-spaced hues with fixed S=0.65, L=0.60.
    """
    used_upper = {c.upper() for c in used_colors}

    # Phase 1: try palette
    for c in _DEFAULT_PALETTE:
        if c.upper() not in used_upper:
            return c

    # Phase 2: HSL golden-ratio stepping
    golden_ratio = 0.618033988749895
    hue = 0.0
    for _ in range(500):  # safety cap
        hue = (hue + golden_ratio) % 1.0
        candidate = _hsl_to_hex(hue * 360, 0.65, 0.60)
        if candidate.upper() not in used_upper:
            return candidate

    # Fallback (should never reach here)
    return "#CCCCCC"


def _assign_colors(
    class_names: List[str],
    exclude: Optional[set] = None,
) -> Dict[str, str]:
    """Assign a distinct hex colour to each class name.

    Parameters:
        class_names:  Names to assign colors to.
        exclude:      Set of hex colors already used elsewhere
                      (e.g. by other tasks) — will be skipped.
    """
    used = set(exclude or set())
    colors: Dict[str, str] = {}
    for name in class_names:
        c = generate_unique_color(used)
        colors[name] = c
        used.add(c.upper())
    return colors


# ─── YAML helper ─────────────────────────────────────────────────────────────
def _write_yaml(data: dict, path: Path) -> None:
    """Write a dict as YAML to *path*, creating parent dirs as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        yaml.dump(
            data, fh,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )


def _read_yaml(path: Path) -> Dict[str, Any]:
    """Read a YAML file and return its contents (empty dict if missing)."""
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


class ProjectConfig:
    """In-memory representation of a project's 3-file configuration."""

    # ── Construction ─────────────────────────────────────────────────────
    def __init__(
        self,
        project_name: str,
        root_dir: Path,
        *,
        naming_mode: NamingMode = NamingMode.RENAME,
        enabled_tasks: Optional[Set[TaskType]] = None,
        splits: Optional[List[Split]] = None,
    ) -> None:
        self.project_name = project_name
        self.root_dir = Path(root_dir)
        self.naming_mode = naming_mode
        self.splits = splits or list(DEFAULT_SPLITS)

        # Default: Detection + Segmentation enabled
        self.enabled_tasks: Set[TaskType] = (
            enabled_tasks
            if enabled_tasks is not None
            else {TaskType.DETECTION, TaskType.SEGMENTATION}
        )

        # Per-task metadata: class names, colours, etc.
        self.tasks: Dict[str, Dict[str, Any]] = {}
        for task in TaskType:
            self.tasks[task.value] = {
                "enabled": task in self.enabled_tasks,
                "num_classes": 0,
                "class_names": [],
                "colors": {},
            }

        # image_map: { "img_filename": { "status": ..., "labels": { task: label_filename } } }
        self.image_map: Dict[str, Dict[str, Any]] = {}

    # ── Task helpers ─────────────────────────────────────────────────────
    def enable_task(self, task: TaskType) -> None:
        self.enabled_tasks.add(task)
        self.tasks[task.value]["enabled"] = True
        logger.info("Enabled task: %s", task.value)

    def disable_task(self, task: TaskType) -> None:
        self.enabled_tasks.discard(task)
        self.tasks[task.value]["enabled"] = False
        logger.info("Disabled task: %s", task.value)

    def set_classes(
        self,
        task: TaskType,
        class_names: List[str],
        colors: Optional[Dict[str, str]] = None,
    ) -> None:
        """Define class names (and optional colour overrides) for a task.

        When *colors* is ``None``, colours are auto-assigned using
        ``_assign_colors`` with the global exclusion pool so no two
        classes across any task share the same colour.
        """
        entry = self.tasks[task.value]
        entry["class_names"] = list(class_names)
        entry["num_classes"] = len(class_names)
        if colors:
            entry["colors"] = colors
        else:
            # Exclude colours already used by OTHER tasks
            exclude = self.get_all_used_colors(exclude_task=task)
            entry["colors"] = _assign_colors(class_names, exclude=exclude)

    # ── Global colour pool ───────────────────────────────────────────────
    def get_all_used_colors(
        self, exclude_task: Optional[TaskType] = None,
    ) -> set:
        """Return the set of all hex colours used across all tasks.

        Parameters:
            exclude_task:  If given, skip this task (useful when
                           re-assigning colours for *that* task).
        """
        used: set = set()
        for task_val, td in self.tasks.items():
            if exclude_task and task_val == exclude_task.value:
                continue
            for c in td.get("colors", {}).values():
                used.add(c.upper())
        return used

    def check_color_conflicts(self) -> List[Dict[str, str]]:
        """Check for duplicate colours across tasks.

        Returns a list of conflict dicts:
        ``[{"color": "#FF6B6B", "class_a": "dog (detection)",
            "class_b": "cat (segmentation)"}]``

        Empty list means no conflicts.
        """
        # Build map: color -> (class_name, task_name)
        color_owners: Dict[str, tuple] = {}
        conflicts: List[Dict[str, str]] = []

        for task_val, td in self.tasks.items():
            if not td.get("enabled"):
                continue
            for cls_name, color in td.get("colors", {}).items():
                key = color.upper()
                if key in color_owners:
                    prev_cls, prev_task = color_owners[key]
                    conflicts.append({
                        "color": color,
                        "class_a": f"{prev_cls} ({prev_task})",
                        "class_b": f"{cls_name} ({task_val})",
                    })
                else:
                    color_owners[key] = (cls_name, task_val)
        return conflicts

    # ── Image-map helpers ────────────────────────────────────────────────
    def register_image(
        self,
        image_filename: str,
        *,
        status: ImageStatus = ImageStatus.UNLABELED,
    ) -> None:
        """Add an image entry to the map (idempotent)."""
        if image_filename not in self.image_map:
            self.image_map[image_filename] = {
                "status": status.value,
                "labels": {},
            }

    def set_label_mapping(
        self,
        image_filename: str,
        task: TaskType,
        label_filename: str,
    ) -> None:
        """Map an image to its label file for a given task."""
        if image_filename not in self.image_map:
            self.register_image(image_filename)
        self.image_map[image_filename]["labels"][task.value] = label_filename

    def set_image_status(
        self,
        image_filename: str,
        status: ImageStatus,
    ) -> None:
        if image_filename in self.image_map:
            self.image_map[image_filename]["status"] = status.value

    # ── Path helpers ─────────────────────────────────────────────────────
    def images_dir(self, split: Split) -> Path:
        return self.root_dir / split.value / "images"

    def label_dir(self, split: Split, task: TaskType) -> Path:
        return self.root_dir / split.value / TASK_LABEL_DIRS[task]

    # ═══════════════════════════════════════════════════════════════════
    #  Serialization — 3-file architecture
    # ═══════════════════════════════════════════════════════════════════

    # ── 1. config.yaml — static project blueprint ────────────────────
    def _config_dict(self) -> Dict[str, Any]:
        return {
            "project_name": self.project_name,
            "version": "0.1.0",
            "naming_mode": self.naming_mode.value,
            "tasks": copy.deepcopy(self.tasks),
        }

    def save_config(self, path: Optional[Path] = None) -> Path:
        """Write config.yaml (project name, tasks, classes, colors)."""
        out = path or (self.root_dir / CONFIG_FILENAME)
        _write_yaml(self._config_dict(), out)
        logger.info("Config saved -> %s", out)
        return out

    # ── 2. data.yaml — dataset structure (YOLO-compatible) ───────────
    def _data_dict(self) -> Dict[str, Any]:
        splits_section: Dict[str, Any] = {}
        for split in self.splits:
            split_entry: Dict[str, Any] = {
                "images_dir": f"{split.value}/images",
                "label_dirs": {},
            }
            for task in self.enabled_tasks:
                split_entry["label_dirs"][task.value] = (
                    f"{split.value}/{TASK_LABEL_DIRS[task]}"
                )
            splits_section[split.value] = split_entry

        return {
            "project_name": self.project_name,
            "num_classes": sum(
                t.get("num_classes", 0) for t in self.tasks.values()
                if t.get("enabled")
            ),
            "class_names": [
                name
                for task in TaskType
                if self.tasks[task.value].get("enabled")
                for name in self.tasks[task.value].get("class_names", [])
            ],
            "splits": splits_section,
        }

    def save_data(self, path: Optional[Path] = None) -> Path:
        """Write data.yaml (YOLO-compatible dataset paths)."""
        out = path or (self.root_dir / DATA_FILENAME)
        _write_yaml(self._data_dict(), out)
        logger.info("Data config saved -> %s", out)
        return out

    # ── 3. project_state.yaml — dynamic labeling state ───────────────
    def _state_dict(self) -> Dict[str, Any]:
        return {
            "image_map": copy.deepcopy(self.image_map),
        }

    def save_state(self, path: Optional[Path] = None) -> Path:
        """Write project_state.yaml (image_map with statuses & label mappings)."""
        out = path or (self.root_dir / STATE_FILENAME)
        _write_yaml(self._state_dict(), out)
        logger.info("State saved -> %s", out)
        return out

    # ── Convenience: save all 3 files at once ────────────────────────
    def save(self, path: Optional[Path] = None) -> Path:
        """Write all 3 YAML files. Returns config.yaml path for compatibility."""
        config_path = self.save_config()
        self.save_data()
        self.save_state()
        return config_path

    # ── Legacy single-file dict (for backward compat) ────────────────
    def to_dict(self) -> Dict[str, Any]:
        """Serialise everything into a single dict (legacy)."""
        d = self._config_dict()
        d["splits"] = self._data_dict()["splits"]
        d["image_map"] = copy.deepcopy(self.image_map)
        return d

    # ═══════════════════════════════════════════════════════════════════
    #  Deserialization
    # ═══════════════════════════════════════════════════════════════════
    @classmethod
    def load(cls, config_path: Path) -> "ProjectConfig":
        """Load a ``ProjectConfig`` from a project directory.

        Reads all 3 files (config.yaml, data.yaml, project_state.yaml).
        Falls back gracefully to a single legacy config.yaml if the
        new files don't exist yet (automatic migration).
        """
        config_path = Path(config_path)
        if not config_path.exists():
            raise FileNotFoundError(f"Config not found: {config_path}")

        project_dir = config_path.parent

        # ── Read config.yaml (always required) ───────────────────────
        config_data = _read_yaml(config_path)

        # ── Read data.yaml (optional — fallback to config.yaml) ──────
        data_path = project_dir / DATA_FILENAME
        data_data = _read_yaml(data_path) if data_path.exists() else {}

        # ── Read project_state.yaml (optional — fallback to config.yaml)
        state_path = project_dir / STATE_FILENAME
        state_data = _read_yaml(state_path) if state_path.exists() else {}

        # ── Determine enabled tasks ──────────────────────────────────
        enabled: Set[TaskType] = set()
        for task in TaskType:
            task_data = config_data.get("tasks", {}).get(task.value, {})
            if task_data.get("enabled", False):
                enabled.add(task)

        # ── Determine splits ─────────────────────────────────────────
        # Prefer data.yaml splits, fallback to config.yaml splits
        splits_raw = data_data.get("splits", config_data.get("splits", {}))
        splits = [
            Split(s) for s in splits_raw
            if s in Split._value2member_map_
        ]

        cfg = cls(
            project_name=config_data.get(
                "project_name", config_path.parent.name
            ),
            root_dir=project_dir,
            naming_mode=NamingMode(
                config_data.get("naming_mode", NamingMode.RENAME.value)
            ),
            enabled_tasks=enabled,
            splits=splits or list(DEFAULT_SPLITS),
        )

        # Restore per-task metadata
        for task in TaskType:
            task_data = config_data.get("tasks", {}).get(task.value, {})
            if task_data:
                cfg.tasks[task.value] = task_data

        # Restore image map — prefer project_state.yaml, fallback to
        # legacy config.yaml
        cfg.image_map = state_data.get(
            "image_map",
            config_data.get("image_map", {}),
        )

        logger.info("Config loaded <- %s", config_path)

        # ── Auto-migrate: if new files don't exist, create them ──────
        if not data_path.exists() or not state_path.exists():
            logger.info("Migrating to 3-file config architecture...")
            cfg.save_data()
            cfg.save_state()
            # Rewrite config.yaml without image_map/splits (clean up)
            cfg.save_config()

        return cfg

    # ── Dunder ───────────────────────────────────────────────────────────
    def __repr__(self) -> str:
        tasks_str = ", ".join(t.value for t in self.enabled_tasks)
        return (
            f"<ProjectConfig name={self.project_name!r} "
            f"tasks=[{tasks_str}] images={len(self.image_map)}>"
        )
