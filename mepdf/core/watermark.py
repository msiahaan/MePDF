"""Stateless PDF watermarking engine (Text & Image/Logo) powered by PyMuPDF and Pillow."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import io
import math
from typing import Optional

from PIL import Image
import pymupdf as fitz
from PySide6.QtGui import QImage

from mepdf.core.mupdf_engine import MuPDFEngine


class WatermarkType(str, Enum):
    """Supported watermark content types."""

    TEXT = "text"
    IMAGE = "image"


class WatermarkPosition(str, Enum):
    """Placement anchor or tiling mode for watermarks."""

    CENTER = "center"
    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"
    TILE = "tile"


class WatermarkLayer(str, Enum):
    """Z-order layer relative to existing PDF page content."""

    IN_FRONT = "in_front"
    BEHIND = "behind"


class WatermarkPageScope(str, Enum):
    """Target pages to receive the watermark."""

    ALL = "all"
    CURRENT = "current"
    ODD = "odd"
    EVEN = "even"
    CUSTOM = "custom"


WATERMARK_FONT_OPTIONS: list[tuple[str, str]] = [
    ("Helvetica Bold", "hebo"),
    ("Helvetica", "helv"),
    ("Times Bold", "tibo"),
    ("Times Roman", "tiro"),
    ("Courier Bold", "cobo"),
    ("Courier", "cour"),
]


@dataclass(frozen=True)
class WatermarkConfig:
    """Configuration snapshot describing a Text or Image/Logo PDF watermark."""

    watermark_type: WatermarkType = WatermarkType.TEXT
    # Text options
    text: str = "CONFIDENTIAL"
    font_name: str = "hebo"
    font_size: float = 54.0
    color: tuple[float, float, float] = (0.55, 0.55, 0.55)
    # Image options
    image_bytes: bytes = b""
    image_scale: float = 0.35
    remove_white_background: bool = False
    # Shared appearance & placement
    opacity: float = 0.28
    rotation: float = -45.0
    position: WatermarkPosition = WatermarkPosition.CENTER
    layer: WatermarkLayer = WatermarkLayer.IN_FRONT
    tile_spacing: float = 140.0
    # Page scope
    page_scope: WatermarkPageScope = WatermarkPageScope.ALL
    page_range_text: str = ""
    current_page: int = 0


def parse_watermark_page_ranges(range_text: str, total_pages: int) -> list[int]:
    """
    Parse a 1-based page range string such as '1-3, 5' into a sorted list of
    unique 0-based page indices within `0 .. total_pages - 1`.
    Raises ValueError on malformed tokens or if no valid pages match.
    """
    if total_pages <= 0:
        return []
    cleaned = (range_text or "").strip()
    if not cleaned:
        raise ValueError("Please enter a page range (e.g. 1-3, 5).")

    indices: set[int] = set()
    for part in cleaned.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            pieces = token.split("-", 1)
            if not pieces[0].strip() or not pieces[1].strip():
                raise ValueError(f"Invalid page range '{token}'.")
            start_1 = int(pieces[0].strip())
            end_1 = int(pieces[1].strip())
            if start_1 <= 0 or end_1 <= 0:
                raise ValueError("Page numbers must be 1 or greater.")
            if start_1 > end_1:
                start_1, end_1 = end_1, start_1
            if start_1 > total_pages:
                continue
            s0 = max(0, start_1 - 1)
            e0 = min(total_pages - 1, end_1 - 1)
            for idx in range(s0, e0 + 1):
                indices.add(idx)
        else:
            p1 = int(token)
            if p1 <= 0:
                raise ValueError("Page numbers must be 1 or greater.")
            if p1 <= total_pages:
                indices.add(p1 - 1)

    if not indices:
        raise ValueError(
            f"None of the specified pages fall within 1-{total_pages}."
        )
    return sorted(indices)


@dataclass(frozen=True)
class _PreparedImage:
    png_bytes: bytes
    orig_width: int
    orig_height: int
    rot_width: int
    rot_height: int


class WatermarkEngine:
    """Applies Text and Image/Logo watermarks to in-memory PDF byte buffers."""

    @staticmethod
    def resolve_target_pages(total_pages: int, config: WatermarkConfig) -> list[int]:
        """Resolve ordered 0-based page indices matching `config.page_scope`."""
        if total_pages <= 0:
            return []
        scope = config.page_scope
        if scope == WatermarkPageScope.ALL:
            return list(range(total_pages))
        if scope == WatermarkPageScope.CURRENT:
            idx = max(0, min(int(config.current_page), total_pages - 1))
            return [idx]
        if scope == WatermarkPageScope.ODD:
            return [i for i in range(total_pages) if (i + 1) % 2 == 1]
        if scope == WatermarkPageScope.EVEN:
            return [i for i in range(total_pages) if (i + 1) % 2 == 0]
        if scope == WatermarkPageScope.CUSTOM:
            return parse_watermark_page_ranges(config.page_range_text, total_pages)
        return list(range(total_pages))

    @staticmethod
    def _remove_white_background_pil(img: Image.Image, threshold: int = 235) -> Image.Image:
        """Convert near-white pixels to transparent alpha with smooth edge feathering."""
        rgba = img.convert("RGBA")
        pixels = list(
            rgba.get_flattened_data()
            if hasattr(rgba, "get_flattened_data")
            else rgba.getdata()
        )
        cleaned: list[tuple[int, int, int, int]] = []
        feather_band = 35.0
        for r, g, b, a in pixels:
            if a == 0:
                cleaned.append((r, g, b, 0))
                continue
            lum = (r * 299 + g * 587 + b * 114) // 1000
            if lum >= threshold:
                cleaned.append((255, 255, 255, 0))
            elif lum >= threshold - int(feather_band):
                scale = (threshold - lum) / feather_band
                new_a = max(0, min(255, int(a * scale)))
                cleaned.append((r, g, b, new_a))
            else:
                cleaned.append((r, g, b, a))
        out = Image.new("RGBA", rgba.size)
        out.putdata(cleaned)
        return out

    @classmethod
    def _prepare_image(cls, config: WatermarkConfig) -> _PreparedImage:
        """Decode image bytes, apply optional background removal, opacity, and rotation."""
        if not config.image_bytes:
            raise ValueError("Please select an image file for the image watermark.")

        with Image.open(io.BytesIO(config.image_bytes)) as src:
            rgba = src.convert("RGBA")

        if config.remove_white_background:
            rgba = cls._remove_white_background_pil(rgba)

        orig_w, orig_h = rgba.size
        if orig_w <= 0 or orig_h <= 0:
            raise ValueError("Selected image has invalid dimensions.")

        # Avoid excessively huge bitmaps slowing down preview & PDF size
        max_dim = 1600
        if max(orig_w, orig_h) > max_dim:
            ratio = max_dim / float(max(orig_w, orig_h))
            rgba = rgba.resize(
                (max(1, int(orig_w * ratio)), max(1, int(orig_h * ratio))),
                Image.Resampling.LANCZOS,
            )
            orig_w, orig_h = rgba.size

        opacity = max(0.05, min(1.0, float(config.opacity)))
        if opacity < 0.999:
            r_ch, g_ch, b_ch, a_ch = rgba.split()
            a_ch = a_ch.point(lambda p: int(round(p * opacity)))
            rgba = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_ch))

        angle = float(config.rotation)
        if abs(angle) > 1e-3:
            # PIL rotates counter-clockwise for positive angles; negate so it matches fitz.Matrix(angle)
            rgba = rgba.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=True)

        rot_w, rot_h = rgba.size
        out_buf = io.BytesIO()
        rgba.save(out_buf, format="PNG")
        return _PreparedImage(
            png_bytes=out_buf.getvalue(),
            orig_width=orig_w,
            orig_height=orig_h,
            rot_width=rot_w,
            rot_height=rot_h,
        )

    @staticmethod
    def _rotated_box_extents(width: float, height: float, angle_deg: float) -> tuple[float, float]:
        rad = math.radians(abs(angle_deg))
        cos_a = abs(math.cos(rad))
        sin_a = abs(math.sin(rad))
        return (width * cos_a + height * sin_a, width * sin_a + height * cos_a)

    @classmethod
    def _compute_anchors(
        cls,
        page_w: float,
        page_h: float,
        item_w: float,
        item_h: float,
        config: WatermarkConfig,
    ) -> list[tuple[float, float]]:
        position = config.position
        if position == WatermarkPosition.CENTER:
            return [(page_w / 2.0, page_h / 2.0)]

        if position == WatermarkPosition.TILE:
            spacing = max(40.0, float(config.tile_spacing))
            step_x = max(70.0, item_w * 0.85 + spacing * 0.65)
            step_y = max(70.0, item_h * 0.85 + spacing * 0.65)

            cx0 = page_w / 2.0
            cy0 = page_h / 2.0
            cols = int(math.ceil((page_w / 2.0 + item_w) / step_x)) + 1
            rows = int(math.ceil((page_h / 2.0 + item_h) / step_y)) + 1

            anchors: list[tuple[float, float]] = []
            for r in range(-rows, rows + 1):
                y = cy0 + r * step_y
                if y < -item_h or y > page_h + item_h:
                    continue
                row_offset = (step_x * 0.5) if (r % 2 != 0) else 0.0
                for c in range(-cols, cols + 1):
                    x = cx0 + c * step_x + row_offset
                    if x < -item_w or x > page_w + item_w:
                        continue
                    anchors.append((x, y))
            return anchors or [(cx0, cy0)]

        margin = max(24.0, min(page_w, page_h) * 0.06)
        half_w = min(item_w / 2.0, max(12.0, (page_w - 2.0 * margin) / 2.0))
        half_h = min(item_h / 2.0, max(12.0, (page_h - 2.0 * margin) / 2.0))

        left_x = margin + half_w
        mid_x = page_w / 2.0
        right_x = page_w - margin - half_w

        top_y = margin + half_h
        bottom_y = page_h - margin - half_h

        mapping = {
            WatermarkPosition.TOP_LEFT: (left_x, top_y),
            WatermarkPosition.TOP_CENTER: (mid_x, top_y),
            WatermarkPosition.TOP_RIGHT: (right_x, top_y),
            WatermarkPosition.BOTTOM_LEFT: (left_x, bottom_y),
            WatermarkPosition.BOTTOM_CENTER: (mid_x, bottom_y),
            WatermarkPosition.BOTTOM_RIGHT: (right_x, bottom_y),
        }
        return [mapping.get(position, (mid_x, page_h / 2.0))]

    @classmethod
    def _apply_text_to_page(cls, page: fitz.Page, config: WatermarkConfig) -> None:
        raw_text = config.text or ""
        lines = [ln for ln in raw_text.splitlines()]
        if not any(ln.strip() for ln in lines):
            raise ValueError("Please enter watermark text before applying.")

        font_name = config.font_name or "hebo"
        font_size = max(6.0, min(300.0, float(config.font_size)))
        opacity = max(0.05, min(1.0, float(config.opacity)))
        angle = float(config.rotation)
        color = tuple(max(0.0, min(1.0, float(c))) for c in config.color[:3])
        overlay = config.layer == WatermarkLayer.IN_FRONT

        line_widths = [
            fitz.get_text_length(ln, fontname=font_name, fontsize=font_size) if ln else 0.0
            for ln in lines
        ]
        max_w = max(line_widths) if line_widths else font_size
        line_height = font_size * 1.25
        block_h = font_size + max(0, len(lines) - 1) * line_height
        ext_w, ext_h = cls._rotated_box_extents(max_w, block_h, angle)

        anchors = cls._compute_anchors(
            page.rect.width,
            page.rect.height,
            ext_w,
            ext_h,
            config,
        )

        shape = page.new_shape()
        mat = fitz.Matrix(angle)
        for cx, cy in anchors:
            pivot = fitz.Point(cx, cy)
            first_baseline_y = cy - ((len(lines) - 1) * line_height) / 2.0 + font_size * 0.35
            for idx, ln in enumerate(lines):
                if not ln:
                    continue
                lw = line_widths[idx]
                pt = fitz.Point(cx - lw / 2.0, first_baseline_y + idx * line_height)
                shape.insert_text(
                    pt,
                    ln,
                    fontsize=font_size,
                    fontname=font_name,
                    color=color,
                    fill_opacity=opacity,
                    morph=(pivot, mat),
                )
        shape.commit(overlay=overlay)

    @classmethod
    def _apply_image_to_page(
        cls,
        page: fitz.Page,
        config: WatermarkConfig,
        prepared: _PreparedImage,
    ) -> None:
        page_w = page.rect.width
        page_h = page.rect.height
        scale = max(0.05, min(1.0, float(config.image_scale)))
        overlay = config.layer == WatermarkLayer.IN_FRONT

        ref_dim = min(page_w, page_h)
        target_base_w = ref_dim * scale
        pt_per_px = target_base_w / float(prepared.orig_width)
        draw_w = max(8.0, prepared.rot_width * pt_per_px)
        draw_h = max(8.0, prepared.rot_height * pt_per_px)

        anchors = cls._compute_anchors(page_w, page_h, draw_w, draw_h, config)
        for cx, cy in anchors:
            rect = fitz.Rect(
                cx - draw_w / 2.0,
                cy - draw_h / 2.0,
                cx + draw_w / 2.0,
                cy + draw_h / 2.0,
            )
            clipped = rect & page.rect
            if clipped.is_empty:
                continue
            page.insert_image(
                rect,
                stream=prepared.png_bytes,
                keep_proportion=True,
                overlay=overlay,
            )

    @classmethod
    def apply_watermark(
        cls,
        pdf_bytes: bytes,
        config: WatermarkConfig,
    ) -> tuple[bytes, list[int]]:
        """
        Apply the configured Text or Image/Logo watermark to `pdf_bytes`.
        Returns `(updated_pdf_bytes, affected_page_indices)`.
        """
        if not pdf_bytes:
            return pdf_bytes, []

        prepared_img: Optional[_PreparedImage] = None
        if config.watermark_type == WatermarkType.IMAGE:
            prepared_img = cls._prepare_image(config)
        else:
            if not (config.text or "").strip():
                raise ValueError("Please enter watermark text before applying.")

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            target_pages = cls.resolve_target_pages(len(doc), config)
            if not target_pages:
                return pdf_bytes, []

            for page_idx in target_pages:
                page = doc[page_idx]
                if config.watermark_type == WatermarkType.IMAGE and prepared_img is not None:
                    cls._apply_image_to_page(page, config, prepared_img)
                else:
                    cls._apply_text_to_page(page, config)

            return doc.tobytes(garbage=2, deflate=True), target_pages

    @classmethod
    def render_preview_page(
        cls,
        pdf_bytes: bytes,
        page_index: int,
        config: WatermarkConfig,
        zoom: float = 0.65,
        dpr: float = 1.0,
    ) -> tuple[QImage, bool]:
        """
        Render a live WYSIWYG preview of `page_index` with `config` applied if that
        page falls inside `resolve_target_pages`.
        Returns `(preview_qimage, page_will_be_watermarked)`.
        """
        if not pdf_bytes:
            return QImage(), False

        with fitz.open(stream=pdf_bytes, filetype="pdf") as src_doc:
            total = len(src_doc)
            if total == 0:
                return QImage(), False
            clamped_idx = max(0, min(int(page_index), total - 1))

            try:
                targets = cls.resolve_target_pages(total, config)
                is_targeted = clamped_idx in targets
            except ValueError:
                is_targeted = False

            with fitz.open() as single_doc:
                single_doc.insert_pdf(src_doc, from_page=clamped_idx, to_page=clamped_idx)
                single_bytes = single_doc.tobytes()

        if is_targeted:
            try:
                single_cfg = WatermarkConfig(
                    watermark_type=config.watermark_type,
                    text=config.text,
                    font_name=config.font_name,
                    font_size=config.font_size,
                    color=config.color,
                    image_bytes=config.image_bytes,
                    image_scale=config.image_scale,
                    remove_white_background=config.remove_white_background,
                    opacity=config.opacity,
                    rotation=config.rotation,
                    position=config.position,
                    layer=config.layer,
                    tile_spacing=config.tile_spacing,
                    page_scope=WatermarkPageScope.ALL,
                    page_range_text="",
                    current_page=0,
                )
                watermarked_bytes, _ = cls.apply_watermark(single_bytes, single_cfg)
                return (
                    MuPDFEngine.render_page(watermarked_bytes, 0, zoom=zoom, dpr=dpr),
                    True,
                )
            except Exception:
                pass

        return MuPDFEngine.render_page(single_bytes, 0, zoom=zoom, dpr=dpr), is_targeted
