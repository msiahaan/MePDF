"""Unit tests for PDFCompressor presets, custom options, size-regression fallback, and encrypted compressed save."""

from __future__ import annotations

import io
from pathlib import Path
from PIL import Image
import pymupdf as fitz
import pytest

from mepdf.core.compressor import (
    CompressionOptions,
    CompressionPreset,
    PDFCompressor,
    format_byte_size,
)
from mepdf.core.pikepdf_engine import EncryptionConfig, PasswordRequiredError, PikePDFEngine


def _make_image_heavy_pdf() -> bytes:
    """Create a 2-page PDF with high-resolution uncompressed-style color PNGs + text + metadata."""
    # Generate a detailed 1200x1200 RGB image (non-flat gradient so PNG is large)
    img = Image.new("RGB", (1200, 1200))
    pixels = img.load()
    for y in range(1200):
        for x in range(1200):
            pixels[x, y] = ((x * 3 + y) % 256, (y * 5 + x) % 256, ((x ^ y) * 2) % 256)
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    png_bytes = img_buf.getvalue()

    with fitz.open() as doc:
        doc.set_metadata({"title": "Quarterly Report", "author": "MePDF Test Suite"})
        for idx in range(2):
            page = doc.new_page(width=595.0, height=842.0)
            page.insert_text(
                fitz.Point(50, 60),
                f"Compression Test Page {idx + 1}: Preserved Text Content",
                fontsize=14,
            )
            # Insert 1200x1200 image into 300x300 pt (~288 DPI)
            page.insert_image(fitz.Rect(50, 100, 350, 400), stream=png_bytes)
        return doc.tobytes(garbage=0, deflate=False)


def test_format_byte_size() -> None:
    assert format_byte_size(512) == "512 B"
    assert format_byte_size(2048) == "2.00 KB"
    assert format_byte_size(3 * 1024 * 1024) == "3.00 MB"


def test_compression_presets_reduce_image_heavy_pdf_and_preserve_text() -> None:
    raw_pdf = _make_image_heavy_pdf()

    res_lossless = PDFCompressor.compress(
        raw_pdf, CompressionOptions.from_preset(CompressionPreset.LOSSLESS)
    )
    res_balanced = PDFCompressor.compress(
        raw_pdf, CompressionOptions.from_preset(CompressionPreset.BALANCED)
    )
    res_maximum = PDFCompressor.compress(
        raw_pdf, CompressionOptions.from_preset(CompressionPreset.MAXIMUM)
    )

    assert res_lossless.page_count == 2
    assert res_balanced.page_count == 2
    assert res_maximum.page_count == 2

    # Balanced and Maximum should achieve substantial reduction over raw PNG-embedded PDF
    assert res_lossless.compressed_size <= res_lossless.original_size
    assert res_balanced.compressed_size < res_lossless.compressed_size
    assert res_maximum.compressed_size <= res_balanced.compressed_size
    assert res_balanced.reduction_percent > 50.0
    assert res_maximum.reduction_percent > 70.0

    # Verify text remains intact after compression
    with fitz.open(stream=res_maximum.compressed_bytes, filetype="pdf") as out_doc:
        assert len(out_doc) == 2
        assert "Preserved Text Content" in out_doc[0].get_text("text")
        assert "Compression Test Page 2" in out_doc[1].get_text("text")


def test_custom_compression_grayscale_and_metadata_scrub() -> None:
    raw_pdf = _make_image_heavy_pdf()
    opts = CompressionOptions(
        preset=CompressionPreset.CUSTOM,
        downsample_images=True,
        dpi_threshold=150,
        dpi_target=100,
        jpeg_quality=60,
        grayscale=True,
        subset_fonts=True,
        strip_thumbnails=True,
        strip_metadata=True,
    )
    result = PDFCompressor.compress(raw_pdf, opts)
    assert result.compressed_size < result.original_size

    meta = PikePDFEngine.get_metadata(result.compressed_bytes)
    assert meta.get("Title", "") == ""
    assert meta.get("Author", "") == ""


def test_size_regression_fallback_never_grows_already_optimized_pdf() -> None:
    # Build a tiny minimal PDF that is already maximally deflated
    with fitz.open() as doc:
        page = doc.new_page(width=200, height=200)
        page.insert_text(fitz.Point(20, 40), "Tiny", fontsize=10)
        tiny_pdf = doc.tobytes(
            garbage=4,
            clean=True,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            use_objstms=True,
        )

    res = PDFCompressor.compress(
        tiny_pdf, CompressionOptions.from_preset(CompressionPreset.LOSSLESS)
    )
    assert res.compressed_size <= len(tiny_pdf)


def test_save_compressed_pdf_with_and_without_encryption(tmp_path: Path) -> None:
    raw_pdf = _make_image_heavy_pdf()
    result = PDFCompressor.compress(
        raw_pdf, CompressionOptions.from_preset(CompressionPreset.BALANCED)
    )

    # 1. Unencrypted direct save preserves exact byte size
    plain_path = tmp_path / "doc_compressed.pdf"
    PikePDFEngine.save_pdf_file(
        result.compressed_bytes,
        str(plain_path),
        encryption=EncryptionConfig(enabled=False),
        optimize_streams=True,
    )
    assert plain_path.stat().st_size == result.compressed_size

    # 2. Encrypted save preserves AES-256 protection while staying compact
    enc_path = tmp_path / "doc_compressed_enc.pdf"
    enc_cfg = EncryptionConfig(enabled=True, user_password="secret", owner_password="owner")
    PikePDFEngine.save_pdf_file(
        result.compressed_bytes,
        str(enc_path),
        encryption=enc_cfg,
        optimize_streams=True,
    )
    assert enc_path.stat().st_size < result.original_size

    with pytest.raises(PasswordRequiredError):
        PikePDFEngine.open_pdf_file(str(enc_path), password="")

    opened_bytes, was_encrypted = PikePDFEngine.open_pdf_file(str(enc_path), password="secret")
    assert was_encrypted is True
    assert len(opened_bytes) > 0
