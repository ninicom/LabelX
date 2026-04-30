"""
Thumbnail Generator — low-resolution preview with label overlays.

Uses Pillow only (no Qt dependency) so it can be used from any context.
The UI layer converts the resulting PIL Image → QPixmap.
"""
from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# ─── Default palette (matches config.py) ─────────────────────────────────────
_LABEL_COLORS = [
    "#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FFEAA7",
    "#DDA0DD", "#98D8C8", "#F7DC6F", "#BB8FCE", "#82E0AA",
    "#F1948A", "#85C1E9", "#F0B27A", "#AED6F1", "#D2B4DE",
]


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    """Convert '#RRGGBB' → (R, G, B)."""
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex_to_rgba(hex_color: str, alpha: int = 60) -> Tuple[int, int, int, int]:
    """Convert '#RRGGBB' → (R, G, B, A) with configurable alpha."""
    r, g, b = _hex_to_rgb(hex_color)
    return (r, g, b, alpha)


class ThumbnailGenerator:
    """
    Generate low-resolution thumbnails, optionally with label overlays.

    Parameters:
        max_size:  Maximum (width, height) for the thumbnail.
        quality:   JPEG quality when serialising to bytes.
    """

    def __init__(
        self,
        max_size: Tuple[int, int] = (240, 240),
        quality: int = 80,
    ) -> None:
        self.max_size = max_size
        self.quality = quality
        self._cache: Dict[str, bytes] = {}

    # ── Public API ───────────────────────────────────────────────────────
    def generate(
        self,
        image_path: str | Path,
        labels: Optional[List[Dict[str, Any]]] = None,
        *,
        force: bool = False,
    ) -> Image.Image:
        """
        Create a thumbnail for *image_path*.

        Parameters:
            image_path:  Source image on disk.
            labels:      Optional list of label dicts, each containing:
                         ``{"class_name": str, "bbox": [x1, y1, x2, y2],
                           "color": "#hex"}`` (bbox in normalised 0-1 coords).
            force:       Bypass cache.

        Returns:
            A Pillow ``Image`` instance (RGB).
        """
        image_path = Path(image_path)
        cache_key = str(image_path)

        if not force and cache_key in self._cache:
            return Image.open(io.BytesIO(self._cache[cache_key]))

        try:
            img = Image.open(image_path).convert("RGB")
        except Exception:
            # Return a placeholder on error
            logger.warning("Cannot open image: %s", image_path)
            return self._placeholder()

        # Resize maintaining aspect ratio
        img.thumbnail(self.max_size, Image.LANCZOS)

        # Draw label overlays (only if labels is a proper list of annotations)
        if labels and isinstance(labels, list):
            img = self._draw_labels(img, labels)

        # Cache as JPEG bytes
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=self.quality)
        self._cache[cache_key] = buf.getvalue()

        return img

    def generate_bytes(
        self,
        image_path: str | Path,
        labels: Optional[List[Dict[str, Any]]] = None,
        *,
        force: bool = False,
    ) -> bytes:
        """Same as ``generate`` but returns raw JPEG bytes."""
        img = self.generate(image_path, labels, force=force)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=self.quality)
        return buf.getvalue()

    def clear_cache(self) -> None:
        self._cache.clear()

    def evict(self, image_path: str | Path) -> None:
        self._cache.pop(str(image_path), None)

    # ── Internal ─────────────────────────────────────────────────────────
    def _draw_labels(
        self,
        img: Image.Image,
        labels: List[Dict[str, Any]],
    ) -> Image.Image:
        """
        Draw bounding boxes and class names on the thumbnail.

        Expects each label dict to have:
            class_name:  str
            bbox:        [x1, y1, x2, y2]  in normalised (0–1) coordinates
            color:       optional "#RRGGBB"
        """
        w, h = img.size

        # Create an RGBA overlay for semi-transparent fills
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw_overlay = ImageDraw.Draw(overlay)
        draw = ImageDraw.Draw(img)

        # Try to get a small font; fall back to default
        try:
            font = ImageFont.truetype("arial.ttf", max(10, h // 18))
        except OSError:
            font = ImageFont.load_default()

        for idx, lbl in enumerate(labels):
            # Safety: skip entries that aren't annotation dicts
            if not isinstance(lbl, dict):
                continue
            if "bbox" not in lbl:
                continue

            cls = lbl.get("class_name", "?")
            bbox = lbl.get("bbox", [0, 0, 1, 1])
            color = lbl.get("color", _LABEL_COLORS[idx % len(_LABEL_COLORS)])

            # Convert normalised coords → pixel coords
            x1 = int(bbox[0] * w)
            y1 = int(bbox[1] * h)
            x2 = int(bbox[2] * w)
            y2 = int(bbox[3] * h)

            rgb = _hex_to_rgb(color)
            rgba = _hex_to_rgba(color, alpha=40)

            # Semi-transparent fill
            draw_overlay.rectangle([x1, y1, x2, y2], fill=rgba)

            # Solid border (2px)
            draw.rectangle([x1, y1, x2, y2], outline=rgb, width=2)

            # Class name tag
            text_bbox = font.getbbox(cls)
            tw = text_bbox[2] - text_bbox[0]
            th = text_bbox[3] - text_bbox[1]
            tag_y = max(0, y1 - th - 4)
            draw.rectangle(
                [x1, tag_y, x1 + tw + 6, tag_y + th + 4],
                fill=rgb,
            )
            draw.text(
                (x1 + 3, tag_y + 1),
                cls,
                fill=(255, 255, 255),
                font=font,
            )

        # Composite overlay onto img
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        return img

    def _placeholder(self) -> Image.Image:
        """Return a grey placeholder image."""
        img = Image.new("RGB", self.max_size, (45, 52, 70))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("arial.ttf", 14)
        except OSError:
            font = ImageFont.load_default()
        text = "No Preview"
        text_bbox = font.getbbox(text)
        tw = text_bbox[2] - text_bbox[0]
        th = text_bbox[3] - text_bbox[1]
        x = (self.max_size[0] - tw) // 2
        y = (self.max_size[1] - th) // 2
        draw.text((x, y), text, fill=(120, 130, 150), font=font)
        return img
