"""Unit and integration tests for PrintService (page resolution, PDF rendering, orientation, grayscale, cancel)."""

from __future__ import annotations

from pathlib import Path
import pymupdf as fitz
import pytest
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication

from mepdf.core.print_service import PrintService


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_mixed_orientation_pdf() -> bytes:
    """Create a 3-page PDF: Page 1 Portrait, Page 2 Landscape, Page 3 Portrait."""
    with fitz.open() as doc:
        p1 = doc.new_page(width=595.0, height=842.0)  # A4 Portrait
        p1.insert_text(fitz.Point(60, 100), "Page 1 Portrait", fontsize=18)

        p2 = doc.new_page(width=842.0, height=595.0)  # A4 Landscape
        p2.insert_text(fitz.Point(60, 100), "Page 2 Landscape", fontsize=18)

        p3 = doc.new_page(width=595.0, height=842.0)  # A4 Portrait
        p3.insert_text(fitz.Point(60, 100), "Page 3 Portrait", fontsize=18)
        return doc.tobytes()


def test_resolve_page_indices_ranges_order_and_copies(qapp) -> None:
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)

    # AllPages
    printer.setPrintRange(QPrinter.PrintRange.AllPages)
    assert PrintService.resolve_page_indices(4, 1, printer) == [0, 1, 2, 3]

    # CurrentPage
    printer.setPrintRange(QPrinter.PrintRange.CurrentPage)
    assert PrintService.resolve_page_indices(4, 2, printer) == [2]

    # PageRange (1-based inclusive)
    printer.setPrintRange(QPrinter.PrintRange.PageRange)
    printer.setFromTo(2, 3)
    assert PrintService.resolve_page_indices(4, 0, printer) == [1, 2]

    # LastPageFirst
    printer.setPageOrder(QPrinter.PageOrder.LastPageFirst)
    assert PrintService.resolve_page_indices(4, 0, printer) == [2, 1]

    # Software multiple copies (PdfFormat printer does not natively duplicate copies)
    printer.setPageOrder(QPrinter.PageOrder.FirstPageFirst)
    printer.setCopyCount(2)
    printer.setCollateCopies(True)
    if not printer.supportsMultipleCopies():
        assert PrintService.resolve_page_indices(4, 0, printer) == [1, 2, 1, 2]
        printer.setCollateCopies(False)
        assert PrintService.resolve_page_indices(4, 0, printer) == [1, 1, 2, 2]


def test_render_to_printer_all_pages_and_mixed_orientation(tmp_path: Path, qapp) -> None:
    pdf_bytes = _make_mixed_orientation_pdf()
    out_pdf = tmp_path / "printed_all.pdf"

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(out_pdf))
    printer.setPrintRange(QPrinter.PrintRange.AllPages)

    progress_events: list[tuple[int, int]] = []
    ok = PrintService.render_to_printer(
        pdf_bytes,
        printer,
        current_page=0,
        progress_callback=lambda done, total: (progress_events.append((done, total)) or True),
    )

    assert ok is True
    assert out_pdf.exists()
    assert out_pdf.stat().st_size > 1000
    assert progress_events[-1] == (3, 3)

    with fitz.open(str(out_pdf)) as printed_doc:
        assert len(printed_doc) == 3
        # Page 1 portrait, Page 2 landscape, Page 3 portrait
        assert printed_doc[0].rect.height > printed_doc[0].rect.width
        assert printed_doc[1].rect.width > printed_doc[1].rect.height
        assert printed_doc[2].rect.height > printed_doc[2].rect.width


def test_render_to_printer_page_range_and_grayscale(tmp_path: Path, qapp) -> None:
    pdf_bytes = _make_mixed_orientation_pdf()
    out_pdf = tmp_path / "printed_range_gray.pdf"

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(out_pdf))
    printer.setPrintRange(QPrinter.PrintRange.PageRange)
    printer.setFromTo(2, 2)
    printer.setColorMode(QPrinter.ColorMode.GrayScale)

    ok = PrintService.render_to_printer(pdf_bytes, printer, current_page=0)
    assert ok is True
    assert out_pdf.exists()

    with fitz.open(str(out_pdf)) as printed_doc:
        assert len(printed_doc) == 1
        assert printed_doc[0].rect.width > printed_doc[0].rect.height


def test_render_to_printer_cancellation_aborts_job(tmp_path: Path, qapp) -> None:
    pdf_bytes = _make_mixed_orientation_pdf()
    out_pdf = tmp_path / "printed_canceled.pdf"

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(out_pdf))

    # Cancel before page 2
    ok = PrintService.render_to_printer(
        pdf_bytes,
        printer,
        progress_callback=lambda done, _total: done < 1,
    )
    assert ok is False
