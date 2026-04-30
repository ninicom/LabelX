"""
ProjectManager – top-level orchestrator for LabelX projects.

Responsibilities:
  • Create the canonical directory scaffold.
  • Import images (with duplicate detection & two naming modes).
  • Maintain the config.yaml mapping.
  • Provide hooks for multi-head auto-labeling.
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from labelx.core.auto_labeler import AutoLabeler, MultiHeadRunner, get_labeler
from labelx.core.config import ProjectConfig
from labelx.core.constants import (
    CONFIG_FILENAME,
    DEFAULT_SPLITS,
    SUPPORTED_IMAGE_EXTS,
    TASK_LABEL_DIRS,
    ImageStatus,
    NamingMode,
    Split,
    TaskType,
)

logger = logging.getLogger(__name__)


class ProjectManager:
    """
    High-level façade for creating, loading, and manipulating a LabelX project.

    Parameters:
        project_name:   Human-readable project name (also used as filename
                        prefix in ``rename`` mode).
        root_dir:       Filesystem path where the project lives.
        naming_mode:    ``NamingMode.KEEP_ORIGINAL`` or ``NamingMode.RENAME``.
        enabled_tasks:  Which labeling tasks to scaffold (default:
                        detection + segmentation).
        splits:         Dataset splits to create (default: train / test / valid).
    """

    # ── Construction ─────────────────────────────────────────────────────
    def __init__(
        self,
        project_name: str,
        root_dir: str | Path,
        *,
        naming_mode: NamingMode = NamingMode.RENAME,
        enabled_tasks: Optional[Set[TaskType]] = None,
        splits: Optional[List[Split]] = None,
    ) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.config = ProjectConfig(
            project_name=project_name,
            root_dir=self.root_dir,
            naming_mode=naming_mode,
            enabled_tasks=enabled_tasks,
            splits=splits,
        )
        self._image_counter: int = 0           # auto-increment ID
        self._multi_head = MultiHeadRunner()   # plug-and-play labelers

    # ── Class-level loader ───────────────────────────────────────────────
    @classmethod
    def load(cls, project_dir: str | Path) -> "ProjectManager":
        """Open an existing LabelX project from its root directory."""
        project_dir = Path(project_dir).resolve()
        config_path = project_dir / CONFIG_FILENAME
        if not config_path.exists():
            raise FileNotFoundError(
                f"No {CONFIG_FILENAME} found in {project_dir}. "
                "Is this a valid LabelX project?"
            )
        cfg = ProjectConfig.load(config_path)
        mgr = cls.__new__(cls)
        mgr.root_dir = project_dir
        mgr.config = cfg
        mgr._multi_head = MultiHeadRunner()

        # Restore the image counter from existing entries
        mgr._image_counter = len(cfg.image_map)
        logger.info(
            "Loaded project %r  (%d images)",
            cfg.project_name,
            mgr._image_counter,
        )
        return mgr

    # ── Directory scaffold ───────────────────────────────────────────────
    def create_project(self) -> Path:
        """
        Create the full directory tree on disk and persist all 3 YAML files.

        Returns the project root path.
        """
        for split in self.config.splits:
            # images/
            img_dir = self.config.images_dir(split)
            img_dir.mkdir(parents=True, exist_ok=True)

            # label_xxx/ for each enabled task
            for task in self.config.enabled_tasks:
                lbl_dir = self.config.label_dir(split, task)
                lbl_dir.mkdir(parents=True, exist_ok=True)

        self.config.save()  # writes config.yaml + data.yaml + project_state.yaml
        logger.info("Project scaffold created at %s", self.root_dir)
        return self.root_dir

    # ── Task management ──────────────────────────────────────────────────
    def add_task(self, task: TaskType) -> None:
        """Enable a task type and create its label directories."""
        self.config.enable_task(task)
        for split in self.config.splits:
            self.config.label_dir(split, task).mkdir(parents=True, exist_ok=True)
        self.config.save_config()  # tasks changed
        self.config.save_data()    # label_dirs changed

    def remove_task(self, task: TaskType) -> None:
        """Disable a task type (directories are kept, just un-mapped)."""
        self.config.disable_task(task)
        self.config.save_config()  # tasks changed
        self.config.save_data()    # label_dirs changed

    def set_classes(
        self,
        task: TaskType,
        class_names: List[str],
        colors: Optional[Dict[str, str]] = None,
    ) -> None:
        """Define the class list for a given task."""
        self.config.set_classes(task, class_names, colors)
        self.config.save_config()  # only task definitions changed

    # ── Image import ─────────────────────────────────────────────────────
    def import_images(
        self,
        image_paths: List[str | Path],
        split: Split = Split.TRAIN,
        *,
        naming_mode: Optional[NamingMode] = None,
    ) -> List[Path]:
        """
        Copy images into the project's ``images/`` directory.

        Parameters:
            image_paths:  List of source image file paths.
            split:        Target split (train / test / valid).
            naming_mode:  Override the project-level naming mode for this
                          batch.  ``None`` → use project default.

        Returns:
            List of destination paths for successfully imported images.

        Raises:
            FileExistsError: In ``KEEP_ORIGINAL`` mode when a file with the
                             same name already exists.
        """
        mode = naming_mode or self.config.naming_mode
        dest_dir = self.config.images_dir(split)
        dest_dir.mkdir(parents=True, exist_ok=True)

        imported: List[Path] = []

        for src in image_paths:
            src = Path(src)
            if not src.exists():
                logger.warning("Source not found, skipping: %s", src)
                continue
            if src.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                logger.warning(
                    "Unsupported extension %s, skipping: %s",
                    src.suffix,
                    src,
                )
                continue

            dst_name = self._resolve_name(src, mode)
            dst = dest_dir / dst_name

            # Duplicate guard
            if dst.exists():
                if mode == NamingMode.KEEP_ORIGINAL:
                    raise FileExistsError(
                        f"⚠️  File already exists: {dst}\n"
                        "Use RENAME mode or remove the existing file."
                    )
                else:
                    # In rename mode, bump the counter and retry
                    self._image_counter += 1
                    dst_name = self._resolve_name(src, mode)
                    dst = dest_dir / dst_name

            shutil.copy2(src, dst)
            logger.info("Imported: %s → %s", src.name, dst)

            # Register in the config
            self.config.register_image(dst_name, status=ImageStatus.UNLABELED)

            # Pre-fill label mappings with empty entries
            for task in self.config.enabled_tasks:
                label_stem = dst.stem     # same stem, different dir
                self.config.set_label_mapping(dst_name, task, f"{label_stem}.txt")

            imported.append(dst)

        # Persist after the batch
        if imported:
            self.config.save_state()  # only image_map changed

        logger.info(
            "Import complete: %d / %d images",
            len(imported),
            len(image_paths),
        )
        return imported

    def import_directory(
        self,
        directory: str | Path,
        split: Split = Split.TRAIN,
        *,
        naming_mode: Optional[NamingMode] = None,
        recursive: bool = False,
    ) -> List[Path]:
        """Convenience wrapper: import every image from a directory."""
        directory = Path(directory)
        if not directory.is_dir():
            raise NotADirectoryError(f"Not a directory: {directory}")

        glob_fn = directory.rglob if recursive else directory.glob
        sources = sorted(
            p for p in glob_fn("*")
            if p.suffix.lower() in SUPPORTED_IMAGE_EXTS
        )
        logger.info(
            "Found %d images in %s (recursive=%s)",
            len(sources),
            directory,
            recursive,
        )
        return self.import_images(sources, split, naming_mode=naming_mode)

    # ── Auto-labeling integration ────────────────────────────────────────
    def attach_labeler(
        self,
        labeler_name: str,
        weights_path: str,
        **kwargs: Any,
    ) -> None:
        """
        Instantiate a registered auto-labeler, load its weights,
        and attach it to the multi-head runner.
        """
        labeler_cls = get_labeler(labeler_name)
        instance = labeler_cls()
        instance.load_model(weights_path, **kwargs)
        self._multi_head.add_head(instance)
        logger.info("Attached labeler: %s", labeler_name)

    def auto_label(
        self,
        image_filename: str,
        split: Split = Split.TRAIN,
        **kwargs: Any,
    ) -> Dict[TaskType, Path]:
        """
        Run all attached auto-labelers on *image_filename* and write
        the resulting labels into the appropriate directories.
        """
        img_path = self.config.images_dir(split) / image_filename

        output_dirs: Dict[TaskType, Path] = {}
        for task in self.config.enabled_tasks:
            output_dirs[task] = self.config.label_dir(split, task)

        label_stem = Path(image_filename).stem

        results = self._multi_head.run(
            img_path,
            output_dirs,
            label_stem,
            **kwargs,
        )

        # Update the config mapping
        for task, label_path in results.items():
            self.config.set_label_mapping(
                image_filename, task, label_path.name
            )
        self.config.set_image_status(image_filename, ImageStatus.LABELING)
        self.config.save_state()  # only image_map changed

        return results

    # ── Query helpers ────────────────────────────────────────────────────
    def list_images(
        self,
        split: Split = Split.TRAIN,
        *,
        status: Optional[ImageStatus] = None,
        class_filter: Optional[str] = None,
    ) -> List[str]:
        """
        Return image filenames, optionally filtered by status.

        Parameters:
            split:        Which split to list (currently filter is
                          based on image_map, not disk).
            status:       Only return images with this status.
            class_filter: (reserved) Filter by class name – to be
                          implemented when annotation data is indexed.
        """
        results: List[str] = []
        for fname, meta in self.config.image_map.items():
            if status and meta.get("status") != status.value:
                continue
            results.append(fname)
        return sorted(results)

    def get_image_info(self, image_filename: str) -> Dict[str, Any]:
        """Return the full metadata dict for a single image."""
        if image_filename not in self.config.image_map:
            raise KeyError(f"Image not registered: {image_filename}")
        return self.config.image_map[image_filename]

    @property
    def stats(self) -> Dict[str, int]:
        """Quick summary of images by status."""
        counts = {s.value: 0 for s in ImageStatus}
        for meta in self.config.image_map.values():
            s = meta.get("status", ImageStatus.UNLABELED.value)
            counts[s] = counts.get(s, 0) + 1
        return counts

    # ── Internal helpers ─────────────────────────────────────────────────
    def _resolve_name(self, src: Path, mode: NamingMode) -> str:
        """Compute the destination filename based on the naming mode."""
        if mode == NamingMode.KEEP_ORIGINAL:
            return src.name

        # RENAME → tenduan_idImg.ext
        self._image_counter += 1
        new_name = (
            f"{self.config.project_name}_{self._image_counter:05d}{src.suffix}"
        )
        return new_name

    # ── Dunder ───────────────────────────────────────────────────────────
    def __repr__(self) -> str:
        return (
            f"<ProjectManager project={self.config.project_name!r} "
            f"root={self.root_dir} images={len(self.config.image_map)}>"
        )
