"""PDF compression engine powered by PyMuPDF image rewriting, font subsetting, and object-stream optimization."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import pymupdf as fitz


class CompressionPreset(str, Enum):
    """Preconfigured PDF compression profiles."""

    LOSSLESS = "lossless"
    BALANCED = "balanced"
    MAXIMUM = "maximum"
    CUSTOM = "custom"


@dataclass(frozen=True)
class CompressionOptions:
    """Parameters governing PDF compression."""

    preset: CompressionPreset = CompressionPreset.BALANCED
    downsample_images: bool = True
    dpi_threshold: int = 180
    dpi_target: int = 150
    jpeg_quality: int = 75
    grayscale: bool = False
    subset_fonts: bool = True
    strip_thumbnails: bool = True
    strip_metadata: bool = False

    @classmethod
    def from_preset(cls, preset: CompressionPreset) -> "CompressionOptions":
        """Build recommended options for a given preset."""
        if preset == CompressionPreset.LOSSLESS:
            return cls(
                preset=CompressionPreset.LOSSLESS,
                downsample_images=False,
                dpi_threshold=300,
                dpi_target=300,
                jpeg_quality=90,
                grayscale=False,
                subset_fonts=True,
                strip_thumbnails=False,
                strip_metadata=False,
            )
        if preset == CompressionPreset.MAXIMUM:
            return cls(
                preset=CompressionPreset.MAXIMUM,
                downsample_images=True,
                dpi_threshold=120,
                dpi_target=96,
                jpeg_quality=55,
                grayscale=False,
                subset_fonts=True,
                strip_thumbnails=True,
                strip_metadata=False,
            )
        # Default / BALANCED (also starting template for CUSTOM)
        return cls(
            preset=preset,
            downsample_images=True,
            dpi_threshold=180,
            dpi_target=150,
            jpeg_quality=75,
            grayscale=False,
            subset_fonts=True,
            strip_thumbnails=True,
            strip_metadata=False,
        )


@dataclass(frozen=True)
class CompressionResult:
    """Outcome of compressing a PDF byte buffer."""

    compressed_bytes: bytes
    original_size: int
    compressed_size: int
    page_count: int
    used_original_fallback: bool = False

    @property
    def saved_bytes(self) -> int:
        return max(0, self.original_size - self.compressed_size)

    @property
    def reduction_percent(self) -> float:
        if self.original_size <= 0:
            return 0.0
        return (self.saved_bytes / float(self.original_size)) * 100.0


def format_byte_size(num_bytes: int) -> str:
    """Format a byte count into a human-readable string (B, KB, MB, GB)."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{int(num_bytes)} B"


class PDFCompressor:
    """Stateless helper that optimizes and compresses PDF documents in memory."""

    @staticmethod
    def compress(
        pdf_bytes: bytes,
        options: CompressionOptions | None = None,
    ) -> CompressionResult:
        """
        Compress `pdf_bytes` according to `options`.
        Guarantees the output is never larger than the input (unless metadata
        stripping or grayscale conversion was explicitly requested and changed content).
        """
        if not pdf_bytes:
            return CompressionResult(
                compressed_bytes=b"",
                original_size=0,
                compressed_size=0,
                page_count=0,
                used_original_fallback=False,
            )

        opts = options or CompressionOptions.from_preset(CompressionPreset.BALANCED)
        original_size = len(pdf_bytes)

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            page_count = len(doc)

            if opts.strip_metadata or opts.strip_thumbnails:
                doc.scrub(
                    attached_files=False,
                    clean_pages=False,
                    embedded_files=False,
                    hidden_text=False,
                    javascript=False,
                    metadata=opts.strip_metadata,
                    redactions=False,
                    redact_images=0,
                    remove_links=False,
                    reset_fields=False,
                    reset_responses=False,
                    thumbnails=opts.strip_thumbnails,
                    xml_metadata=opts.strip_metadata,
                )

            if opts.downsample_images:
                dpi_target = max(36, min(int(opts.dpi_target), 600))
                dpi_threshold = max(dpi_target, int(opts.dpi_threshold))
                quality = max(10, min(int(opts.jpeg_quality), 100))
                doc.rewrite_images(
                    dpi_threshold=dpi_threshold,
                    dpi_target=dpi_target,
                    quality=quality,
                    set_to_gray=bool(opts.grayscale),
                )
            elif opts.grayscale:
                # Convert colorspace to grayscale without downsampling images
                doc.rewrite_images(
                    dpi_threshold=100000,
                    dpi_target=0,
                    quality=max(10, min(int(opts.jpeg_quality), 100)),
                    set_to_gray=True,
                )

            if opts.subset_fonts:
                try:
                    doc.subset_fonts()
                except Exception:
                    # Some malformed embedded fonts cannot be subset; continue safely
                    pass

            candidate_bytes = doc.tobytes(
                garbage=4,
                clean=True,
                deflate=True,
                deflate_images=True,
                deflate_fonts=True,
                use_objstms=True,
            )

        # Only fall back to original bytes if compression grew the file and
        # no explicit content mutation (metadata removal / grayscale) was requested.
        allow_fallback = not opts.strip_metadata and not opts.grayscale
        if allow_fallback and len(candidate_bytes) >= original_size:
            return CompressionResult(
                compressed_bytes=pdf_bytes,
                original_size=original_size,
                compressed_size=original_size,
                page_count=page_count,
                used_original_fallback=True,
            )

        return CompressionResult(
            compressed_bytes=candidate_bytes,
            original_size=original_size,
            compressed_size=len(candidate_bytes),
            page_count=page_count,
            used_original_fallback=False,
        )
