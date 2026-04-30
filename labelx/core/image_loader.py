"""
ImageLoader — scans project image directories and generates thumbnails
in a memory-efficient, lazy manner.

Key responsibilities:
  • Scan ``images/`` dirs and reconcile with config.yaml image_map
  • Generate low-res thumbnails on demand (cached)
  • Provide Fit-Vertical scaling for the workspace canvas
  • Never hold full-res images in memory when displaying grids
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image as PILImage

from labelx.core.constants import SUPPORTED_IMAGE_EXTS, ImageStatus, Split, TaskType
from labelx.core.config import ProjectConfig
from labelx.core.thumbnail_gen import ThumbnailGenerator

logger = logging.getLogger(__name__)


class ImageLoader:
    """
    Central image loading service for the UI layer.

    Parameters:
        config:      The current project's ``ProjectConfig``.
        thumb_size:  Max thumbnail dimension (default 240).
    """

    def __init__(
        self,
        config: ProjectConfig,
        thumb_size: int = 240,
    ) -> None:
        self.config = config
        self.thumb_gen = ThumbnailGenerator(
            max_size=(thumb_size, thumb_size),
        )

    # ── Directory scanning ───────────────────────────────────────────
    def scan_images(self, split: Split) -> List[Dict[str, Any]]:
        """
        Scan the images directory for a given split and return a list
        of image metadata dicts, merging disk state with config.yaml.

        Returns list of:
            {"filename": str, "path": Path, "status": str,
             "label_count": int, "labels": dict}
        """
        images_dir = self.config.images_dir(split)
        if not images_dir.exists():
            logger.warning("Images dir does not exist: %s", images_dir)
            return []

        results: List[Dict[str, Any]] = []
        seen_in_config = set(self.config.image_map.keys())

        # Walk disk
        for fp in sorted(images_dir.iterdir()):
            if not fp.is_file():
                continue
            if fp.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                continue

            fname = fp.name
            meta = self.config.image_map.get(fname, {})
            labels = meta.get("labels", {})

            # Auto-register images found on disk but missing from config
            if fname not in seen_in_config:
                self.config.register_image(fname, status=ImageStatus.UNLABELED)
                meta = self.config.image_map[fname]
                labels = meta.get("labels", {})
                logger.info("Auto-registered image: %s", fname)

            results.append({
                "filename": fname,
                "path": fp,
                "status": meta.get("status", ImageStatus.UNLABELED.value),
                "label_count": len(labels),
                "labels": labels,
            })

        return results

    # ── Thumbnail generation ─────────────────────────────────────────
    def get_thumbnail(
        self,
        image_path: Path,
        labels: Optional[List[Dict[str, Any]]] = None,
    ) -> PILImage.Image:
        """Return a compressed thumbnail (PIL Image) for gallery display."""
        return self.thumb_gen.generate(image_path, labels=labels)

    # ── Fit-Vertical scaling ─────────────────────────────────────────
    @staticmethod
    def fit_vertical_size(
        img_width: int,
        img_height: int,
        canvas_width: int,
        canvas_height: int,
    ) -> Tuple[int, int]:
        """
        Compute the display size so the image fills the canvas height
        while maintaining aspect ratio (Fit Vertical mode).

        If the resulting width exceeds canvas_width, we fall back to
        fitting horizontally to avoid clipping.
        """
        if img_height == 0 or img_width == 0:
            return (canvas_width, canvas_height)

        # Primary: fit to canvas height
        ratio = canvas_height / img_height
        new_w = int(img_width * ratio)
        new_h = canvas_height

        # Clamp: if wider than canvas, fit to width instead
        if new_w > canvas_width:
            ratio = canvas_width / img_width
            new_w = canvas_width
            new_h = int(img_height * ratio)

        return (max(1, new_w), max(1, new_h))

    # ── Cache management ─────────────────────────────────────────────
    def clear_cache(self) -> None:
        """Release all cached thumbnails to free memory."""
        self.thumb_gen.clear_cache()

    def evict(self, image_path: Path) -> None:
        """Remove a single image from the thumbnail cache."""
        self.thumb_gen.evict(image_path)
