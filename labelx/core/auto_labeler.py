"""
Auto-labeling plugin interface.

Every auto-labeling backend must implement ``AutoLabeler``.  The
``ProjectManager`` discovers and invokes them via a simple registry, making
the system **plug-and-play** for new models.

Usage example (implementing a new labeler):

    from labelx.core.auto_labeler import AutoLabeler, register_labeler
    from labelx.core.constants import TaskType

    class YOLODetLabeler(AutoLabeler):
        name = "yolo_det_v8"
        supported_tasks = {TaskType.DETECTION}

        def load_model(self, weights_path: str, **kwargs):
            self._model = load_yolo(weights_path)

        def predict(self, image_path, **kwargs):
            return self._model(image_path)

        def export_labels(self, predictions, output_path, **kwargs):
            write_yolo_txt(predictions, output_path)

    register_labeler(YOLODetLabeler)
"""
from __future__ import annotations

import abc
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Type

from labelx.core.constants import TaskType

logger = logging.getLogger(__name__)


# ─── Global registry ────────────────────────────────────────────────────────
_LABELER_REGISTRY: Dict[str, Type["AutoLabeler"]] = {}


def register_labeler(cls: Type["AutoLabeler"]) -> Type["AutoLabeler"]:
    """Register an AutoLabeler subclass (can also be used as a decorator)."""
    if not issubclass(cls, AutoLabeler):
        raise TypeError(f"{cls} is not an AutoLabeler subclass")
    key = cls.name
    if key in _LABELER_REGISTRY:
        logger.warning("Overwriting labeler %r in registry", key)
    _LABELER_REGISTRY[key] = cls
    logger.info("Registered auto-labeler: %s", key)
    return cls


def get_labeler(name: str) -> Type["AutoLabeler"]:
    """Retrieve a registered labeler class by name."""
    if name not in _LABELER_REGISTRY:
        available = ", ".join(_LABELER_REGISTRY) or "(none)"
        raise KeyError(
            f"Labeler {name!r} not found. Available: {available}"
        )
    return _LABELER_REGISTRY[name]


def list_labelers() -> List[str]:
    """Return the names of all registered labelers."""
    return list(_LABELER_REGISTRY)


# ─── Abstract base ──────────────────────────────────────────────────────────
class AutoLabeler(abc.ABC):
    """
    Abstract interface that every auto-labeling model must implement.

    Attributes:
        name:             Unique string identifier (e.g. ``"yolo_det_v8"``).
        supported_tasks:  Set of ``TaskType`` values this labeler can produce.
    """

    name: str = ""
    supported_tasks: Set[TaskType] = set()

    # ── Lifecycle ────────────────────────────────────────────────────────
    @abc.abstractmethod
    def load_model(self, weights_path: str, **kwargs: Any) -> None:
        """Load model weights / initialise the inference backend."""
        ...

    @abc.abstractmethod
    def predict(
        self,
        image_path: Path | str,
        **kwargs: Any,
    ) -> Any:
        """
        Run inference on a single image.

        Returns model-specific prediction data (boxes, masks, keypoints, …).
        """
        ...

    @abc.abstractmethod
    def export_labels(
        self,
        predictions: Any,
        output_path: Path | str,
        **kwargs: Any,
    ) -> Path:
        """
        Convert raw predictions to the label format expected by LabelX
        and write them to *output_path*.

        Returns the path of the written label file.
        """
        ...

    # ── Optional hooks ───────────────────────────────────────────────────
    def warmup(self, **kwargs: Any) -> None:
        """Optional warm-up step (e.g. run a dummy inference)."""
        pass

    def cleanup(self) -> None:
        """Optional teardown (release GPU memory, etc.)."""
        pass

    def __repr__(self) -> str:
        tasks = ", ".join(t.value for t in self.supported_tasks)
        return f"<AutoLabeler {self.name!r} tasks=[{tasks}]>"


# ─── Multi-head runner ───────────────────────────────────────────────────────
class MultiHeadRunner:
    """
    Run multiple ``AutoLabeler`` instances on the same image and merge
    their label outputs into the project's unified mapping.

    This satisfies the *Multi-head Inference* requirement: Model A can
    produce detection boxes while Model B produces segmentation masks,
    and both sets of labels are registered against the same image.
    """

    def __init__(self) -> None:
        self._heads: List[AutoLabeler] = []

    def add_head(self, labeler: AutoLabeler) -> None:
        self._heads.append(labeler)
        logger.info("Multi-head: added %s", labeler.name)

    def run(
        self,
        image_path: Path | str,
        output_dirs: Dict[TaskType, Path],
        label_stem: str,
        **kwargs: Any,
    ) -> Dict[TaskType, Path]:
        """
        Run all registered heads on *image_path*.

        Parameters:
            image_path:   Path to the source image.
            output_dirs:  Mapping of ``TaskType`` → directory where label
                          files should be written.
            label_stem:   Base filename (without extension) for label files.

        Returns:
            Mapping of ``TaskType`` → path of written label file.
        """
        results: Dict[TaskType, Path] = {}
        for head in self._heads:
            preds = head.predict(image_path, **kwargs)
            for task in head.supported_tasks:
                if task in output_dirs:
                    out_dir = output_dirs[task]
                    out_dir.mkdir(parents=True, exist_ok=True)
                    # Let the labeler decide the extension
                    out_path = head.export_labels(
                        preds,
                        out_dir / label_stem,
                        **kwargs,
                    )
                    results[task] = Path(out_path)
                    logger.info(
                        "Multi-head label: %s → %s", task.value, out_path
                    )
        return results
