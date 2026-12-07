"""Native PDF printing and print preview service powered by PySide6.QtPrintSupport and PyMuPDF."""

from __future__ import annotations

from typing import Callable, Optional
import pymupdf as fitz
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPageLayout, QPainter
from PySide6.QtPrintSupport import (
    QAbstractPrintDialog,
    QPrintDialog,
    QPrintPreviewDialog,
    QPrinter,
)
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog, QWidget


class PrintService:
    """Renders in-memory PDF bytes to a QPrinter with native print dialog and preview support."""

    MIN_RENDER_DPI = 150
    MAX_RENDER_DPI = 300

    @staticmethod
    def resolve_page_indices(
        total_pages: int,
        current_page: int,
        printer: QPrinter,
    ) -> list[int]:
        """
        Compute the ordered list of 0-based page indices to send to `printer`,
        honoring PrintRange, PageOrder, and software copy duplication when the
        print driver does not support native multiple copies.
        """
        if total_pages <= 0:
            return []

        clamped_current = max(0, min(int(current_page), total_pages - 1))
        print_range = printer.printRange()

        if print_range == QPrinter.PrintRange.CurrentPage:
            base_pages = [clamped_current]
        elif print_range == QPrinter.PrintRange.PageRange:
            from_p = printer.fromPage()
            to_p = printer.toPage()
            if from_p <= 0:
                from_p = 1
            if to_p <= 0 or to_p > total_pages:
                to_p = total_pages
            if from_p > to_p:
                from_p, to_p = to_p, from_p
            start_idx = max(0, min(from_p - 1, total_pages - 1))
            end_idx = max(start_idx, min(to_p - 1, total_pages - 1))
            base_pages = list(range(start_idx, end_idx + 1))
        else:
            base_pages = list(range(total_pages))

        if printer.pageOrder() == QPrinter.PageOrder.LastPageFirst:
            base_pages.reverse()

        copies = max(1, int(printer.copyCount()))
        if copies > 1 and not printer.supportsMultipleCopies():
            if printer.collateCopies():
                return base_pages * copies
            expanded: list[int] = []
            for p_idx in base_pages:
                expanded.extend([p_idx] * copies)
            return expanded

        return base_pages

    @classmethod
    def render_to_printer(
        cls,
        pdf_bytes: bytes,
        printer: QPrinter,
        current_page: int = 0,
        progress_callback: Optional[Callable[[int, int], bool]] = None,
    ) -> bool:
        """
        Render the selected pages from `pdf_bytes` directly onto `printer`.
        Returns True if printing completed, False if empty, failed, or canceled.
        """
        if not pdf_bytes:
            return False

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            total_doc_pages = len(doc)
            page_indices = cls.resolve_page_indices(total_doc_pages, current_page, printer)
            if not page_indices:
                return False

            printer_dpi = printer.resolution() or 300
            render_dpi = min(max(int(printer_dpi), cls.MIN_RENDER_DPI), cls.MAX_RENDER_DPI)
            scale = render_dpi / 72.0
            mat = fitz.Matrix(scale, scale)

            is_grayscale = printer.colorMode() == QPrinter.ColorMode.GrayScale
            colorspace = fitz.csGRAY if is_grayscale else fitz.csRGB
            img_format = (
                QImage.Format.Format_Grayscale8
                if is_grayscale
                else QImage.Format.Format_RGB888
            )

            # Set initial page orientation before starting the QPainter
            first_page = doc[page_indices[0]]
            first_orient = (
                QPageLayout.Orientation.Landscape
                if first_page.rect.width > first_page.rect.height
                else QPageLayout.Orientation.Portrait
            )
            printer.setPageOrientation(first_orient)

            painter = QPainter()
            if not painter.begin(printer):
                return False

            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

            total_jobs = len(page_indices)
            try:
                for step_idx, page_idx in enumerate(page_indices):
                    if progress_callback is not None:
                        keep_going = progress_callback(step_idx, total_jobs)
                        if not keep_going:
                            painter.end()
                            printer.abort()
                            return False

                    page = doc[page_idx]
                    orient = (
                        QPageLayout.Orientation.Landscape
                        if page.rect.width > page.rect.height
                        else QPageLayout.Orientation.Portrait
                    )
                    if step_idx > 0:
                        printer.setPageOrientation(orient)
                        if not printer.newPage():
                            painter.end()
                            return False

                    pix = page.get_pixmap(
                        matrix=mat,
                        colorspace=colorspace,
                        alpha=False,
                        annots=True,
                    )
                    img = QImage(
                        pix.samples,
                        pix.width,
                        pix.height,
                        pix.stride,
                        img_format,
                    ).copy()

                    page_rect = printer.pageRect(QPrinter.Unit.DevicePixel)
                    if img.isNull() or page_rect.width() <= 0 or page_rect.height() <= 0:
                        continue

                    scale_x = page_rect.width() / img.width()
                    scale_y = page_rect.height() / img.height()
                    fit_scale = min(scale_x, scale_y)
                    draw_w = img.width() * fit_scale
                    draw_h = img.height() * fit_scale
                    draw_x = (page_rect.width() - draw_w) / 2.0
                    draw_y = (page_rect.height() - draw_h) / 2.0

                    target_rect = QRectF(draw_x, draw_y, draw_w, draw_h)
                    source_rect = QRectF(0.0, 0.0, float(img.width()), float(img.height()))
                    painter.drawImage(target_rect, img, source_rect)

                if progress_callback is not None:
                    progress_callback(total_jobs, total_jobs)
            finally:
                if painter.isActive():
                    painter.end()

        return True

    @classmethod
    def _configure_printer(cls, title: str) -> QPrinter:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(title or "MePDF Document")
        return printer

    @classmethod
    def print_document(
        cls,
        parent: QWidget,
        pdf_bytes: bytes,
        title: str,
        current_page: int = 0,
    ) -> bool:
        """Show the native OS print dialog and print the active PDF document."""
        if not pdf_bytes:
            return False

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            total_pages = len(doc)
        if total_pages == 0:
            return False

        printer = cls._configure_printer(title)
        dialog = QPrintDialog(printer, parent)
        dialog.setWindowTitle(f"Print — {title}")
        dialog.setOptions(
            QAbstractPrintDialog.PrintDialogOption.PrintToFile
            | QAbstractPrintDialog.PrintDialogOption.PrintPageRange
            | QAbstractPrintDialog.PrintDialogOption.PrintCurrentPage
            | QAbstractPrintDialog.PrintDialogOption.PrintCollateCopies
            | QAbstractPrintDialog.PrintDialogOption.PrintShowPageSize
        )
        dialog.setMinMax(1, total_pages)
        dialog.setFromTo(1, total_pages)

        if dialog.exec() != QPrintDialog.DialogCode.Accepted:
            return False

        progress = QProgressDialog(
            "Preparing pages for printing...",
            "Cancel",
            0,
            100,
            parent,
        )
        progress.setWindowTitle("Printing PDF")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def _on_progress(done: int, total: int) -> bool:
            if total > 0:
                progress.setMaximum(total)
                progress.setValue(done)
                if done < total:
                    progress.setLabelText(f"Printing page {done + 1} of {total}...")
                else:
                    progress.setLabelText("Finalizing print job...")
            QApplication.processEvents()
            return not progress.wasCanceled()

        try:
            ok = cls.render_to_printer(
                pdf_bytes,
                printer,
                current_page=current_page,
                progress_callback=_on_progress,
            )
            return ok
        except Exception as exc:
            QMessageBox.critical(parent, "Print Error", f"Failed to print PDF:\n{exc}")
            return False
        finally:
            progress.close()

    @classmethod
    def print_preview(
        cls,
        parent: QWidget,
        pdf_bytes: bytes,
        title: str,
        current_page: int = 0,
    ) -> None:
        """Show a native Print Preview dialog for the active PDF document."""
        if not pdf_bytes:
            return

        printer = cls._configure_printer(title)
        preview = QPrintPreviewDialog(printer, parent)
        preview.setWindowTitle(f"Print Preview — {title}")
        preview.resize(960, 740)

        def _on_paint_requested(target_printer: QPrinter) -> None:
            cls.render_to_printer(pdf_bytes, target_printer, current_page=current_page)

        preview.paintRequested.connect(_on_paint_requested)
        preview.exec()
