"""Unit tests for WatermarkEngine (Text & Image watermarks, tiling, page scopes, rotated pages, Undo/Redo)."""

from __future__ import annotations

import io

from PIL import Image
import pymupdf as fitz
import pytest

from mepdf.core.document_controller import PDFDocumentController
from mepdf.core.mupdf_engine import MuPDFEngine
from mepdf.core.pikepdf_engine import PikePDFEngine
from mepdf.core.watermark import (
    WatermarkConfig,
    WatermarkEngine,
    WatermarkLayer,
    WatermarkPageScope,
    WatermarkPosition,
    WatermarkType,
    parse_watermark_page_ranges,
)


def _make_sample_logo_png(white_bg: bool = False) -> bytes:
    bg = (255, 255, 255, 255) if white_bg else (0, 0, 0, 0)
    img = Image.new("RGBA", (120, 60), bg)
    for y in range(15, 45):
        for x in range(20, 100):
            img.putpixel((x, y), (220, 38, 38, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_parse_watermark_page_ranges_and_scopes() -> None:
    assert parse_watermark_page_ranges("1-2, 4, 2", 5) == [0, 1, 3]
    assert parse_watermark_page_ranges("3-1", 4) == [0, 1, 2]

    with pytest.raises(ValueError):
        parse_watermark_page_ranges("", 5)
    with pytest.raises(ValueError):
        parse_watermark_page_ranges("0", 5)
    with pytest.raises(ValueError):
        parse_watermark_page_ranges("99", 3)
    with pytest.raises(ValueError):
        parse_watermark_page_ranges("abc", 3)

    assert WatermarkEngine.resolve_target_pages(
        4, WatermarkConfig(page_scope=WatermarkPageScope.ALL)
    ) == [0, 1, 2, 3]
    assert WatermarkEngine.resolve_target_pages(
        4, WatermarkConfig(page_scope=WatermarkPageScope.CURRENT, current_page=2)
    ) == [2]
    assert WatermarkEngine.resolve_target_pages(
        5, WatermarkConfig(page_scope=WatermarkPageScope.ODD)
    ) == [0, 2, 4]
    assert WatermarkEngine.resolve_target_pages(
        5, WatermarkConfig(page_scope=WatermarkPageScope.EVEN)
    ) == [1, 3]


def test_text_watermark_rotation_tiling_layer_and_scope(qapp) -> None:
    pdf_bytes = MuPDFEngine.create_sample_pdf(num_pages=3)
    cfg = WatermarkConfig(
        watermark_type=WatermarkType.TEXT,
        text="TOP SECRET\nDO NOT SHARE",
        font_name="hebo",
        font_size=42.0,
        color=(0.8, 0.1, 0.1),
        opacity=0.35,
        rotation=-45.0,
        position=WatermarkPosition.TILE,
        layer=WatermarkLayer.BEHIND,
        tile_spacing=130.0,
        page_scope=WatermarkPageScope.ODD,
    )
    out_bytes, affected = WatermarkEngine.apply_watermark(pdf_bytes, cfg)
    assert affected == [0, 2]

    # Targeted pages contain watermark text; skipped page 2 (index 1) does not
    assert "TOP SECRET" in MuPDFEngine.extract_page_text(out_bytes, 0)
    assert "TOP SECRET" not in MuPDFEngine.extract_page_text(out_bytes, 1)
    assert "TOP SECRET" in MuPDFEngine.extract_page_text(out_bytes, 2)

    # Rendered pixels on page 0 must visually differ from original
    orig_img = MuPDFEngine.render_page(pdf_bytes, 0, zoom=0.75)
    wm_img = MuPDFEngine.render_page(out_bytes, 0, zoom=0.75)
    assert orig_img != wm_img


def test_image_watermark_with_white_bg_removal_and_rotated_page(qapp) -> None:
    base_bytes = MuPDFEngine.create_sample_pdf(num_pages=2)
    rotated_bytes = PikePDFEngine.rotate_pages(base_bytes, [0], 90)
    logo_bytes = _make_sample_logo_png(white_bg=True)

    cfg = WatermarkConfig(
        watermark_type=WatermarkType.IMAGE,
        image_bytes=logo_bytes,
        image_scale=0.35,
        remove_white_background=True,
        opacity=0.45,
        rotation=30.0,
        position=WatermarkPosition.BOTTOM_RIGHT,
        layer=WatermarkLayer.IN_FRONT,
        page_scope=WatermarkPageScope.CUSTOM,
        page_range_text="1",
    )

    prepared = WatermarkEngine._prepare_image(cfg)
    with Image.open(io.BytesIO(prepared.png_bytes)) as prepared_pil:
        # Corners of rotated expanded canvas & removed white background should be transparent
        assert prepared_pil.getpixel((0, 0))[3] == 0

    out_bytes, affected = WatermarkEngine.apply_watermark(rotated_bytes, cfg)
    assert affected == [0]

    with fitz.open(stream=out_bytes, filetype="pdf") as doc:
        assert len(doc[0].get_images()) >= 1
        assert len(doc[1].get_images()) == 0


def test_watermark_preview_and_controller_undo_redo(qapp) -> None:
    pdf_bytes = MuPDFEngine.create_sample_pdf(num_pages=3)
    ctrl = PDFDocumentController()
    ctrl.load_from_bytes(pdf_bytes, title="report.pdf")

    cfg = WatermarkConfig(
        watermark_type=WatermarkType.TEXT,
        text="INTERNAL DRAFT",
        page_scope=WatermarkPageScope.CUSTOM,
        page_range_text="1, 3",
    )

    img_p0, targeted_p0 = WatermarkEngine.render_preview_page(pdf_bytes, 0, cfg)
    assert not img_p0.isNull()
    assert targeted_p0 is True

    img_p1, targeted_p1 = WatermarkEngine.render_preview_page(pdf_bytes, 1, cfg)
    assert not img_p1.isNull()
    assert targeted_p1 is False

    count = ctrl.apply_watermark(cfg)
    assert count == 2
    assert ctrl.is_modified is True
    assert "INTERNAL DRAFT" in MuPDFEngine.extract_page_text(ctrl.pdf_bytes, 0)
    assert "INTERNAL DRAFT" not in MuPDFEngine.extract_page_text(ctrl.pdf_bytes, 1)

    ctrl.undo_stack.undo()
    assert "INTERNAL DRAFT" not in MuPDFEngine.extract_page_text(ctrl.pdf_bytes, 0)
    assert ctrl.is_modified is False

    ctrl.undo_stack.redo()
    assert "INTERNAL DRAFT" in MuPDFEngine.extract_page_text(ctrl.pdf_bytes, 0)
    assert ctrl.is_modified is True
